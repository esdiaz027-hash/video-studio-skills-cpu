---
name: voice-studio
description: Free, open-source multi-engine AI voiceover, voice design, and zero-shot voice cloning skill (Pocket TTS for fast CPU cloning, Qwen3-TTS for voice design & expressive instructions, VoxCPM2 for 48kHz multilingual cloning, and Kokoro-82M for lightweight ONNX voices with voice blending). Outputs script-timed WAVs, word timestamps, SRT captions, and frame-accurate lip-sync curves for any animation skill. Use when the user runs /voice-studio or asks for AI voiceover, narration, voice cloning, custom character voices, or better free open-source TTS.
---
# /voice-studio — Open-Source AI Voiceover, Voice Design & Cloning

Generates studio-grade voiceovers locally using **100% free, commercially permissive (Apache-2.0 / MIT) open-source TTS models**—no ElevenLabs or paid API keys required.

Produces drop-in audio assets compatible with every animation skill in this repo (`stick-figure`, `zach-d-films`, `cartoon-3d-short`, `vox`, `kurzgesagt`, `anthropic`, and all 13 `build.py` skills):
- `audio/vo.wav` — silence-trimmed, beat-paced voiceover track
- `audio/line_XX.wav` & `audio/lines.json` — per-sentence stems and exact timestamps
- `audio/vo.words.json` & `audio/vo.srt` — word-level timings and subtitles (via `kit/words.py` Parakeet or `faster-whisper`)
- `audio/lipsync.json` — frame-accurate mouth-open curve (`0.0..1.0` at 30/60 fps) for `zach-d-films` (`setMouth`), `cartoon-3d-short`, `stick-figure`, `roblox`, and `sims`

---

## Choosing an Open-Source Engine

| Engine | Model & Upstream | License | Hardware | Languages | Key Superpower |
|---|---|---|---|---|---|
| **`pocket`** | [Kyutai Pocket TTS](https://github.com/kyutai-labs/pocket-tts) (100M / 18M / 7M) | MIT / CC-BY-4.0 | **CPU-only** (~6× real-time) | 7 (en, fr, de, es, it, pt, nl) | Best zero-GPU engine; supports instant WAV voice cloning on CPU |
| **`qwen3`** | [Alibaba Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) (0.6B / 1.7B) | **Apache-2.0** | GPU (4–8 GB VRAM) | 10 (en, zh, ja, ko, de, fr, ru, pt, es, it) | **Voice Design** from text description + emotion/pacing `--instruct` + 3s voice cloning |
| **`voxcpm`** | [OpenBMB VoxCPM2](https://github.com/OpenBMB/VoxCPM) (2B) | **Apache-2.0** | GPU (≥8 GB VRAM) | **30 languages** | Tokenizer-free diffusion-AR, native **48 kHz** output, Voice Design & Controllable Cloning |
| **`kokoro`** | [Kokoro-82M ONNX](https://github.com/thewh1teagle/kokoro-onnx) (82M) | **Apache-2.0** | **CPU-only** (~10× real-time) | en (+ multi-lang) | Smallest footprint (~300 MB), already bundled in `kit/setup.sh --voice`, supports **voice blending** (`af_heart:0.6+am_michael:0.4`) |

### Decision Rule
1. **CPU-only machine / fast iteration / need voice cloning on CPU** → `--engine pocket` (or `--engine kokoro` if `kit/setup.sh --voice` is already installed).
2. **Have a GPU and want to invent a custom narrator/character voice from a text prompt** → `--engine qwen3 --mode design --instruct "Warm energetic science documentary narrator, crisp American English"`.
3. **Have a GPU and want 48 kHz studio fidelity or 30 languages** → `--engine voxcpm`.
4. **Already ran `bash kit/setup.sh --voice` and want instant zero-install English VO** → `--engine kokoro`.

---

## One-Time Setup

```bash
SKILL_DIR="<base directory of this skill>"
KIT=$(python3 -c 'import os,sys;print(os.path.realpath(os.path.join(sys.argv[1],"..","..","kit")))' "$SKILL_DIR")
PY="$KIT/.venv/bin/python"

# Option A: Fast CPU voice stack (Kokoro + Parakeet word alignment + Pocket TTS)
bash "$KIT/setup.sh" --voice

# Option B: Add Pocket TTS (CPU voice cloning, MIT) to an existing venv
"$KIT/.venv/bin/pip" install pocket-tts scipy

# Option C: Add Qwen3-TTS (Apache-2.0 Voice Design + 3s Clone, GPU recommended)
"$KIT/.venv/bin/pip" install -U qwen-tts soundfile

# Option D: Add VoxCPM2 (Apache-2.0 48kHz 30-language Voice Design + Clone, GPU ≥8GB)
"$KIT/.venv/bin/pip" install -U voxcpm soundfile
```

Check what is currently installed on this machine:
```bash
python3 "$SKILL_DIR/generate.py" --doctor
```

---

## Script Input Formats

`generate.py` accepts `--text "..."`, a plain `.txt` file (one line per sentence), or a `script.json` file in either format:

**1. Simple sentence list** (100% compatible with `stick-figure` and `zach-d-films`):
```json
[
  "Could ancient Roman armor actually stop a modern bullet?",
  "Most people assume solid steel plate would bounce it right off.",
  "But physics has a nasty surprise."
]
```

**2. Rich cue objects** (per-line emotion/direction, speaker override, and custom beat pauses):
```json
[
  {
    "text": "Could ancient Roman armor actually stop a modern bullet?",
    "instruct": "Curious, punchy YouTube Shorts hook, brisk pace",
    "pause": 0.28
  },
  {
    "text": "Most people assume solid steel plate would bounce it right off.",
    "instruct": "Conversational, matter-of-fact narrator"
  },
  {
    "text": "But physics has a nasty surprise.",
    "instruct": "Drop pitch slightly, dramatic suspenseful reveal",
    "pause": 0.35
  }
]
```

---

## CLI Usage

```bash
# 1. Inspect available engines & check installation
python3 skills/voice-studio/generate.py --list-engines
python3 skills/voice-studio/generate.py --doctor

# 2. Pocket TTS (CPU, fast, built-in voice or WAV clone)
"$PY" skills/voice-studio/generate.py script.json --engine pocket --voice marius --out audio/vo.wav
"$PY" skills/voice-studio/generate.py script.json --engine pocket --ref-audio my_voice.wav --out audio/vo.wav

# 3. Qwen3-TTS Voice Design (invent any voice from natural language)
"$PY" skills/voice-studio/generate.py script.json --engine qwen3 --mode design \
  --instruct "Energetic young science explainer narrator, clear diction, slight smile" \
  --consistent --out audio/vo.wav

# 4. Qwen3-TTS Expressive CustomVoice (9 built-in speakers + emotion control)
"$PY" skills/voice-studio/generate.py script.json --engine qwen3 --mode custom \
  --voice Ryan --instruct "Excited, fast-paced storytelling" --out audio/vo.wav

# 5. Qwen3-TTS 3-Second Voice Clone
"$PY" skills/voice-studio/generate.py script.json --engine qwen3 --mode clone \
  --ref-audio narrator_ref.wav --ref-text "Exact transcript of the reference clip." \
  --out audio/vo.wav

# 6. VoxCPM2 48kHz Voice Design or Controllable Clone
"$PY" skills/voice-studio/generate.py script.json --engine voxcpm --mode design \
  --instruct "Warm male documentary narrator, calm and authoritative" --out audio/vo.wav
"$PY" skills/voice-studio/generate.py script.json --engine voxcpm --mode clone \
  --ref-audio narrator_ref.wav --instruct "slightly faster, enthusiastic tone" --out audio/vo.wav

# 7. Kokoro-82M CPU with Voice Blending (zero extra downloads beyond --voice)
"$PY" skills/voice-studio/generate.py script.json --engine kokoro \
  --voice "am_michael:0.65+af_heart:0.35" --speed 1.10 --out audio/vo.wav

# 8. Add word timestamps, SRT subtitles, and 30fps lip-sync mouth curve
"$PY" skills/voice-studio/generate.py script.json --engine auto \
  --align --srt --lipsync --fps 30 --out audio/vo.wav
```

---

## Integration with Animation Skills

- **`stick-figure`**: Pass `pocket`, `qwen3`, or `voxcpm` directly to `make.sh`:
  ```bash
  bash skills/stick-figure/engine/make.sh ./my-reel pocket
  ```
- **`zach-d-films` / `zach-3d-films`**: Run `generate.py script.json --engine auto --align --lipsync --out audio/vo.wav`, then run `python3 captions.py audio/vo.words.json` to paste `CAPTIONS` & `DURATION` into `src/shots.js`. Drive `human.setMouth(...)` from `audio/lipsync.json`!
- **`cartoon-3d-short`**: Generate `voice.wav` at 48 kHz (`--engine voxcpm` or `--engine qwen3`), align with `--align`, and pass straight into `templates/audio/mix.py`.
- **All 13 `build.py` skills (`vox`, `kurzgesagt`, `anthropic`, `graph`, `breakdown`, etc.)**: Generate `audio/vo.wav`, then combine with `sfx-foley`, `music-score`, and `audio-master` to mux mastered audio onto the rendered `.mp4`.

---

## Ethical Voice Cloning Rules

Only clone voices you recorded yourself, voices with explicit written permission, or openly licensed public-domain / CC-licensed voice samples (such as `kyutai/tts-voices`). Never impersonate real individuals without consent.
