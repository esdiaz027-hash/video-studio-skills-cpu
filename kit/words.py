#!/usr/bin/env python3
"""Align a voiceover WAV file to a script JSON file and emit word timestamps.

Usage:
    python3 kit/words.py audio/vo.wav script.json
Writes <audio_stem>.words.json (e.g. audio/vo.words.json) containing:
    [{"w": "Word", "s": 0.12, "e": 0.45}, ...]
compatible with skills/zach-d-films/engine/captions.py.
"""
from __future__ import annotations

import difflib
import glob
import json
import os
import re
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)

    audio_path = Path(sys.argv[1])
    script_path = Path(sys.argv[2])
    if not audio_path.is_file():
        sys.exit(f"audio file not found: {audio_path}")
    if not script_path.is_file():
        sys.exit(f"script file not found: {script_path}")

    try:
        import numpy as np
        import sherpa_onnx
        import soundfile as sf
    except ImportError as exc:
        sys.exit(
            f"Missing voice dependency ({exc}). Run:  bash {KIT / 'setup.sh'} --voice\n"
            f"Then invoke this script with:  {KIT / '.venv/bin/python'} {__file__} ..."
        )

    model_dirs = glob.glob(str(KIT / "models" / "sherpa-onnx-nemo-parakeet*"))
    if not model_dirs:
        sys.exit(f"Word-timing model is missing. Run:  bash {KIT / 'setup.sh'} --voice")
    d = model_dirs[0]

    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=f"{d}/encoder.int8.onnx",
        decoder=f"{d}/decoder.int8.onnx",
        joiner=f"{d}/joiner.int8.onnx",
        tokens=f"{d}/tokens.txt",
        model_type="nemo_transducer",
        num_threads=min(4, os.cpu_count() or 2),
    )

    samples, sr = sf.read(str(audio_path), dtype="float32")
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    if sr != 16000:
        n = int(len(samples) * 16000 / sr)
        samples = np.interp(
            np.linspace(0, len(samples) - 1, n), np.arange(len(samples)), samples
        ).astype(np.float32)
        sr = 16000

    stream = rec.create_stream()
    stream.accept_waveform(sr, samples)
    rec.decode_stream(stream)
    res = stream.result

    asr: list[list] = []
    for tok, ts in zip(res.tokens, res.timestamps):
        if tok.startswith(" ") or tok.startswith("\u2581") or not asr:
            asr.append([tok.strip(" \u2581"), float(ts)])
        else:
            asr[-1][0] += tok

    raw_script = json.loads(script_path.read_text(encoding="utf-8"))
    lines = [raw_script] if isinstance(raw_script, str) else list(raw_script)
    script_words = [w for line in lines for w in str(line).split()]

    a_norm = [_norm(w[0]) for w in asr]
    s_norm = [_norm(w) for w in script_words]
    matcher = difflib.SequenceMatcher(a=s_norm, b=a_norm, autojunk=False)
    starts: list[float | None] = [None] * len(script_words)
    for blk in matcher.get_matching_blocks():
        for k in range(blk.size):
            starts[blk.a + k] = asr[blk.b + k][1]

    dur = len(samples) / sr
    for i in range(len(script_words)):
        if starts[i] is None:
            lo = next((j for j in range(i - 1, -1, -1) if starts[j] is not None), None)
            hi = next((j for j in range(i + 1, len(script_words)) if starts[j] is not None), None)
            if lo is not None and hi is not None:
                starts[i] = starts[lo] + (starts[hi] - starts[lo]) * (i - lo) / (hi - lo)
            elif lo is not None:
                starts[i] = min(dur, starts[lo] + 0.3)
            else:
                starts[i] = 0.0

    words = []
    for i, w in enumerate(script_words):
        s = float(starts[i] or 0.0)
        e = float(starts[i + 1]) if i + 1 < len(script_words) else dur
        words.append({"w": w, "s": round(s, 3), "e": round(min(e, s + 1.2), 3)})

    out_path = audio_path.with_suffix(".words.json")
    out_path.write_text(json.dumps(words, indent=2), encoding="utf-8")
    matched = sum(b.size for b in matcher.get_matching_blocks())
    print(f"wrote {out_path} ({matched}/{len(script_words)} words matched, {dur:.2f}s)")


if __name__ == "__main__":
    main()
