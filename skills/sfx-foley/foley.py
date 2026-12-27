#!/usr/bin/env python3
"""Open-source AI sound effects (TangoFlux / MMAudio) & procedural foley CLI.

Subcommands:
  list-engines  Print supported SFX & video-to-audio engines as JSON
  doctor        Check installed AI SFX backends & FFmpeg
  spot          Generate spot SFX from cues.json and assemble 48 kHz stereo sfx_stem.wav
  video         Generate frame-synced foley from a silent MP4 via MMAudio
"""
from __future__ import annotations

import argparse
import array
import importlib.util
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

SR = 48000

SFX_ENGINES: dict[str, dict[str, Any]] = {
    "mmaudio": {
        "name": "MMAudio (CVPR 2025)",
        "license": "MIT",
        "modes": ["video-to-audio", "text-to-audio"],
        "sample_rate": 44100,
        "hardware": "GPU (~6 GB VRAM)",
        "module": "mmaudio",
        "install": "git clone https://github.com/hkchengrex/MMAudio.git && cd MMAudio && pip install -e .",
    },
    "tangoflux": {
        "name": "TangoFlux (ICLR 2026)",
        "license": "Apache-2.0 (code) / Open Weights",
        "modes": ["text-to-audio"],
        "sample_rate": 44100,
        "hardware": "GPU (~8 GB VRAM, ~3s/clip)",
        "module": "tangoflux",
        "install": "pip install git+https://github.com/declare-lab/TangoFlux",
    },
    "synth": {
        "name": "Built-in Procedural Foley Synthesizer",
        "license": "MIT",
        "modes": ["cue-sheet-spot-sfx"],
        "sample_rate": 48000,
        "hardware": "CPU-only (pure Python stdlib, zero dependencies)",
        "module": "wave",
        "install": "Built-in (no install required)",
    },
}

SYNTH_PRESETS = (
    "whoosh",
    "whip",
    "impact",
    "thud",
    "pop",
    "spark",
    "ding",
    "chime",
    "click",
    "riser",
    "rumble",
    "sizzle",
    "footstep",
    "vinyl",
    "room_tone",
)


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _constant_power_pan(pan: float) -> tuple[float, float]:
    p = max(-1.0, min(1.0, pan))
    a = (p + 1.0) * math.pi * 0.25
    return math.cos(a), math.sin(a)


def infer_preset(prompt: str, explicit: str = "") -> str:
    if explicit and explicit.lower() in SYNTH_PRESETS:
        return explicit.lower()
    p = prompt.lower()
    rules = [
        ("whip", ("whip", "swipe", "snap transition", "fast pan")),
        ("whoosh", ("whoosh", "woosh", "wind", "fly", "arrow", "swoosh", "pass")),
        ("impact", ("impact", "crash", "slam", "hit", "punch", "explosion", "boom", "cannon", "clang", "sword")),
        ("thud", ("thud", "drop", "land", "heavy", "stomp")),
        ("pop", ("pop", "bubble", "appear", "boop", "blip")),
        ("spark", ("spark", "crackle", "electric", "zap", "shatter", "glass", "debris")),
        ("sizzle", ("sizzle", "lava", "fire", "steam", "burn", "toast", "fry")),
        ("ding", ("ding", "bell", "coin", "notification", "ping", "success", "passed")),
        ("chime", ("chime", "magic", "shimmer", "sparkle", "reveal", "orbit")),
        ("click", ("click", "tick", "switch", "camera", "shutter", "type", "ui")),
        ("riser", ("riser", "build", "swell", "tension", "ascend", "charge")),
        ("rumble", ("rumble", "earthquake", "thunder", "engine", "train", "sub")),
        ("footstep", ("footstep", "step", "march", "walk", "boot")),
        ("vinyl", ("vinyl", "retro", "static", "tape", "vhs")),
        ("room_tone", ("room", "ambient", "ambience", "air", "bed", "hum")),
    ]
    for preset, kws in rules:
        if any(k in p for k in kws):
            return preset
    return "whoosh"


def synthesize_sfx(preset: str, duration: float, sr: int = SR, seed: int = 0) -> list[float]:
    """Pure-Python procedural foley generator returning mono float samples in [-1, 1]."""
    rng = random.Random(seed + sum(ord(c) for c in preset))
    n = max(64, int(round(max(0.05, duration) * sr)))
    out = [0.0] * n
    lp = 0.0
    lp2 = 0.0
    phase = 0.0

    for i in range(n):
        t = i / float(sr)
        u = i / float(max(1, n - 1))
        noise = rng.uniform(-1.0, 1.0)

        if preset in ("whoosh", "whip"):
            # Band-shaped noise sweep with crisp envelope
            peak_pos = 0.35 if preset == "whip" else 0.5
            env = math.sin(math.pi * (u ** (0.7 if preset == "whip" else 1.0))) ** 1.4
            cutoff = 0.03 + 0.35 * math.exp(-((u - peak_pos) / 0.22) ** 2)
            lp += cutoff * (noise - lp)
            hp = lp - lp2
            lp2 += 0.015 * (lp - lp2)
            tone_f = 180.0 + 520.0 * (1.0 - u) if preset == "whip" else 120.0 + 240.0 * math.sin(math.pi * u)
            phase += 2.0 * math.pi * tone_f / sr
            val = (hp * 2.2 + 0.25 * math.sin(phase)) * env

        elif preset in ("impact", "thud"):
            # Pitch-dropping sub body + short transient crack
            decay = 6.5 if preset == "impact" else 9.0
            f0 = 150.0 if preset == "impact" else 110.0
            f_now = 38.0 + (f0 - 38.0) * math.exp(-t * 28.0)
            phase += 2.0 * math.pi * f_now / sr
            body = math.sin(phase) * math.exp(-t * decay)
            lp += 0.35 * (noise - lp)
            crack_decay = 35.0 if preset == "impact" else 55.0
            crack = lp * math.exp(-t * crack_decay) * (1.1 if preset == "impact" else 0.5)
            val = math.tanh((body * 1.15 + crack) * 1.35)

        elif preset == "pop":
            f_now = 220.0 + 480.0 * math.exp(-t * 45.0)
            phase += 2.0 * math.pi * f_now / sr
            env = math.exp(-t * 24.0) * min(1.0, t / 0.004)
            val = math.sin(phase) * env * 0.9

        elif preset == "spark":
            # Random micro-transients + bright high-pass crackle
            burst = 1.0 if rng.random() < (0.04 * (1.0 - u * 0.7)) else 0.08
            lp += 0.55 * (noise - lp)
            hp = noise - lp
            env = math.exp(-t * 4.5) * (0.35 + 0.65 * burst)
            f_ring = 2800.0 + 1400.0 * math.sin(t * 37.0)
            phase += 2.0 * math.pi * f_ring / sr
            val = (hp * 1.4 + 0.22 * math.sin(phase) * burst) * env

        elif preset == "sizzle":
            lp += 0.25 * (noise - lp)
            hp = noise - lp
            mod = 0.6 + 0.4 * math.sin(2.0 * math.pi * 11.0 * t + 1.5 * math.sin(t * 3.0))
            env = min(1.0, u / 0.08) * min(1.0, (1.0 - u) / 0.15)
            val = hp * mod * env * 0.65

        elif preset in ("ding", "chime"):
            base = 880.0 if preset == "ding" else 659.25
            ratios = (1.0, 2.0, 3.01, 4.2) if preset == "ding" else (1.0, 1.25, 1.5, 2.0, 2.5)
            env = min(1.0, t / 0.004) * math.exp(-t * (4.2 if preset == "ding" else 2.6))
            val = sum(
                math.sin(2.0 * math.pi * base * r * t) / (idx + 1.0)
                for idx, r in enumerate(ratios)
            ) * env * 0.5

        elif preset == "click":
            env = math.exp(-t * 140.0)
            val = (math.sin(2.0 * math.pi * 1800.0 * t) * 0.6 + noise * 0.5) * env

        elif preset == "riser":
            f_now = 80.0 * (2.0 ** (u * 3.8))
            phase += 2.0 * math.pi * f_now / sr
            lp += (0.02 + 0.4 * u) * (noise - lp)
            env = (u ** 1.8) * min(1.0, (1.0 - u) / 0.04)
            val = (0.55 * math.sin(phase) + 0.45 * lp) * env

        elif preset == "rumble":
            lp += 0.025 * (noise - lp)
            sub = math.sin(2.0 * math.pi * (46.0 + 8.0 * math.sin(t * 2.1)) * t)
            env = min(1.0, u / 0.12) * min(1.0, (1.0 - u) / 0.18)
            val = (lp * 2.8 + sub * 0.35) * env * 0.75

        elif preset == "footstep":
            lp += 0.18 * (noise - lp)
            f_now = 95.0 * math.exp(-t * 18.0) + 42.0
            phase += 2.0 * math.pi * f_now / sr
            val = (math.sin(phase) * 0.65 + lp * 0.9) * math.exp(-t * 22.0)

        elif preset == "vinyl":
            lp += 0.08 * (noise - lp)
            tick = rng.uniform(-0.8, 0.8) if rng.random() < 0.0012 else 0.0
            env = min(1.0, u / 0.05) * min(1.0, (1.0 - u) / 0.05)
            val = (lp * 0.18 + tick * 0.5) * env

        else:  # room_tone
            lp += 0.04 * (noise - lp)
            env = min(1.0, u / 0.1) * min(1.0, (1.0 - u) / 0.1)
            val = lp * 0.35 * env

        out[i] = max(-0.98, min(0.98, val))

    # Micro fade-in/out to prevent DC clicks
    fade = min(int(0.005 * sr), n // 4)
    for i in range(fade):
        g = i / float(max(1, fade))
        out[i] *= g
        out[n - 1 - i] *= g
    return out


def read_wav_mono_resampled(path: Path, target_sr: int = SR) -> list[float]:
    with wave.open(str(path), "rb") as wf:
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        # Convert non-16-bit WAV via ffmpeg if available
        if shutil.which("ffmpeg"):
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-ac", "1", "-ar", str(target_sr), "-c:a", "pcm_s16le", str(tmp_path)],
                    check=True,
                )
                return read_wav_mono_resampled(tmp_path, target_sr)
            finally:
                tmp_path.unlink(missing_ok=True)
        raise ValueError(f"Expected 16-bit PCM WAV (got {sw * 8}-bit): {path}")

    samples = array.array("h")
    samples.frombytes(raw)
    if nch > 1:
        mono = [
            sum(samples[i + c] for c in range(nch)) / (nch * 32768.0)
            for i in range(0, len(samples), nch)
        ]
    else:
        mono = [s / 32768.0 for s in samples]

    if sr == target_sr or not mono:
        return mono
    dst_len = max(1, int(round(len(mono) * target_sr / sr)))
    res: list[float] = [0.0] * dst_len
    scale = (len(mono) - 1) / float(max(1, dst_len - 1))
    for i in range(dst_len):
        pos = i * scale
        lo = int(pos)
        hi = min(len(mono) - 1, lo + 1)
        frac = pos - lo
        res[i] = mono[lo] * (1.0 - frac) + mono[hi] * frac
    return res


def write_stereo_wav_stdlib(path: Path, left: list[float], right: list[float], sr: int = SR) -> None:
    n = min(len(left), len(right))
    peak = max((max(abs(left[i]), abs(right[i])) for i in range(n)), default=1.0)
    norm = 0.95 / peak if peak > 0.95 else 1.0
    pcm = array.array("h", [0] * (2 * n))
    for i in range(n):
        pcm[2 * i] = max(-32767, min(32767, int(round(left[i] * norm * 32767.0))))
        pcm[2 * i + 1] = max(-32767, min(32767, int(round(right[i] * norm * 32767.0))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def generate_clip_tangoflux(prompt: str, duration: float, out_wav: Path, steps: int = 50) -> list[float]:
    import torchaudio  # type: ignore
    from tangoflux import TangoFluxInference  # type: ignore

    dur_clamped = max(1, min(30, int(round(duration))))
    model = TangoFluxInference(name="declare-lab/TangoFlux")
    audio = model.generate(prompt, steps=steps, duration=dur_clamped)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    torchaudio.save(str(out_wav), audio, 44100)
    return read_wav_mono_resampled(out_wav, SR)[: int(round(duration * SR))]


def cmd_spot(args: argparse.Namespace) -> int:
    cues_data = json.loads(args.cues.read_text(encoding="utf-8"))
    if not isinstance(cues_data, list) or not cues_data:
        sys.exit("cues.json must be a non-empty JSON list of cue objects.")

    engine = args.engine
    if engine == "auto":
        if _has_module("tangoflux"):
            engine = "tangoflux"
        else:
            engine = "synth"

    max_end = 0.0
    for c in cues_data:
        t0 = float(c.get("time", 0.0))
        d = float(c.get("duration", 0.5))
        max_end = max(max_end, t0 + d)
    total_dur = max(float(args.duration or 0.0), max_end + 0.25)
    total_samples = max(1, int(math.ceil(total_dur * SR)))

    if args.dry_run:
        print(json.dumps({"engine": engine, "cues": len(cues_data), "duration": round(total_dur, 3), "out": str(args.out)}, indent=2))
        return 0

    left = [0.0] * total_samples
    right = [0.0] * total_samples
    clips_dir = args.out.parent / "sfx_clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, Any]] = []

    for idx, cue in enumerate(cues_data):
        t0 = max(0.0, float(cue.get("time", 0.0)))
        dur = max(0.08, float(cue.get("duration", 0.5)))
        prompt = str(cue.get("prompt", "whoosh"))
        preset = infer_preset(prompt, str(cue.get("preset", "")))
        gain = float(cue.get("gain", 0.8))
        pan = float(cue.get("pan", 0.0))
        clip_path = clips_dir / f"cue_{idx:02d}_{preset}.wav"

        if engine == "tangoflux":
            mono = generate_clip_tangoflux(prompt, dur, clip_path, steps=args.steps)
        elif engine == "synth":
            mono = synthesize_sfx(preset, dur, sr=SR, seed=idx * 31 + args.seed)
            write_stereo_wav_stdlib(clip_path, mono, mono, SR)
        else:
            sys.exit(f"Engine '{engine}' is supported via the 'video' subcommand; use 'tangoflux' or 'synth' for 'spot'.")

        g_l, g_r = _constant_power_pan(pan)
        start_i = int(round(t0 * SR))
        for k, s in enumerate(mono):
            pos = start_i + k
            if pos >= total_samples:
                break
            left[pos] += s * gain * g_l
            right[pos] += s * gain * g_r

        manifest.append({
            "i": idx,
            "time": round(t0, 3),
            "duration": round(len(mono) / float(SR), 3),
            "preset": preset,
            "prompt": prompt,
            "gain": gain,
            "pan": pan,
            "clip": str(clip_path.name),
        })

    write_stereo_wav_stdlib(args.out, left, right, SR)
    manifest_path = args.out.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps({"engine": engine, "sample_rate": SR, "duration": round(total_dur, 3), "cues": manifest}, indent=2), encoding="utf-8")
    print(f"[{engine}] wrote {args.out} ({total_dur:.2f}s stereo 48kHz, {len(cues_data)} cues)")
    return 0


def cmd_video(args: argparse.Namespace) -> int:
    if not args.video.is_file():
        sys.exit(f"Video file not found: {args.video}")
    if args.dry_run:
        print(json.dumps({
            "engine": "mmaudio",
            "video": str(args.video),
            "prompt": args.prompt,
            "negative_prompt": args.negative_prompt,
            "variant": args.variant,
            "out": str(args.out),
        }, indent=2))
        return 0

    if not _has_module("mmaudio"):
        sys.exit(
            "MMAudio is not installed in the active Python environment.\n"
            f"Install it with:  {SFX_ENGINES['mmaudio']['install']}"
        )

    import torch  # type: ignore
    import torchaudio  # type: ignore
    from mmaudio.eval_utils import ModelConfig, all_model_cfg, generate, load_video  # type: ignore
    from mmaudio.model.flow_matching import FlowMatching  # type: ignore
    from mmaudio.model.networks import MMAudio, get_my_mmaudio  # type: ignore
    from mmaudio.model.utils.features_utils import FeaturesUtils  # type: ignore

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if device == "cuda" else torch.float32
    model_cfg: ModelConfig = all_model_cfg[args.variant]
    model_cfg.download_if_needed()

    net: MMAudio = get_my_mmaudio(model_cfg.model_name).to(device, dtype).eval()
    net.load_weights(torch.load(model_cfg.model_path, map_location=device, weights_only=True))
    fm = FlowMatching(min_sigma=0, inference_mode="euler", num_steps=args.steps)
    feature_utils = FeaturesUtils(
        tod_vae_ckpt=model_cfg.vae_path,
        synchformer_ckpt=model_cfg.synchformer_ckpt,
        enable_conditions=True,
        mode=model_cfg.mode,
        bigvgan_vocoder_ckpt=model_cfg.bigvgan_16k_path,
        need_vae_encoder=False,
    ).to(device, dtype).eval()

    video_info = load_video(args.video, args.duration)
    seq_cfg = model_cfg.seq_cfg
    seq_cfg.duration = video_info.duration_sec
    net.update_seq_lengths(seq_cfg.latent_seq_len, seq_cfg.clip_seq_len, seq_cfg.sync_seq_len)

    rng = torch.Generator(device=device).manual_seed(args.seed)
    audios = generate(
        video_info.clip_frames.unsqueeze(0),
        video_info.sync_frames.unsqueeze(0),
        [args.prompt],
        negative_text=[args.negative_prompt],
        feature_utils=feature_utils,
        net=net,
        fm=fm,
        rng=rng,
        cfg_strength=args.cfg,
    )
    audio = audios.float().cpu()[0]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    torchaudio.save(str(args.out), audio, seq_cfg.sampling_rate)
    print(f"[mmaudio] wrote synchronized foley to {args.out} ({video_info.duration_sec:.2f}s)")
    return 0


def cmd_doctor() -> int:
    print("SFX & Foley Environment Check")
    print("=" * 40)
    print(f"FFmpeg: {shutil.which('ffmpeg') or 'NOT FOUND'}")
    for key, info in SFX_ENGINES.items():
        ready = _has_module(info["module"])
        print(f"  - {key:10s} ({info['license']}): {'READY' if ready else 'missing -> ' + info['install']}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Free open-source AI sound effects & video-to-audio foley CLI.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-engines", help="Print supported SFX engines as JSON")
    sub.add_parser("doctor", help="Check installed SFX engines")

    ps = sub.add_parser("spot", help="Generate spot SFX from cues.json into a 48 kHz stereo stem")
    ps.add_argument("cues", type=Path, help="Path to cues.json")
    ps.add_argument("--engine", default="auto", choices=["auto", "tangoflux", "synth"])
    ps.add_argument("--duration", type=float, default=0.0, help="Total stem duration in seconds (default: auto)")
    ps.add_argument("--steps", type=int, default=50, help="TangoFlux diffusion steps (default: 50)")
    ps.add_argument("--seed", type=int, default=42, help="RNG seed for deterministic synthesis")
    ps.add_argument("--out", type=Path, default=Path("audio/sfx_stem.wav"), help="Output stereo WAV stem")
    ps.add_argument("--dry-run", action="store_true")

    pv = sub.add_parser("video", help="Generate frame-synced foley directly from a silent MP4 via MMAudio")
    pv.add_argument("video", type=Path, help="Input silent MP4 video")
    pv.add_argument("--prompt", default="", help="Guiding foley description")
    pv.add_argument("--negative-prompt", default="speech, voice, music, singing", help="Sounds to avoid")
    pv.add_argument("--variant", default="large_44k_v2", help="MMAudio checkpoint variant")
    pv.add_argument("--duration", type=float, default=8.0, help="Clip duration in seconds")
    pv.add_argument("--steps", type=int, default=25, help="Flow-matching steps")
    pv.add_argument("--cfg", type=float, default=4.5, help="Guidance scale")
    pv.add_argument("--seed", type=int, default=42)
    pv.add_argument("--out", type=Path, default=Path("audio/foley.wav"))
    pv.add_argument("--dry-run", action="store_true")

    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.cmd == "list-engines":
        print(json.dumps(SFX_ENGINES, indent=2))
        return 0
    if args.cmd == "doctor":
        return cmd_doctor()
    if args.cmd == "spot":
        return cmd_spot(args)
    if args.cmd == "video":
        return cmd_video(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
