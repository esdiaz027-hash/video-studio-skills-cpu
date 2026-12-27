---
name: dialogue-studio
description: Free, open-source multi-speaker AI character dialogue and emotional voice acting skill powered by Dia2 (Apache-2.0 streaming 2-speaker dialogue with laughs, sighs, gasps) plus multi-cast fallback engines (Qwen3-TTS, Pocket TTS CPU, VoxCPM2, Kokoro) with stereo panning, conversational overlap, and per-character lip-sync curves. Use when the user runs /dialogue-studio or asks for a two-character conversation, animated skit, multi-voice scene, or expressive emotional voice acting.
---
# /dialogue-studio — Open-Source Multi-Speaker Character Dialogue

Brings animated characters to life with natural back-and-forth conversations, overlapping reactions, non-verbal acting (`(laughs)`, `(sighs)`, `(gasps)`), subtle left/right stereo placement, and **per-character lip-sync curves** (`lipsync_<speaker>.json`) so each character's mouth animates only when *they* speak.

Works seamlessly with character-driven skills: `stick-figure`, `zach-d-films`, `cartoon-3d-short`, `roblox`, `sims`, `low-poly`, and `ps2`.

---

## Engines (100% Free & Open-Source)

| Engine | Model & Upstream | License | Speakers | Best For |
|---|---|---|---|---|
| **`dia2`** | [Nari Labs Dia2](https://github.com/nari-labs/dia2) (`Dia2-1B` / `Dia2-2B`) | **Apache-2.0** | 2 (`[S1]`, `[S2]`) | Ultra-natural back-and-forth English banter, interruptions, `(laughs)`, `(sighs)`, `(gasps)` in a single coherent pass (GPU) |
| **`qwen3`** | [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) Multi-Cast | **Apache-2.0** | Unlimited | 3+ characters, 10 languages, per-character voice design & per-line emotion instructions (GPU) |
| **`pocket`** | [Kyutai Pocket TTS](https://github.com/kyutai-labs/pocket-tts) Multi-Cast | MIT | Unlimited | **CPU-only** multi-character conversations with instant WAV voice cloning |
| **`kokoro`** | [Kokoro-82M ONNX](https://github.com/thewh1teagle/kokoro-onnx) Multi-Cast | **Apache-2.0** | Unlimited | Fast **CPU-only** multi-character scenes using `kit/setup.sh --voice` models |

---

## Dialogue Input Formats

### 1. Dia2 Transcript Format (`dialogue.txt`)
```text
[S1] Wait, did you seriously just step on the floor? (gasps)
[S2]Relax! It's just orange carpet— (laughs) wait why is it glowing?!
[S1] Because the floor is literally lava! Jump on the desk!
```

### 2. Structured Multi-Character Script (`dialogue.json`)
```json
{
  "cast": {
    "alex": {
      "voice": "marius",
      "qwen_speaker": "Ryan",
      "instruct": "Energetic teenager, slightly panicked",
      "pan": -0.3
    },
    "sam": {
      "voice": "alba",
      "qwen_speaker": "Vivian",
      "instruct": "Calm, sarcastic best friend",
      "pan": 0.3
    }
  },
  "turns": [
    {"speaker": "alex", "text": "Wait, did you seriously just step on the floor?", "instruct": "shocked gasp"},
    {"speaker": "sam", "text": "Relax, it's just orange carpet... wait, why is it glowing?", "overlap": 0.08},
    {"speaker": "alex", "text": "Because the floor is literally lava! Jump on the desk!", "pause": 0.2}
  ]
}
```

---

## Setup

```bash
# Dia2 (GPU, Apache-2.0, requires uv / PyTorch + CUDA)
git clone https://github.com/nari-labs/dia2.git && cd dia2 && uv sync

# Or use multi-cast engines directly in kit/.venv:
# - Pocket TTS (CPU): pip install pocket-tts scipy
# - Qwen3-TTS (GPU):  pip install -U qwen-tts soundfile
# - Kokoro (CPU):     bash kit/setup.sh --voice
```

---

## CLI Usage

```bash
# Inspect supported dialogue engines & installed backends
python3 skills/dialogue-studio/dialogue.py --list-engines
python3 skills/dialogue-studio/dialogue.py --doctor

# Validate a dialogue script without running models
python3 skills/dialogue-studio/dialogue.py dialogue.json --dry-run

# Dia2 native 2-speaker expressive dialogue (with optional voice-prefix clips for stability)
python3 skills/dialogue-studio/dialogue.py dialogue.txt --engine dia2 \
  --model nari-labs/Dia2-2B \
  --prefix-s1 voice_a.wav --prefix-s2 voice_b.wav \
  --out audio/dialogue.wav

# Multi-cast stereo dialogue on CPU (Pocket TTS) with per-character lip-sync curves
python3 skills/dialogue-studio/dialogue.py dialogue.json --engine pocket \
  --lipsync --fps 30 --out audio/dialogue.wav

# Multi-cast emotional dialogue on GPU (Qwen3-TTS)
python3 skills/dialogue-studio/dialogue.py dialogue.json --engine qwen3 \
  --lipsync --fps 30 --out audio/dialogue.wav
```

---

## Outputs

- `audio/dialogue.wav` — full stereo 48 kHz dialogue master (with subtle stereo panning per character in multi-cast mode)
- `audio/dialogue_turns.json` — exact `[start, end, speaker, text]` timeline for shot cutting and camera reactions (cut to speaker 2–3 frames before they speak!)
- `audio/turn_XX_<speaker>.wav` — isolated per-turn dry stems (multi-cast mode)
- `audio/lipsync_<speaker>.json` — per-character mouth-open curve (`0.0..1.0` at 30/60 fps) so silent characters keep their mouths closed while the active speaker talks!
