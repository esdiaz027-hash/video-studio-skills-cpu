#!/usr/bin/env python3
"""CPU-First multi-engine free open-source AI voiceover, voice design, and cloning CLI.

CPU-Native Engines (zero GPU required, 100% free & open-source):
  - kokoro  : Kokoro-82M ONNX (Apache-2.0, ~10x real-time on CPU + voice blending)
  - pocket  : Kyutai Pocket TTS (MIT, 100M/18M/7M/2M + int8 --quantize, 6-25x real-time CPU + WAV cloning)
  - piper   : Piper ONNX TTS (MIT, 20-40x real-time on CPU, 50+ languages, ~60 MB models)

Optional GPU / Cloud Engines (also supported):
  - qwen3   : Alibaba Qwen3-TTS (Apache-2.0, VoiceDesign / CustomVoice / 3s Clone)
  - voxcpm  : OpenBMB VoxCPM2 (Apache-2.0, 48 kHz studio audio, 30 langs)

Includes SHA-256 line-level disk caching (audio/.tts_cache/) so editing 1 sentence
never re-synthesizes unchanged lines!
"""
from __future__ import annotations

import argparse
import array
import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "kit"

# Optimal CPU thread budget so ONNX / PyTorch don't oversubscribe cores
CPU_THREADS = max(1, min(4, os.cpu_count() or 2))
os.environ.setdefault("OMP_NUM_THREADS", str(CPU_THREADS))
os.environ.setdefault("MKL_NUM_THREADS", str(CPU_THREADS))

ENGINES: dict[str, dict[str, Any]] = {
    "kokoro": {
        "name": "Kokoro-82M ONNX (CPU-First)",
        "license": "Apache-2.0",
        "hardware": "CPU (~10x real-time, ONNX Runtime)",
        "languages": ["en-us", "en-gb", "es", "fr-fr", "it", "pt-br", "ja", "zh"],
        "modes": ["preset", "blend"],
        "default_voice": "am_michael",
        "install": "bash kit/setup.sh --voice",
        "module": "kokoro_onnx",
        "cpu_native": True,
    },
    "pocket": {
        "name": "Kyutai Pocket TTS (CPU Cloning + Tiny 18M/7M Models)",
        "license": "MIT / CC-BY-4.0",
        "hardware": "CPU (~6x-25x real-time with int8 --quantize)",
        "languages": ["english", "french", "german", "spanish", "italian", "portuguese", "dutch"],
        "modes": ["preset", "clone"],
        "default_voice": "alba",
        "install": "bash kit/setup.sh --voice-pro",
        "module": "pocket_tts",
        "cpu_native": True,
    },
    "piper": {
        "name": "Piper ONNX TTS (Ultra-Fast CPU, 50+ Languages)",
        "license": "MIT",
        "hardware": "CPU (~20x-40x real-time, ~60 MB ONNX)",
        "languages": ["50+ languages via ONNX voice models"],
        "modes": ["preset"],
        "default_voice": "en_US-lessac-medium",
        "install": "pip install piper-tts",
        "module": "piper",
        "cpu_native": True,
    },
    "qwen3": {
        "name": "Alibaba Qwen3-TTS",
        "license": "Apache-2.0",
        "hardware": "GPU recommended (4-8 GB VRAM)",
        "languages": [
            "English", "Chinese", "Japanese", "Korean", "German",
            "French", "Russian", "Portuguese", "Spanish", "Italian",
        ],
        "modes": ["custom", "design", "clone"],
        "default_voice": "Ryan",
        "install": "pip install -U qwen-tts soundfile",
        "module": "qwen_tts",
        "cpu_native": False,
    },
    "voxcpm": {
        "name": "OpenBMB VoxCPM2",
        "license": "Apache-2.0",
        "hardware": "GPU recommended (>=8 GB VRAM, 48 kHz native)",
        "languages": ["30 languages (auto-detected from text)"],
        "modes": ["tts", "design", "clone"],
        "default_voice": "",
        "install": "pip install -U voxcpm soundfile",
        "module": "voxcpm",
        "cpu_native": False,
    },
}

POCKET_CPU_MODELS = {
    "100m": "english",
    "18m": "english_18m_2026-10",
    "7m": "english_7m_refl_2026-10",
    "2m": "english_2m_refl_2026-10",
}

POCKET_VOICES = {
    "alba": "hf://kyutai/tts-voices/alba-mackenna/casual.wav",
    "anna": "hf://kyutai/tts-voices/vctk/p228_023_enhanced.wav",
    "azelma": "hf://kyutai/tts-voices/vctk/p303_023_enhanced.wav",
    "charles": "hf://kyutai/tts-voices/vctk/p254_023_enhanced.wav",
    "cosette": "hf://kyutai/tts-voices/expresso/ex04-ex02_confused_001_channel1_499s.wav",
    "eponine": "hf://kyutai/tts-voices/vctk/p262_023_enhanced.wav",
    "estelle": "hf://kyutai/tts-voices/unmute-prod-website/developpeuse-3.wav",
    "eve": "hf://kyutai/tts-voices/vctk/p361_023_enhanced.wav",
    "fantine": "hf://kyutai/tts-voices/vctk/p244_023_enhanced.wav",
    "george": "hf://kyutai/tts-voices/vctk/p315_023_enhanced.wav",
    "jane": "hf://kyutai/tts-voices/vctk/p339_023_enhanced.wav",
    "javert": "hf://kyutai/tts-voices/voice-donations/Butter.wav",
    "jean": "hf://kyutai/tts-voices/ears/p010/freeform_speech_01_enhanced.wav",
    "marius": "hf://kyutai/tts-voices/voice-donations/Selfie.wav",
    "mary": "hf://kyutai/tts-voices/vctk/p333_023_enhanced.wav",
    "michael": "hf://kyutai/tts-voices/vctk/p360_023_enhanced.wav",
    "paul": "hf://kyutai/tts-voices/vctk/p259_023_enhanced.wav",
    "vera": "hf://kyutai/tts-voices/vctk/p229_023_enhanced.wav",
}


@dataclass
class ScriptCue:
    index: int
    text: str
    voice: str = ""
    instruct: str = ""
    language: str = ""
    speed: float | None = None
    pause: float | None = None


def _has_module(mod_name: str) -> bool:
    return importlib.util.find_spec(mod_name) is not None


def _kokoro_models_ready() -> bool:
    return (KIT / "models" / "kokoro-v1.0.onnx").is_file() and (KIT / "models" / "voices-v1.0.bin").is_file()


def _parakeet_ready() -> bool:
    return any((KIT / "models").glob("sherpa-onnx-nemo-parakeet*"))


def load_script(script_path: Path | None, text: str | None) -> list[ScriptCue]:
    if text is not None:
        raw_lines = [line.strip() for line in text.splitlines() if line.strip()]
        return [ScriptCue(index=i, text=t) for i, t in enumerate(raw_lines)]

    if script_path is None:
        raise ValueError("Provide a script.json / script.txt path or --text.")
    if not script_path.is_file():
        raise FileNotFoundError(f"Script file not found: {script_path}")

    raw_text = script_path.read_text(encoding="utf-8").strip()
    if script_path.suffix.lower() == ".json":
        data = json.loads(raw_text)
        if isinstance(data, str):
            data = [data]
        if not isinstance(data, list):
            raise ValueError("script.json must be a JSON array of strings or cue objects.")
        cues: list[ScriptCue] = []
        for i, item in enumerate(data):
            if isinstance(item, str):
                if item.strip():
                    cues.append(ScriptCue(index=len(cues), text=item.strip()))
            elif isinstance(item, dict):
                line_text = str(item.get("text", "")).strip()
                if not line_text:
                    continue
                cues.append(
                    ScriptCue(
                        index=len(cues),
                        text=line_text,
                        voice=str(item.get("voice") or item.get("speaker") or ""),
                        instruct=str(item.get("instruct") or item.get("emotion") or ""),
                        language=str(item.get("language") or ""),
                        speed=float(item["speed"]) if item.get("speed") is not None else None,
                        pause=float(item["pause"]) if item.get("pause") is not None else None,
                    )
                )
            else:
                raise ValueError(f"Unsupported cue entry at index {i}: {type(item).__name__}")
        return cues

    raw_lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    return [ScriptCue(index=i, text=t) for i, t in enumerate(raw_lines)]


def detect_best_engine(requested: str, mode: str, ref_audio: str | None, instruct: str | None) -> str:
    if requested != "auto":
        if requested not in ENGINES:
            raise ValueError(f"Unknown engine '{requested}'. Choose from: auto, {', '.join(ENGINES)}")
        return requested

    has_cuda = False
    if _has_module("torch"):
        try:
            import torch  # type: ignore

            has_cuda = bool(torch.cuda.is_available())
        except Exception:
            has_cuda = False

    if has_cuda:
        if (mode == "design" or instruct) and _has_module("qwen_tts"):
            return "qwen3"
        if _has_module("voxcpm"):
            return "voxcpm"
        if _has_module("qwen_tts"):
            return "qwen3"

    # CPU-first priority: Pocket TTS if cloning requested, else fastest ready ONNX engine
    if ref_audio and _has_module("pocket_tts"):
        return "pocket"
    if _has_module("kokoro_onnx") and _kokoro_models_ready():
        return "kokoro"
    if _has_module("pocket_tts"):
        return "pocket"
    if _has_module("piper") or shutil.which("piper"):
        return "piper"
    if _has_module("qwen_tts"):
        return "qwen3"
    if _has_module("voxcpm"):
        return "voxcpm"
    return "pocket" if ref_audio else "kokoro"


def _cache_key(engine: str, cue: ScriptCue, args: argparse.Namespace) -> str:
    payload = {
        "engine": engine,
        "text": cue.text,
        "voice": cue.voice or args.voice or ENGINES[engine]["default_voice"],
        "instruct": cue.instruct or args.instruct,
        "lang": cue.language or args.language,
        "speed": cue.speed if cue.speed is not None else args.speed,
        "ref_audio": str(args.ref_audio) if args.ref_audio else "",
        "ref_text": args.ref_text,
        "model": args.model,
        "cpu_model": args.cpu_model,
        "quantize": args.quantize,
        "sr": args.sample_rate,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def trim_silence_np(samples: Any, sr: int, threshold: float = 0.01) -> Any:
    import numpy as np

    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    idx = np.where(np.abs(arr) > threshold)[0]
    if len(idx) == 0:
        return arr
    lo = max(0, int(idx[0]) - int(0.02 * sr))
    hi = min(len(arr), int(idx[-1]) + int(0.05 * sr))
    return arr[lo:hi]


def resample_np(samples: Any, src_sr: int, dst_sr: int) -> Any:
    import numpy as np

    arr = np.asarray(samples, dtype=np.float32)
    if src_sr == dst_sr or len(arr) == 0:
        return arr
    dst_len = max(1, int(round(len(arr) * dst_sr / src_sr)))
    x_old = np.linspace(0.0, 1.0, len(arr), endpoint=False)
    x_new = np.linspace(0.0, 1.0, dst_len, endpoint=False)
    return np.interp(x_new, x_old, arr).astype(np.float32)


def read_wav_pcm16_np(path: Path) -> tuple[Any, int]:
    import numpy as np

    with wave.open(str(path), "rb") as wf:
        nch, sr, nframes = wf.getnchannels(), wf.getframerate(), wf.getnframes()
        raw = wf.readframes(nframes)
    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr, sr


def write_wav_pcm16(path: Path, samples: Any, sr: int) -> None:
    import numpy as np

    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    arr = np.clip(arr, -1.0, 1.0)
    pcm = (arr * 32767.0).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def extract_lipsync_curve(wav_path: Path, fps: int = 30) -> dict[str, Any]:
    with wave.open(str(wav_path), "rb") as wf:
        nch, sw, sr, nframes = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
        raw = wf.readframes(nframes)
    if sw != 2:
        raise ValueError(f"extract_lipsync_curve expects 16-bit PCM WAV (got {sw * 8}-bit)")

    samples = array.array("h")
    samples.frombytes(raw)
    if nch > 1:
        mono = [sum(samples[i + c] for c in range(nch)) / (nch * 32768.0) for i in range(0, len(samples), nch)]
    else:
        mono = [s / 32768.0 for s in samples]

    dur = len(mono) / float(sr) if sr else 0.0
    total_frames = max(1, int(math.ceil(dur * fps)))
    hop = max(1, int(round(sr / fps)))
    rms_vals = []
    for f in range(total_frames):
        seg = mono[f * hop : min(len(mono), (f + 1) * hop)]
        rms_vals.append(math.sqrt(sum(v * v for v in seg) / len(seg)) if seg else 0.0)

    peak = max(rms_vals) if rms_vals else 1.0
    scale = peak if peak > 1e-4 else 1.0
    frames = []
    smooth = 0.0
    for f, r in enumerate(rms_vals):
        norm = min(1.0, max(0.0, (r / scale - 0.04) / 0.86))
        alpha = 0.65 if norm > smooth else 0.35
        smooth = smooth + alpha * (norm - smooth)
        frames.append({"f": f, "t": round(f / fps, 4), "mouth": round(smooth, 3), "rms": round(r, 4)})

    return {"source": str(wav_path.name), "fps": fps, "sample_rate": sr, "duration": round(dur, 3), "frames": frames}


def write_srt_from_words(words_json: Path, srt_path: Path, max_words: int = 4) -> None:
    words = json.loads(words_json.read_text(encoding="utf-8"))

    def fmt_ts(sec: float) -> str:
        ms = int(round(max(0.0, sec) * 1000))
        h, rem = divmod(ms, 3600_000)
        m, rem = divmod(rem, 60_000)
        s, rem = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"

    blocks = []
    for idx, i in enumerate(range(0, len(words), max_words), 1):
        chunk = words[i : i + max_words]
        if not chunk:
            continue
        start = float(chunk[0]["s"])
        end = max(start + 0.15, float(chunk[-1]["e"]))
        blocks.append(f"{idx}\n{fmt_ts(start)} --> {fmt_ts(end)}\n{' '.join(str(w['w']) for w in chunk)}\n")
    srt_path.write_text("\n".join(blocks), encoding="utf-8")


def run_pocket(cues: list[ScriptCue], args: argparse.Namespace) -> tuple[list[Any], int]:
    if _has_module("torch"):
        import torch  # type: ignore

        torch.set_num_threads(CPU_THREADS)
    from pocket_tts import TTSModel  # type: ignore

    lang = args.language or POCKET_CPU_MODELS.get(args.cpu_model, "english")
    model = TTSModel.load_model(language=lang, quantize=bool(args.quantize))
    sr = int(model.sample_rate)
    state_cache: dict[str, Any] = {}

    def resolve_prompt(voice_key: str) -> str:
        if args.ref_audio:
            return str(args.ref_audio)
        v = voice_key or args.voice or "alba"
        if Path(v).is_file() or v.startswith(("hf://", "http://", "https://")):
            return v
        return POCKET_VOICES.get(v.lower(), v)

    clips = []
    for cue in cues:
        prompt_ref = resolve_prompt(cue.voice)
        if prompt_ref not in state_cache:
            state_cache[prompt_ref] = model.get_state_for_audio_prompt(prompt_ref)
        audio = model.generate_audio(state_cache[prompt_ref], cue.text)
        arr = audio.numpy() if hasattr(audio, "numpy") else audio
        clips.append(trim_silence_np(arr, sr))
    return clips, sr


def run_piper(cues: list[ScriptCue], args: argparse.Namespace) -> tuple[list[Any], int]:
    """Ultra-fast CPU ONNX TTS via Piper (20-40x real-time)."""
    piper_bin = shutil.which("piper")
    if not piper_bin and not _has_module("piper"):
        raise ImportError("piper-tts not installed")
    model_path = args.model or args.voice or str(KIT / "models" / "en_US-lessac-medium.onnx")
    clips = []
    sr = 22050
    with tempfile.TemporaryDirectory(prefix="piper_tts_") as tmp:
        for i, cue in enumerate(cues):
            out_wav = Path(tmp) / f"p_{i:02d}.wav"
            cmd = [piper_bin or sys.executable]
            if not piper_bin:
                cmd += ["-m", "piper"]
            cmd += ["--model", str(model_path), "--output_file", str(out_wav)]
            if args.speed and args.speed != 1.0:
                cmd += ["--length_scale", f"{1.0 / max(0.5, args.speed):.3f}"]
            subprocess.run(cmd, input=cue.text.encode("utf-8"), check=True)
            arr, sr = read_wav_pcm16_np(out_wav)
            clips.append(trim_silence_np(arr, sr))
    return clips, sr


def run_qwen3(cues: list[ScriptCue], args: argparse.Namespace) -> tuple[list[Any], int]:
    import torch  # type: ignore
    from qwen_tts import Qwen3TTSModel  # type: ignore

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(CPU_THREADS)
    dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
    mode = args.mode
    if mode == "auto":
        mode = "clone" if args.ref_audio else ("design" if args.instruct and not args.voice else "custom")

    size = args.model_size or ("0.6B" if device == "cpu" else "1.7B")
    if mode == "design":
        model_id = args.model or "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
    elif mode == "clone":
        model_id = args.model or f"Qwen/Qwen3-TTS-12Hz-{size}-Base"
    else:
        model_id = args.model or f"Qwen/Qwen3-TTS-12Hz-{size}-CustomVoice"

    model = Qwen3TTSModel.from_pretrained(model_id, device_map=device, dtype=dtype)
    sr = 24000
    clips = []
    if mode == "clone":
        if not args.ref_audio:
            raise ValueError("qwen3 --mode clone requires --ref-audio <wav>")
        prompt_items = model.create_voice_clone_prompt(
            ref_audio=str(args.ref_audio), ref_text=args.ref_text or "", x_vector_only_mode=not bool(args.ref_text)
        )
        for cue in cues:
            wavs, sr = model.generate_voice_clone(
                text=cue.text, language=cue.language or args.language or "English", voice_clone_prompt=prompt_items
            )
            clips.append(trim_silence_np(wavs[0], sr))
        return clips, int(sr)
    if mode == "design":
        base_instruct = args.instruct or "Warm, clear documentary narrator, natural pacing"
        for cue in cues:
            wavs, sr = model.generate_voice_design(
                text=cue.text, language=cue.language or args.language or "English", instruct=cue.instruct or base_instruct
            )
            clips.append(trim_silence_np(wavs[0], sr))
        return clips, int(sr)
    for cue in cues:
        wavs, sr = model.generate_custom_voice(
            text=cue.text,
            language=cue.language or args.language or "English",
            speaker=cue.voice or args.voice or "Ryan",
            instruct=cue.instruct or args.instruct or "",
        )
        clips.append(trim_silence_np(wavs[0], sr))
    return clips, int(sr)


def run_voxcpm(cues: list[ScriptCue], args: argparse.Namespace) -> tuple[list[Any], int]:
    from voxcpm import VoxCPM  # type: ignore

    model = VoxCPM.from_pretrained(args.model or "openbmb/VoxCPM2", load_denoiser=False)
    sr = int(model.tts_model.sample_rate)
    clips = []
    for cue in cues:
        style = cue.instruct or args.instruct or ""
        kwargs: dict[str, Any] = {
            "text": f"({style}){cue.text}" if style else cue.text,
            "cfg_value": args.cfg,
            "inference_timesteps": args.steps,
        }
        if args.seed is not None:
            kwargs["seed"] = args.seed
        if args.ref_audio:
            kwargs["reference_wav_path"] = str(args.ref_audio)
            if args.ref_text:
                kwargs["prompt_wav_path"] = str(args.ref_audio)
                kwargs["prompt_text"] = args.ref_text
        clips.append(trim_silence_np(model.generate(**kwargs), sr))
    return clips, sr


def run_kokoro(cues: list[ScriptCue], args: argparse.Namespace) -> tuple[list[Any], int]:
    import espeakng_loader  # type: ignore
    from kokoro_onnx import EspeakConfig, Kokoro  # type: ignore

    data = espeakng_loader.get_data_path()
    if len(data) > 100:
        short = os.path.join(tempfile.gettempdir(), "kokoro-espeak-ng-data")
        if not os.path.exists(os.path.join(short, "phontab")):
            shutil.rmtree(short, ignore_errors=True)
            shutil.copytree(data, short)
        data = short
    espeak = EspeakConfig(lib_path=espeakng_loader.get_library_path(), data_path=data)

    model_path = KIT / "models" / "kokoro-v1.0.onnx"
    voices_path = KIT / "models" / "voices-v1.0.bin"
    if not model_path.is_file() or not voices_path.is_file():
        raise FileNotFoundError(f"Kokoro models missing in {KIT / 'models'}. Run: bash {KIT / 'setup.sh'} --voice")
    kokoro = Kokoro(str(model_path), str(voices_path), espeak_config=espeak)

    def resolve_voice(spec: str) -> Any:
        if "+" not in spec:
            return spec
        blended = None
        total_w = 0.0
        for part in spec.split("+"):
            vname, w = (part.split(":", 1)[0], float(part.split(":", 1)[1])) if ":" in part else (part, 1.0)
            style = kokoro.get_voice_style(vname.strip())
            blended = style * w if blended is None else blended + style * w
            total_w += w
        return blended / max(total_w, 1e-6)

    clips = []
    sr = 24000
    for cue in cues:
        v_spec = cue.voice or args.voice or "am_michael"
        spd = cue.speed if cue.speed is not None else args.speed
        lang = cue.language or args.language or "en-us"
        samples, sr = kokoro.create(cue.text, voice=resolve_voice(v_spec), speed=spd, lang=lang)
        clips.append(trim_silence_np(samples, int(sr)))
    return clips, int(sr)


def run_doctor() -> int:
    print("Voice Studio (CPU-First) Environment Check")
    print("=" * 44)
    print(f"Python:   {sys.executable} ({sys.version.split()[0]})")
    print(f"CPU:      {os.cpu_count() or 1} cores (OMP_NUM_THREADS={CPU_THREADS})")
    print(f"FFmpeg:   {shutil.which('ffmpeg') or 'NOT FOUND'}")

    print("\nCPU-Native TTS Engines (Zero GPU Needed):")
    for key in ("kokoro", "pocket", "piper"):
        info = ENGINES[key]
        ready = _has_module(info["module"]) or (key == "piper" and bool(shutil.which("piper")))
        if key == "kokoro":
            ready = ready and _kokoro_models_ready()
        print(f"  - {key:8s} ({info['license']:13s}): {'READY' if ready else 'missing -> ' + info['install']}")

    print("\nOptional GPU Engines:")
    for key in ("qwen3", "voxcpm"):
        info = ENGINES[key]
        ready = _has_module(info["module"])
        print(f"  - {key:8s} ({info['license']:13s}): {'READY' if ready else 'optional -> ' + info['install']}")

    print("\nWord Alignment (Multi-Threaded CPU):")
    parakeet = _has_module("sherpa_onnx") and _parakeet_ready()
    print(f"  - parakeet (kit/words.py): {'READY' if parakeet else 'missing -> bash kit/setup.sh --voice'}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="CPU-first free open-source AI voiceover & voice cloning CLI.")
    p.add_argument("script", nargs="?", type=Path, help="Path to script.json or script.txt")
    p.add_argument("--text", type=str, default=None, help="Direct text (or multiline text) to speak")
    p.add_argument("--engine", default="auto", choices=["auto", *ENGINES.keys()], help="TTS engine (default: auto CPU-first)")
    p.add_argument("--mode", default="auto", choices=["auto", "preset", "custom", "design", "clone", "tts", "blend"])
    p.add_argument("--voice", default="", help="Speaker name or Kokoro blend (e.g. am_michael:0.6+af_heart:0.4)")
    p.add_argument("--instruct", default="", help="Voice design or emotion/pacing direction")
    p.add_argument("--ref-audio", type=Path, default=None, help="Reference WAV/MP3 for zero-shot voice cloning")
    p.add_argument("--ref-text", default="", help="Transcript of --ref-audio")
    p.add_argument("--language", default="", help="Language name/code")
    p.add_argument("--model", default="", help="Explicit model ID or local ONNX path")
    p.add_argument("--model-size", default="", choices=["", "0.6B", "1.7B"], help="Qwen3-TTS size")
    p.add_argument("--cpu-model", default="100m", choices=list(POCKET_CPU_MODELS.keys()), help="Pocket TTS CPU size (100m/18m/7m/2m)")
    p.add_argument("--quantize", action="store_true", help="Enable int8 quantization on Pocket TTS for faster CPU inference")
    p.add_argument("--no-cache", action="store_true", help="Bypass per-line SHA-256 disk cache")
    p.add_argument("--consistent", action="store_true", help="Qwen3 VoiceDesign: design line 0 then clone")
    p.add_argument("--speed", type=float, default=1.10, help="Speech rate (Kokoro/Piper; default: 1.10)")
    p.add_argument("--gap", type=float, default=0.12, help="Base pause in seconds between lines")
    p.add_argument("--sample-rate", type=int, default=48000, help="Output WAV sample rate (default: 48000)")
    p.add_argument("--cfg", type=float, default=2.0)
    p.add_argument("--steps", type=int, default=10)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--out", type=Path, default=Path("audio/vo.wav"))
    p.add_argument("--align", action="store_true", help="Run word-level alignment (<out>.words.json)")
    p.add_argument("--srt", action="store_true", help="Write SRT captions alongside <out>.words.json")
    p.add_argument("--lipsync", action="store_true", help="Extract mouth-open curve (lipsync.json)")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--list-engines", action="store_true")
    p.add_argument("--doctor", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_engines:
        print(json.dumps(ENGINES, indent=2))
        return 0
    if args.doctor:
        return run_doctor()

    cues = load_script(args.script, args.text)
    if not cues:
        sys.exit("Script contains no speakable lines.")

    engine = detect_best_engine(args.engine, args.mode, str(args.ref_audio) if args.ref_audio else None, args.instruct)

    plan = {
        "engine": engine,
        "engine_info": ENGINES[engine]["name"],
        "cpu_native": ENGINES[engine]["cpu_native"],
        "license": ENGINES[engine]["license"],
        "mode": args.mode,
        "voice": args.voice or ENGINES[engine]["default_voice"],
        "cpu_model": args.cpu_model,
        "quantize": args.quantize,
        "cache_enabled": not args.no_cache,
        "sample_rate": args.sample_rate,
        "lines": len(cues),
        "out": str(args.out),
        "cues": [{"i": c.index, "text": c.text, "voice": c.voice, "pause": c.pause} for c in cues],
    }
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return 0

    try:
        import numpy as np
    except ImportError as exc:
        sys.exit(f"numpy is required for synthesis ({exc}). Install with: pip install numpy")

    out_dir = args.out.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / ".tts_cache"
    target_sr = args.sample_rate

    # Check SHA-256 per-line disk cache so edits only re-synthesize changed sentences
    cached_clips: dict[int, Any] = {}
    uncached_cues: list[ScriptCue] = []
    if not args.no_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        for cue in cues:
            cfile = cache_dir / f"{_cache_key(engine, cue, args)}.wav"
            if cfile.is_file():
                arr, sr = read_wav_pcm16_np(cfile)
                cached_clips[cue.index] = resample_np(arr, sr, target_sr)
            else:
                uncached_cues.append(cue)
    else:
        uncached_cues = list(cues)

    if uncached_cues:
        runners = {
            "kokoro": run_kokoro,
            "pocket": run_pocket,
            "piper": run_piper,
            "qwen3": run_qwen3,
            "voxcpm": run_voxcpm,
        }
        try:
            new_clips, native_sr = runners[engine](uncached_cues, args)
        except ImportError as exc:
            sys.exit(f"Engine '{engine}' dependency missing ({exc}).\nInstall it with:  {ENGINES[engine]['install']}")

        for cue, clip in zip(uncached_cues, new_clips):
            resampled = resample_np(clip, native_sr, target_sr)
            cached_clips[cue.index] = resampled
            if not args.no_cache:
                cfile = cache_dir / f"{_cache_key(engine, cue, args)}.wav"
                write_wav_pcm16(cfile, resampled, target_sr)

    merged: list[Any] = []
    meta: list[dict[str, Any]] = []
    t = 0.0
    for cue in cues:
        resampled = cached_clips[cue.index]
        write_wav_pcm16(out_dir / f"line_{cue.index:02d}.wav", resampled, target_sr)
        dur = len(resampled) / float(target_sr)
        meta.append({
            "i": cue.index,
            "text": cue.text,
            "voice": cue.voice or args.voice or ENGINES[engine]["default_voice"],
            "start": round(t, 3),
            "dur": round(dur, 3),
        })
        merged.append(resampled)
        gap = cue.pause if cue.pause is not None else args.gap + (0.12 if cue.index == 0 or cue.text.rstrip().endswith(("?", "!")) else 0.0)
        if gap > 0:
            merged.append(np.zeros(int(round(gap * target_sr)), dtype=np.float32))
        t += dur + max(0.0, gap)

    full_vo = np.concatenate(merged) if merged else np.zeros(target_sr // 10, dtype=np.float32)
    write_wav_pcm16(args.out, full_vo, target_sr)
    (out_dir / "lines.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    hits = len(cues) - len(uncached_cues)
    print(f"[{engine}] wrote {args.out} ({len(full_vo) / target_sr:.2f}s, {target_sr} Hz, {len(cues)} lines, cache_hits={hits})")

    if args.lipsync:
        ls = extract_lipsync_curve(args.out, fps=args.fps)
        ls_path = out_dir / "lipsync.json"
        ls_path.write_text(json.dumps(ls, indent=2), encoding="utf-8")
        print(f"[lipsync] wrote {ls_path} ({len(ls['frames'])} frames @ {args.fps} fps)")

    if args.align:
        words_py = KIT / "words.py"
        if args.script is not None and args.script.suffix.lower() == ".json":
            script_for_align = args.script
            tmp_script = None
        else:
            tmp_script = out_dir / "_script_align.json"
            tmp_script.write_text(json.dumps([c.text for c in cues], indent=2), encoding="utf-8")
            script_for_align = tmp_script
        try:
            subprocess.run([sys.executable, str(words_py), str(args.out), str(script_for_align)], check=True)
            words_out = args.out.with_suffix(".words.json")
            if args.srt and words_out.is_file():
                srt_out = args.out.with_suffix(".srt")
                write_srt_from_words(words_out, srt_out)
                print(f"[srt] wrote {srt_out}")
        finally:
            if tmp_script and tmp_script.exists():
                tmp_script.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
