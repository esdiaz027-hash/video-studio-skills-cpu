#!/usr/bin/env python3
"""Open-source broadcast audio mixer, auto-ducker, denoiser, lip-sync/beat analyzer & MP4 muxer.

Subcommands:
  mix       Polish voice, auto-duck music under voice, blend SFX, master to -14 LUFS, optionally mux MP4
  lipsync   Extract frame-accurate mouth-open envelope (0..1) from voiceover WAV -> lipsync.json
  beats     Detect musical energy onsets & estimate BPM from any WAV -> beats.json
  separate  Split audio into stems via Demucs (MIT)
  qa        Measure integrated LUFS, true peak dBTP, duration, and audio stream info
  doctor    Check FFmpeg and optional AI audio post-processing tools
"""
from __future__ import annotations

import argparse
import array
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any


def _require_ffmpeg() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("ffmpeg and ffprobe are required on PATH. Install with: sudo apt-get install -y ffmpeg")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        sys.exit(f"Command failed ({proc.returncode}): {' '.join(cmd)}")
    return proc


def _probe_duration(path: Path) -> float:
    proc = _run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ])
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def measure_loudness(path: Path, target_lufs: float = -14.0, true_peak: float = -1.5, lra: float = 11.0) -> dict[str, Any]:
    """Run FFmpeg loudnorm first pass to measure exact EBU R128 loudness stats."""
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(path),
            "-af", f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        sys.exit(f"Loudness analysis failed for {path}")

    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if not matches:
        return {"input_i": None, "input_tp": None, "input_lra": None, "input_thresh": None}
    return json.loads(matches[-1])


def denoise_voice(vo_path: Path, method: str, work_dir: Path) -> Path:
    if method == "none":
        return vo_path
    df_bin = shutil.which("deepFilter")
    if method in ("auto", "deepfilternet") and df_bin:
        out_dir = work_dir / "df_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        _run([df_bin, str(vo_path), "-o", str(out_dir)])
        candidates = sorted(out_dir.glob("*.wav"))
        if candidates:
            print("[denoise] applied DeepFilterNet3 neural speech enhancement")
            return candidates[0]
    if method == "deepfilternet":
        sys.exit("DeepFilterNet3 ('deepFilter') not found. Install with: pip install deepfilternet")

    # Built-in FFmpeg FFT speech denoiser + rumble cut
    cleaned = work_dir / "vo_clean.wav"
    _run([
        "ffmpeg", "-v", "error", "-y", "-i", str(vo_path),
        "-af", "highpass=f=80,afftdn=nf=-25",
        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(cleaned),
    ])
    print("[denoise] applied FFmpeg highpass + afftdn speech cleanup")
    return cleaned


def cmd_mix(args: argparse.Namespace) -> int:
    _require_ffmpeg()
    if not any([args.vo, args.music, args.sfx]):
        sys.exit("Provide at least one audio input: --vo, --music, and/or --sfx.")
    for label, p in [("vo", args.vo), ("music", args.music), ("sfx", args.sfx), ("video", args.video)]:
        if p is not None and not p.is_file():
            sys.exit(f"Input file not found (--{label}): {p}")

    with tempfile.TemporaryDirectory(prefix="audio_master_") as tmp:
        work = Path(tmp)
        vo_path = denoise_voice(args.vo, args.denoise, work) if args.vo else None

        # Determine target master duration (prefer video, else voiceover, else longest stem)
        durations = []
        if args.video:
            durations.append(_probe_duration(args.video))
        if vo_path:
            durations.append(_probe_duration(vo_path))
        if not durations:
            for p in [args.music, args.sfx]:
                if p:
                    durations.append(_probe_duration(p))
        target_dur = max(0.5, durations[0] if durations else 5.0)

        inputs: list[str] = []
        filters: list[str] = []
        idx = 0
        vo_label = None
        music_label = None
        sfx_label = None

        if vo_path:
            inputs += ["-i", str(vo_path)]
            # Broadcast voice polish: 80 Hz HPF, warm 3kHz clarity, gentle compression, stereo center
            filters.append(
                f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"highpass=f=80,"
                f"equalizer=f=3000:t=q:w=1.2:g=2.0,"
                f"acompressor=threshold=-18dB:ratio=3:attack=8:release=120:makeup=2,"
                f"apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f},"
                f"asplit=2[vo_mix][vo_sc]"
            )
            vo_label = "[vo_mix]"
            idx += 1

        if args.music:
            inputs += ["-stream_loop", "-1", "-i", str(args.music)]
            music_gain = f"{args.music_db}dB"
            fade_start = max(0.0, target_dur - 0.8)
            base_m = (
                f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"atrim=0:{target_dur:.3f},asetpts=PTS-STARTPTS,"
                f"volume={music_gain},"
                f"afade=t=out:st={fade_start:.3f}:d=0.8"
            )
            if vo_label:
                filters.append(f"{base_m}[mus_pre]")
                # Intelligent sidechain auto-ducking whenever the narrator speaks
                filters.append(
                    f"[mus_pre][vo_sc]sidechaincompress="
                    f"threshold={args.duck_threshold}:ratio={args.duck_ratio}:"
                    f"attack=20:release=320:makeup=1[mus_duck]"
                )
                music_label = "[mus_duck]"
            else:
                filters.append(f"{base_m}[mus_duck]")
                music_label = "[mus_duck]"
            idx += 1

        if args.sfx:
            inputs += ["-i", str(args.sfx)]
            sfx_gain = f"{args.sfx_db}dB"
            filters.append(
                f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"volume={sfx_gain},"
                f"apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[sfx_bus]"
            )
            sfx_label = "[sfx_bus]"
            idx += 1

        active = [lbl for lbl in [vo_label, music_label, sfx_label] if lbl]
        if len(active) == 1:
            filters.append(f"{active[0]}alimiter=limit=0.92:attack=2:release=60[premaster]")
        else:
            filters.append(
                f"{''.join(active)}amix=inputs={len(active)}:duration=longest:dropout_transition=0:normalize=0,"
                f"alimiter=limit=0.92:attack=2:release=60[premaster]"
            )

        premaster = work / "premaster.wav"
        _run([
            "ffmpeg", "-v", "error", "-y", "-threads", "0",
            *inputs,
            "-filter_complex", ";".join(filters),
            "-map", "[premaster]",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(premaster),
        ])

        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.fast:
            # Single-pass loudnorm for fast CPU drafts (~2x faster)
            ln_filter = f"loudnorm=I={args.lufs}:TP={args.true_peak}:LRA=11"
        else:
            # Dual-pass linear EBU R128 loudness normalization for broadcast finals
            stats = measure_loudness(premaster, target_lufs=args.lufs, true_peak=args.true_peak)
            has_valid_stats = (
                stats.get("input_i") not in (None, "-inf", "inf")
                and stats.get("input_tp") not in (None, "-inf", "inf")
            )
            if has_valid_stats:
                ln_filter = (
                    f"loudnorm=I={args.lufs}:TP={args.true_peak}:LRA=11:"
                    f"measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}:"
                    f"measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}:"
                    f"offset={stats.get('target_offset', 0.0)}:linear=true"
                )
            else:
                ln_filter = f"loudnorm=I={args.lufs}:TP={args.true_peak}:LRA=11"

        _run([
            "ffmpeg", "-v", "error", "-y", "-threads", "0", "-i", str(premaster),
            "-af", ln_filter,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(args.out),
        ])

        final_stats = {} if args.fast else measure_loudness(args.out, target_lufs=args.lufs, true_peak=args.true_peak)
        final_dur = _probe_duration(args.out)

        qa_report: dict[str, Any] = {
            "master_wav": str(args.out),
            "duration_sec": round(final_dur, 3),
            "target_lufs": args.lufs,
            "measured_lufs": final_stats.get("input_i"),
            "measured_true_peak_dbtp": final_stats.get("input_tp"),
            "measured_lra": final_stats.get("input_lra"),
            "stems": {
                "vo": str(args.vo) if args.vo else None,
                "music": str(args.music) if args.music else None,
                "sfx": str(args.sfx) if args.sfx else None,
            },
        }

        if args.video:
            out_video = args.out_video or args.video.with_name(f"{args.video.stem}_mastered.mp4")
            out_video.parent.mkdir(parents=True, exist_ok=True)
            _run([
                "ffmpeg", "-v", "error", "-y",
                "-i", str(args.video),
                "-i", str(args.out),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart",
                str(out_video),
            ])
            qa_report["out_video"] = str(out_video)
            print(f"[mux] wrote mastered video {out_video}")

        qa_path = args.out.parent / "audio_qa.json"
        qa_path.write_text(json.dumps(qa_report, indent=2), encoding="utf-8")
        print(
            f"[master] wrote {args.out} ({final_dur:.2f}s, "
            f"LUFS={qa_report['measured_lufs']}, TP={qa_report['measured_true_peak_dbtp']} dBTP)"
        )
    return 0


def cmd_lipsync(args: argparse.Namespace) -> int:
    if not args.wav.is_file():
        sys.exit(f"Audio file not found: {args.wav}")
    with wave.open(str(args.wav), "rb") as wf:
        nch, sw, sr, nframes = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
        raw = wf.readframes(nframes)
    if sw != 2:
        sys.exit(f"lipsync requires 16-bit PCM WAV (got {sw * 8}-bit).")

    samples = array.array("h")
    samples.frombytes(raw)
    if nch > 1:
        mono = [sum(samples[i + c] for c in range(nch)) / (nch * 32768.0) for i in range(0, len(samples), nch)]
    else:
        mono = [s / 32768.0 for s in samples]

    dur = len(mono) / float(sr) if sr else 0.0
    total_frames = max(1, int(math.ceil(dur * args.fps)))
    hop = max(1, int(round(sr / args.fps)))
    rms_list: list[float] = []
    for f in range(total_frames):
        seg = mono[f * hop : min(len(mono), (f + 1) * hop)]
        rms_list.append(math.sqrt(sum(v * v for v in seg) / len(seg)) if seg else 0.0)

    peak = max(rms_list) if rms_list else 1.0
    scale = peak if peak > 1e-4 else 1.0
    smooth = 0.0
    frames = []
    for f, r in enumerate(rms_list):
        norm = min(1.0, max(0.0, (r / scale - 0.04) / 0.86))
        alpha = 0.65 if norm > smooth else 0.35
        smooth = smooth + alpha * (norm - smooth)
        frames.append({"f": f, "t": round(f / args.fps, 4), "mouth": round(smooth, 3), "rms": round(r, 4)})

    out_obj = {
        "source": str(args.wav.name),
        "fps": args.fps,
        "sample_rate": sr,
        "duration": round(dur, 3),
        "frames": frames,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out_obj, indent=2), encoding="utf-8")
    print(f"[lipsync] wrote {args.out} ({len(frames)} frames @ {args.fps} fps)")
    return 0


def cmd_beats(args: argparse.Namespace) -> int:
    """Pure-Python energy-flux onset detector & BPM estimator."""
    if not args.wav.is_file():
        sys.exit(f"Audio file not found: {args.wav}")
    with wave.open(str(args.wav), "rb") as wf:
        nch, sw, sr, nframes = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
        raw = wf.readframes(nframes)
    if sw != 2:
        sys.exit("beats requires 16-bit PCM WAV.")

    samples = array.array("h")
    samples.frombytes(raw)
    if nch > 1:
        mono = [sum(samples[i + c] for c in range(nch)) / (nch * 32768.0) for i in range(0, len(samples), nch)]
    else:
        mono = [s / 32768.0 for s in samples]

    dur = len(mono) / float(sr) if sr else 0.0
    hop = max(1, int(round(sr * 0.02)))  # 20 ms analysis frames
    energies = []
    for i in range(0, len(mono), hop):
        seg = mono[i : i + hop]
        energies.append(sum(v * v for v in seg) / max(1, len(seg)))

    flux = [max(0.0, energies[i] - energies[i - 1]) for i in range(1, len(energies))]
    mean_flux = sum(flux) / max(1, len(flux))
    thr = mean_flux * 1.85
    min_gap_frames = int(0.24 / 0.02)  # max ~250 BPM

    onsets: list[float] = []
    last_i = -min_gap_frames
    for i in range(1, len(flux) - 1):
        if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and (i - last_i) >= min_gap_frames:
            onsets.append(round((i + 1) * 0.02, 3))
            last_i = i

    # Estimate BPM from median inter-onset interval
    bpm = 110.0
    if len(onsets) >= 3:
        iois = sorted(onsets[i + 1] - onsets[i] for i in range(len(onsets) - 1))
        med = iois[len(iois) // 2]
        if med > 0.05:
            bpm = 60.0 / med
            while bpm < 70.0:
                bpm *= 2.0
            while bpm > 170.0:
                bpm *= 0.5

    out_obj = {
        "source": str(args.wav.name),
        "duration": round(dur, 3),
        "estimated_bpm": round(bpm, 1),
        "onsets": onsets,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out_obj, indent=2), encoding="utf-8")
    print(f"[beats] wrote {args.out} ({len(onsets)} onsets, est. {bpm:.1f} BPM)")
    return 0


def cmd_separate(args: argparse.Namespace) -> int:
    if not args.audio.is_file():
        sys.exit(f"Audio file not found: {args.audio}")
    demucs_bin = shutil.which("demucs")
    if not demucs_bin:
        sys.exit("Demucs is not installed. Install with: pip install demucs")
    args.out.mkdir(parents=True, exist_ok=True)
    _run([demucs_bin, "-n", args.model, "-o", str(args.out), str(args.audio)])
    print(f"[demucs] separated stems into {args.out}")
    return 0


def cmd_qa(args: argparse.Namespace) -> int:
    _require_ffmpeg()
    if not args.media.is_file():
        sys.exit(f"Media file not found: {args.media}")
    probe = _run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(args.media),
    ])
    info = json.loads(probe.stdout)
    loud = measure_loudness(args.media)
    audio_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    video_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    report = {
        "file": str(args.media),
        "duration_sec": round(float(info.get("format", {}).get("duration", 0.0)), 3),
        "video_streams": len(video_streams),
        "audio_streams": [
            {
                "codec": s.get("codec_name"),
                "sample_rate": s.get("sample_rate"),
                "channels": s.get("channels"),
            }
            for s in audio_streams
        ],
        "integrated_lufs": loud.get("input_i"),
        "true_peak_dbtp": loud.get("input_tp"),
        "loudness_range_lra": loud.get("input_lra"),
    }
    print(json.dumps(report, indent=2))
    return 0


def cmd_doctor() -> int:
    print("Audio Master Environment Check")
    print("=" * 40)
    print(f"FFmpeg:         {shutil.which('ffmpeg') or 'NOT FOUND'}")
    print(f"FFprobe:        {shutil.which('ffprobe') or 'NOT FOUND'}")
    print(f"DeepFilterNet3: {shutil.which('deepFilter') or 'optional -> pip install deepfilternet'}")
    print(f"Demucs:         {shutil.which('demucs') or 'optional -> pip install demucs'}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Open-source broadcast audio mixer, auto-ducker, and video muxer.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Check FFmpeg and optional AI post-processing tools")

    pm = sub.add_parser("mix", help="Mix VO + music + SFX with auto-ducking & -14 LUFS mastering")
    pm.add_argument("--vo", type=Path, default=None, help="Voiceover WAV path")
    pm.add_argument("--music", type=Path, default=None, help="Background music WAV/MP3 path")
    pm.add_argument("--sfx", type=Path, default=None, help="SFX stem WAV path")
    pm.add_argument("--video", type=Path, default=None, help="Optional silent MP4 to mux audio onto")
    pm.add_argument("--out", type=Path, default=Path("audio/mix.wav"), help="Mastered 48 kHz stereo WAV")
    pm.add_argument("--out-video", type=Path, default=None, help="Output muxed MP4 path")
    pm.add_argument("--denoise", default="none", choices=["none", "auto", "deepfilternet", "ffmpeg"])
    pm.add_argument("--lufs", type=float, default=-14.0, help="Target integrated loudness LUFS (default: -14)")
    pm.add_argument("--true-peak", type=float, default=-1.5, help="True peak ceiling dBTP (default: -1.5)")
    pm.add_argument("--music-db", type=float, default=-11.0, help="Music bed level in dB before ducking")
    pm.add_argument("--sfx-db", type=float, default=-6.0, help="SFX stem level in dB")
    pm.add_argument("--duck-threshold", type=float, default=0.04, help="Sidechain trigger threshold (0.001..1)")
    pm.add_argument("--duck-ratio", type=float, default=6.0, help="Sidechain compression ratio (default: 6)")
    pm.add_argument("--fast", action="store_true", help="Single-pass loudnorm for ~2x faster CPU draft mixes")

    pl = sub.add_parser("lipsync", help="Extract frame-accurate mouth-open curve (lipsync.json)")
    pl.add_argument("wav", type=Path)
    pl.add_argument("--fps", type=int, default=30)
    pl.add_argument("--out", type=Path, default=Path("audio/lipsync.json"))

    pb = sub.add_parser("beats", help="Detect musical onsets & BPM from a WAV file")
    pb.add_argument("wav", type=Path)
    pb.add_argument("--out", type=Path, default=Path("audio/beats.json"))

    ps = sub.add_parser("separate", help="Separate audio into stems via Demucs (MIT)")
    ps.add_argument("audio", type=Path)
    ps.add_argument("--model", default="htdemucs")
    ps.add_argument("--out", type=Path, default=Path("audio/stems"))

    pq = sub.add_parser("qa", help="Run EBU R128 loudness & stream QA on WAV or MP4")
    pq.add_argument("media", type=Path)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.cmd == "doctor":
        return cmd_doctor()
    if args.cmd == "mix":
        return cmd_mix(args)
    if args.cmd == "lipsync":
        return cmd_lipsync(args)
    if args.cmd == "beats":
        return cmd_beats(args)
    if args.cmd == "separate":
        return cmd_separate(args)
    if args.cmd == "qa":
        return cmd_qa(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
