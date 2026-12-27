---
name: music-score
description: Free, open-source AI background music and animation underscore composer powered by ACE-Step 1.5 (MIT, <4GB VRAM or CPU/Metal, 10s-10min tracks with BPM/key control) plus a built-in zero-GPU procedural underscore synthesizer with style presets matched to all 18 animation styles and beat-grid export (beats.json). Use when the user runs /music-score or asks for AI background music, royalty-free underscore, soundtrack, or beat-synced music for animations.
---
# /music-score — Open-Source AI Background Music & Animation Underscores

Composes original, royalty-free background music and beat-locked underscores tailored to every visual style in `video-studio-skills`, using **ACE-Step 1.5 (MIT License)** for commercial-grade local AI music or the **built-in pure-Python procedural composer** for instant zero-GPU underscores.

Every track automatically exports a **`beats.json`** beat & downbeat grid so your animation can snap camera cuts, zooms, and text reveals right onto the musical beat.

---

## Engines

| Engine | Upstream | License | Hardware | Output |
|---|---|---|---|---|
| **`acestep-api`** | [ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5) local API (`uv run acestep-api`) | **MIT** | GPU (<4 GB VRAM with offload) / MPS / CPU | Commercial-grade 48 kHz stereo AI music (10s–10 min, BPM/key/lyrics/instrumental control) |
| **`acestep`** | [ACE-Step Python Pipeline](https://github.com/ACE-Music/ACE-Step) | **Apache-2.0 / MIT** | GPU (≥8 GB VRAM) | Direct Python library invocation without running a background server |
| **`synth`** | Built-in Procedural Underscore Composer | **MIT** (Pure Python stdlib) | **CPU-only (instant, zero installs)** | Clean 48 kHz stereo chords, warm sub pulse, arpeggios, and gentle percussion tailored to each animation style |

---

## Built-In Style Presets (Matched to All 18 Visual Skills)

| `--style` | BPM | Key | Musical Mood & Instrumentation |
|---|---|---|---|
| `vox` | 108 | Dmin | Investigative plucked marimba, muted upright bass, subtle brush pulse |
| `kurzgesagt` | 118 | Cmaj | Sparkling analog synth arpeggios, cosmic warm pad, soft electronic pulse |
| `anthropic` | 76 | Fmaj | Quiet cinematic Rhodes & warm tape ambient swells, zero drums |
| `stick-figure` | 124 | Gmaj | Playful pizzicato strings, bouncy marimba, light woodblock groove |
| `zach-d-films` | 114 | Amin | Tense rhythmic documentary synth pulse, tight muted bass, building curiosity |
| `cartoon-3d-short` | 116 | Bmaj | Jaunty storybook brass/woodwind march bounce, crisp snare tap |
| `dan-koe` | 84 | Amin | Minimal dark ambient felt piano, deep sub drone, sparse reflective space |
| `minimalistic-graphics` | 92 | Cmaj | Clean minimal electronic pulse, soft bell harmonics |
| `graph` | 110 | Emaj | Modern tech corporate momentum, crisp synth plucks |
| `breakdown` | 104 | Dmin | Sleek industrial precision tech bed, subtle sub kick, glassy tones |
| `map-route` | 116 | Fmaj | Breezy city commute lo-fi keys and crisp hi-hat groove |
| `minecraft` | 86 | Cmaj | Calm nostalgic blocky solo piano and warm ambient synth |
| `roblox` | 128 | Gmaj | Upbeat energetic game synth lead and bouncy bass |
| `low-poly` | 88 | Amin | Nostalgic PS1 snow-platform ambient chords, soft lo-fi tape warmth |
| `ps2` | 132 | Emin | Early-2000s wet-neon night breakbeat synth chase |
| `sims` | 122 | Cmaj | Cheerful 2004 life-sim acoustic piano & marimba build-mode groove |

---

## Setup (Optional AI Music Backend)

```bash
# Built-in procedural underscore works immediately with ZERO install.

# Optional: Install ACE-Step 1.5 (MIT, <4GB VRAM / Apple Silicon / CPU):
git clone https://github.com/ACE-Music/ACE-Step-1.5.git
cd ACE-Step-1.5
uv sync
uv run acestep-api   # Starts local REST API on http://localhost:8001
```

---

## CLI Usage

```bash
# 1. List all built-in animation style presets & check installed backends
python3 skills/music-score/compose.py presets
python3 skills/music-score/compose.py doctor

# 2. Compose a 30s style-matched underscore on CPU (instant, outputs music.wav + beats.json)
python3 skills/music-score/compose.py generate --style vox --duration 30 --out audio/music.wav

# 3. Compose studio-grade AI music via local ACE-Step 1.5 API
python3 skills/music-score/compose.py generate --engine acestep-api \
  --style kurzgesagt --duration 35 --out audio/music.wav

# 4. Custom prompt + BPM + key
python3 skills/music-score/compose.py generate --engine auto \
  --prompt "cinematic investigative documentary underscore, plucked strings, warm analog bass, instrumental only" \
  --bpm 112 --key Dmin --duration 40 --out audio/music.wav
```

---

## Mixing Rule

Always mix generated music under voiceover using **`audio-master`** (sidechain auto-ducking `-12 dB` under voice, `-14 LUFS` broadcast master). Never drop raw full-volume music directly under narration.
