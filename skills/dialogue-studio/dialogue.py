#!/usr/bin/env python3
"""Open-source multi-speaker character dialogue generator (Dia2 + Multi-Cast).

Supports:
  - dia2   : Nari Labs Dia2 (Apache-2.0, native [S1]/[S2] streaming dialogue + laughs/gasps)
  - qwen3  : Qwen3-TTS multi-cast (Apache-2.0, unlimited characters, emotion instructions)
  - pocket : Kyutai Pocket TTS multi-cast (MIT, fast CPU voice cloning per character)
  - kokoro : Kokoro-82M ONNX multi-cast (Apache-2.0, fast CPU fallback)

Outputs stereo 48 kHz dialogue WAV, turn timestamps (dialogue_turns.json),
and per-character lip-sync curves (lipsync_<speaker>.json).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import sys
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
VOICE_STUDIO = REPO / "skills" / "voice-studio"

DIALOGUE_ENGINES: dict[str, dict[str, Any]] = {
    "dia2": {
        "name": "Nari Labs Dia2",
        "license": "Apache-2.0",
        "max_speakers": 2,
        "hardware": "GPU (CUDA recommended, 1B / 2B)",
        "non_verbals": ["(laughs)", "(sighs)", "(gasps)", "(clears throat)", "(coughs)"],
        "module": "dia2",
        "install": "git clone https://github.com/nari-labs/dia2.git && cd dia2 && uv sync",
    },
    "qwen3": {
        "name": "Qwen3-TTS Multi-Cast",
        "license": "Apache-2.0",
        "max_speakers": "unlimited",
        "hardware": "GPU (4-8 GB VRAM)",
        "module": "qwen_tts",
        "install": "pip install -U qwen-tts soundfile",
    },
    "pocket": {
        "name": "Kyutai Pocket TTS Multi-Cast",
        "license": "MIT",
        "max_speakers": "unlimited",
        "hardware": "CPU (~6x real-time)",
        "module": "pocket_tts",
        "install": "pip install pocket-tts scipy",
    },
    "kokoro": {
        "name": "Kokoro-82M Multi-Cast",
        "license": "Apache-2.0",
        "max_speakers": "unlimited",
        "hardware": "CPU (~10x real-time)",
        "module": "kokoro_onnx",
        "install": "bash kit/setup.sh --voice",
    },
}


@dataclass
class DialogueTurn:
    index: int
    speaker: str
    text: str
    instruct: str = ""
    pause: float = 0.14
    overlap: float = 0.0


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def parse_dialogue(path: Path) -> tuple[dict[str, dict[str, Any]], list[DialogueTurn]]:
    """Parse either a [S1]/[S2] .txt script or a structured dialogue.json."""
    if not path.is_file():
        raise FileNotFoundError(f"Dialogue script not found: {path}")
    raw = path.read_text(encoding="utf-8").strip()

    if path.suffix.lower() == ".json":
        obj = json.loads(raw)
        if isinstance(obj, list):
            cast: dict[str, dict[str, Any]] = {}
            raw_turns = obj
        elif isinstance(obj, dict):
            cast = dict(obj.get("cast", {}))
            raw_turns = list(obj.get("turns", []))
        else:
            raise ValueError("dialogue.json must be a list of turns or {cast, turns} object.")

        turns: list[DialogueTurn] = []
        for item in raw_turns:
            spk = str(item.get("speaker") or "S1").strip()
            txt = str(item.get("text") or "").strip()
            if not txt:
                continue
            turns.append(
                DialogueTurn(
                    index=len(turns),
                    speaker=spk,
                    text=txt,
                    instruct=str(item.get("instruct") or item.get("emotion") or ""),
                    pause=float(item.get("pause", 0.14)),
                    overlap=float(item.get("overlap", 0.0)),
                )
            )
            cast.setdefault(spk, {})
        return cast, turns

    # Text format: "[S1] Hello!" or "Alex: Hello!"
    cast = {}
    turns = []
    tag_re = re.compile(r"^(?:\[(S\d+)\]|([A-Za-z0-9_-]{1,24}):)\s*(.+)$")
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = tag_re.match(line)
        if m:
            spk = (m.group(1) or m.group(2) or "S1").strip()
            txt = m.group(3).strip()
        else:
            spk = turns[-1].speaker if turns else "S1"
            txt = line
        turns.append(DialogueTurn(index=len(turns), speaker=spk, text=txt))
        cast.setdefault(spk, {})
    return cast, turns


def to_dia2_script(turns: list[DialogueTurn]) -> str:
    speakers: list[str] = []
    for t in turns:
        if t.speaker not in speakers:
            speakers.append(t.speaker)
    if len(speakers) > 2:
        raise ValueError(
            f"Dia2 supports at most 2 speakers (found {len(speakers)}: {speakers}). "
            "Use --engine qwen3, pocket, or kokoro for 3+ characters."
        )
    mapping = {spk: f"S{i + 1}" for i, spk in enumerate(speakers)}
    return "\n".join(f"[{mapping[t.speaker]}] {t.text}" for t in turns)


def write_stereo_wav(path: Path, stereo: Any, sr: int) -> None:
    import numpy as np

    arr = np.asarray(stereo, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    arr = np.clip(arr, -1.0, 1.0)
    pcm = (arr * 32767.0).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def constant_power_pan(pan: float) -> tuple[float, float]:
    """Map pan in [-1.0 (left), +1.0 (right)] to (gain_L, gain_R)."""
    p = max(-1.0, min(1.0, pan))
    angle = (p + 1.0) * math.pi * 0.25
    return math.cos(angle), math.sin(angle)


def run_dia2(turns: list[DialogueTurn], args: argparse.Namespace) -> None:
    import torch  # type: ignore
    from dia2 import Dia2, GenerationConfig, SamplingConfig  # type: ignore

    script_str = to_dia2_script(turns)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = "bfloat16" if device == "cuda" else "float32"

    dia = Dia2.from_repo(args.model or "nari-labs/Dia2-2B", device=device, dtype=dtype)
    gen_kwargs: dict[str, Any] = {
        "cfg_scale": args.cfg,
        "audio": SamplingConfig(temperature=args.temperature, top_k=50),
        "use_cuda_graph": device == "cuda",
    }
    if args.prefix_s1 or args.prefix_s2:
        from dia2 import PrefixConfig  # type: ignore

        gen_kwargs["prefix"] = PrefixConfig(
            speaker_1=str(args.prefix_s1) if args.prefix_s1 else None,
            speaker_2=str(args.prefix_s2) if args.prefix_s2 else None,
        )

    config = GenerationConfig(**gen_kwargs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = dia.generate(script_str, config=config, output_wav=str(args.out), verbose=True)

    meta = {
        "engine": "dia2",
        "model": args.model or "nari-labs/Dia2-2B",
        "script": script_str,
        "timestamps": getattr(result, "timestamps", []),
        "turns": [{"i": t.index, "speaker": t.speaker, "text": t.text} for t in turns],
    }
    (args.out.parent / "dialogue_turns.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[dia2] wrote {args.out}")


def run_multicast(
    engine: str,
    cast: dict[str, dict[str, Any]],
    turns: list[DialogueTurn],
    args: argparse.Namespace,
) -> None:
    import numpy as np

    sys.path.insert(0, str(VOICE_STUDIO))
    import generate as vs  # type: ignore

    sr = args.sample_rate
    out_dir = args.out.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    # Default distinct voices & gentle left/right panning when cast fields are omitted
    default_voices = {
        "pocket": ["marius", "alba", "javert", "cosette", "george", "eve"],
        "qwen3": ["Ryan", "Vivian", "Aiden", "Serena", "Uncle_Fu", "Ono_Anna"],
        "kokoro": ["am_michael", "af_heart", "bm_george", "bf_emma", "am_adam", "af_bella"],
    }
    speaker_names = list(cast.keys())
    speaker_cfg: dict[str, dict[str, Any]] = {}
    for idx, spk in enumerate(speaker_names):
        entry = dict(cast.get(spk, {}))
        pool = default_voices.get(engine, ["am_michael"])
        if engine == "qwen3":
            voice = entry.get("qwen_speaker") or entry.get("voice") or pool[idx % len(pool)]
        else:
            voice = entry.get("voice") or pool[idx % len(pool)]
        # Alternate gentle stereo pan (-0.28, +0.28, ...) if unspecified
        default_pan = 0.0 if len(speaker_names) == 1 else (-0.28 if idx % 2 == 0 else 0.28)
        speaker_cfg[spk] = {
            "voice": voice,
            "instruct": entry.get("instruct", ""),
            "ref_audio": entry.get("ref_audio", ""),
            "ref_text": entry.get("ref_text", ""),
            "pan": float(entry.get("pan", default_pan)),
        }

    # Synthesize each turn via voice-studio engine runners
    turn_clips: list[Any] = []
    for turn in turns:
        scfg = speaker_cfg[turn.speaker]
        cue = vs.ScriptCue(
            index=turn.index,
            text=turn.text,
            voice=scfg["voice"],
            instruct=turn.instruct or scfg["instruct"],
        )
        sub_args = argparse.Namespace(
            mode="clone" if scfg["ref_audio"] else "auto",
            voice=scfg["voice"],
            instruct=cue.instruct,
            ref_audio=Path(scfg["ref_audio"]) if scfg["ref_audio"] else None,
            ref_text=scfg["ref_text"],
            language=args.language,
            model=args.model,
            model_size="1.7B",
            consistent=False,
            speed=args.speed,
            cfg=args.cfg,
            steps=10,
            seed=None,
        )
        runner = {"pocket": vs.run_pocket, "qwen3": vs.run_qwen3, "kokoro": vs.run_kokoro}[engine]
        clips, native_sr = runner([cue], sub_args)
        resampled = vs.resample_np(clips[0], native_sr, sr)
        turn_clips.append(resampled)
        vs.write_wav_pcm16(out_dir / f"turn_{turn.index:02d}_{turn.speaker}.wav", resampled, sr)

    # Assemble stereo timeline + isolated per-speaker mono tracks for lip-sync
    timeline_events: list[dict[str, Any]] = []
    cursor = 0.0
    for turn, clip in zip(turns, turn_clips):
        start_t = max(0.0, cursor - max(0.0, turn.overlap))
        dur = len(clip) / float(sr)
        end_t = start_t + dur
        timeline_events.append({
            "i": turn.index,
            "speaker": turn.speaker,
            "text": turn.text,
            "start": round(start_t, 3),
            "end": round(end_t, 3),
            "pan": speaker_cfg[turn.speaker]["pan"],
        })
        cursor = end_t + max(0.0, turn.pause)

    total_samples = max(1, int(math.ceil((cursor + 0.1) * sr)))
    stereo = np.zeros((total_samples, 2), dtype=np.float32)
    per_speaker_mono = {spk: np.zeros(total_samples, dtype=np.float32) for spk in speaker_names}

    for ev, clip in zip(timeline_events, turn_clips):
        i0 = int(round(ev["start"] * sr))
        i1 = min(total_samples, i0 + len(clip))
        seg = clip[: i1 - i0]
        g_l, g_r = constant_power_pan(ev["pan"])
        stereo[i0:i1, 0] += seg * g_l
        stereo[i0:i1, 1] += seg * g_r
        per_speaker_mono[ev["speaker"]][i0:i1] += seg

    peak = float(np.max(np.abs(stereo))) if len(stereo) else 1.0
    if peak > 0.95:
        stereo *= 0.95 / peak

    write_stereo_wav(args.out, stereo, sr)
    turns_path = out_dir / "dialogue_turns.json"
    turns_path.write_text(
        json.dumps({"engine": engine, "sample_rate": sr, "cast": speaker_cfg, "turns": timeline_events}, indent=2),
        encoding="utf-8",
    )
    print(f"[{engine}] wrote {args.out} ({total_samples / sr:.2f}s stereo, {len(turns)} turns, {len(speaker_names)} speakers)")

    if args.lipsync:
        for spk, mono_buf in per_speaker_mono.items():
            tmp_wav = out_dir / f"_stem_{spk}.wav"
            vs.write_wav_pcm16(tmp_wav, mono_buf, sr)
            ls = vs.extract_lipsync_curve(tmp_wav, fps=args.fps)
            ls["speaker"] = spk
            ls_path = out_dir / f"lipsync_{spk}.json"
            ls_path.write_text(json.dumps(ls, indent=2), encoding="utf-8")
            tmp_wav.unlink()
            print(f"[lipsync] wrote {ls_path}")


def run_doctor() -> int:
    print("Dialogue Studio Environment Check")
    print("=" * 40)
    for key, info in DIALOGUE_ENGINES.items():
        ready = _has_module(info["module"])
        status = "READY" if ready else f"missing -> {info['install']}"
        print(f"  - {key:8s} ({info['license']:10s}): {status}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Free open-source multi-speaker AI character dialogue generator.")
    p.add_argument("script", nargs="?", type=Path, help="Path to dialogue.json or [S1]/[S2] dialogue.txt")
    p.add_argument("--engine", default="auto", choices=["auto", *DIALOGUE_ENGINES.keys()])
    p.add_argument("--model", default="", help="Model override (e.g. nari-labs/Dia2-1B or nari-labs/Dia2-2B)")
    p.add_argument("--prefix-s1", type=Path, default=None, help="Dia2 reference voice WAV for speaker 1")
    p.add_argument("--prefix-s2", type=Path, default=None, help="Dia2 reference voice WAV for speaker 2")
    p.add_argument("--language", default="", help="Language for multi-cast engines")
    p.add_argument("--speed", type=float, default=1.08, help="Speech speed for Kokoro multi-cast")
    p.add_argument("--cfg", type=float, default=2.0, help="Dia2 CFG scale (default: 2.0)")
    p.add_argument("--temperature", type=float, default=0.8, help="Dia2 sampling temperature")
    p.add_argument("--sample-rate", type=int, default=48000, help="Output sample rate (default: 48000)")
    p.add_argument("--lipsync", action="store_true", help="Emit per-character lipsync_<speaker>.json curves")
    p.add_argument("--fps", type=int, default=30, help="FPS for lip-sync curves (default: 30)")
    p.add_argument("--out", type=Path, default=Path("audio/dialogue.wav"), help="Output WAV path")
    p.add_argument("--list-engines", action="store_true", help="Print supported dialogue engines as JSON")
    p.add_argument("--doctor", action="store_true", help="Check installed engines and exit")
    p.add_argument("--dry-run", action="store_true", help="Validate script & print plan without loading models")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_engines:
        print(json.dumps(DIALOGUE_ENGINES, indent=2))
        return 0
    if args.doctor:
        return run_doctor()
    if args.script is None:
        sys.exit("Provide a dialogue.json or dialogue.txt file (or use --list-engines / --doctor).")

    cast, turns = parse_dialogue(args.script)
    if not turns:
        sys.exit("Dialogue script has no turns.")

    engine = args.engine
    if engine == "auto":
        has_cuda = False
        if _has_module("torch"):
            try:
                import torch  # type: ignore

                has_cuda = bool(torch.cuda.is_available())
            except Exception:
                has_cuda = False
        if has_cuda and len(cast) <= 2 and _has_module("dia2"):
            engine = "dia2"
        elif _has_module("kokoro_onnx"):
            engine = "kokoro"
        elif _has_module("pocket_tts"):
            engine = "pocket"
        elif has_cuda and _has_module("qwen_tts"):
            engine = "qwen3"
        else:
            engine = "pocket"

    plan = {
        "engine": engine,
        "speakers": list(cast.keys()),
        "turn_count": len(turns),
        "out": str(args.out),
        "lipsync": args.lipsync,
        "turns": [{"i": t.index, "speaker": t.speaker, "text": t.text, "overlap": t.overlap} for t in turns],
    }
    if engine == "dia2":
        plan["dia2_script"] = to_dia2_script(turns)

    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return 0

    try:
        if engine == "dia2":
            run_dia2(turns, args)
        else:
            run_multicast(engine, cast, turns, args)
    except ImportError as exc:
        sys.exit(
            f"Dialogue engine '{engine}' dependency missing ({exc}).\n"
            f"Install it with:  {DIALOGUE_ENGINES[engine]['install']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
