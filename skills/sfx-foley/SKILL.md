---
name: sfx-foley
description: Free, open-source AI sound effects (Text-to-SFX) and video-to-audio synchronized foley skill powered by MMAudio (MIT, CVPR 2025 frame-synced video-to-audio), TangoFlux (ICLR 2026 fast 44.1kHz stereo text-to-SFX), and a built-in zero-GPU procedural foley synthesizer. Assembles sample-accurate 48kHz stereo SFX stems from a cue sheet or directly from any silent rendered animation MP4. Use when the user runs /sfx-foley or asks for AI sound effects, foley, impacts, whooshes, ambience, or video-to-audio sound design.
---
# /sfx-foley — Open-Source AI Sound Effects & Video-to-Audio Foley

Generates synchronized foley and spot sound effects for any animation in `video-studio-skills` using **100% free open-source audio AI models** plus a **zero-dependency CPU procedural foley synthesizer** that works everywhere out of the box.

---

## Engines

| Engine | Model & Upstream | License | Mode | Hardware | Best For |
|---|---|---|---|---|---|
| **`mmaudio`** | [MMAudio](https://github.com/hkchengrex/MMAudio) (`large_44k_v2`, CVPR 2025) | **MIT** | **Video-to-Audio** & Text-to-SFX | GPU (~6 GB VRAM) | Feed any silent `.mp4` animation and get **frame-synchronized** 44.1 kHz foley & ambience automatically |
| **`tangoflux`** | [TangoFlux](https://github.com/declare-lab/TangoFlux) (ICLR 2026) | Apache-2.0 / Open Weights | **Text-to-SFX** (up to 30s stereo) | GPU (~8 GB VRAM, ~3s/clip) | Crisp spot SFX from a JSON cue sheet (sword clangs, wood snaps, explosions, camera clicks, rain, crowds) |
| **`synth`** | Built-in Procedural Foley Engine | MIT (Pure Python stdlib) | **Cue Sheet Spot SFX** | **CPU-only (instant, zero installs)** | Instant whip whooshes, pops, impacts, thuds, sparks, risers, UI clicks, chimes, lava sizzles, and room tone |

---

## Setup

```bash
# Built-in synth engine: ZERO installation required (works immediately with python3)

# Optional GPU Engine 1: TangoFlux (44.1 kHz stereo Text-to-SFX)
pip install git+https://github.com/declare-lab/TangoFlux

# Optional GPU Engine 2: MMAudio (MIT Video-to-Audio frame-synced foley)
git clone https://github.com/hkchengrex/MMAudio.git
cd MMAudio && pip install -e .
```

Check installed engines:
```bash
python3 skills/sfx-foley/foley.py doctor
```

---

## Cue Sheet Format (`cues.json`)

Place every visual impact, transition, or camera move in a `cues.json` list (aligned 0–2 frames before the visual hit):

```json
[
  {"time": 0.0,  "prompt": "subtle warm room tone ambience", "preset": "room_tone", "duration": 6.0, "gain": 0.15},
  {"time": 0.85, "prompt": "fast whip pan camera whoosh",    "preset": "whip",      "duration": 0.35, "gain": 0.75, "pan": -0.2},
  {"time": 1.60, "prompt": "heavy steel plate impact thud",  "preset": "impact",    "duration": 0.55, "gain": 0.95},
  {"time": 1.65, "prompt": "bright metallic sparks crackle", "preset": "spark",     "duration": 0.60, "gain": 0.65, "pan": 0.25},
  {"time": 3.20, "prompt": "clean UI pop reveal",            "preset": "pop",       "duration": 0.18, "gain": 0.70}
]
```

Built-in `synth` presets: `whoosh`, `whip`, `impact`, `thud`, `pop`, `spark`, `ding`, `chime`, `click`, `riser`, `rumble`, `sizzle`, `footstep`, `vinyl`, `room_tone`. (If `preset` is omitted in `synth` mode, the engine automatically infers the best preset from `prompt` keywords.)

---

## CLI Usage

```bash
# 1. Inspect available SFX engines
python3 skills/sfx-foley/foley.py list-engines
python3 skills/sfx-foley/foley.py doctor

# 2. Generate spot SFX + sample-accurate 48kHz stereo stem from cues.json (CPU instant synth)
python3 skills/sfx-foley/foley.py spot cues.json --engine synth --duration 12.0 --out audio/sfx_stem.wav

# 3. Generate neural 44.1kHz stereo SFX from cues.json with TangoFlux (GPU)
python3 skills/sfx-foley/foley.py spot cues.json --engine tangoflux --steps 50 --out audio/sfx_stem.wav

# 4. Generate frame-synchronized foley directly from a rendered silent MP4 with MMAudio (GPU)
python3 skills/sfx-foley/foley.py video silent.mp4 \
  --prompt "medieval armor clanking, bowstring twang, arrow whoosh, metallic sparks" \
  --negative-prompt "speech, voice, music, singing" \
  --out audio/foley.wav
```

---

## Sound Design Rules for Animations

1. **Land SFX 1–2 frames (30–60 ms) early or right on the hit** — perceived sync is tighter when sound leads slightly on fast cuts.
2. **Keep SFX at `-6 dB` to `-9 dB` under narration** (use `audio-master` to mix stems cleanly).
3. **Always pass `--negative-prompt "speech, voice, music, singing"` to MMAudio** so video-to-audio foley never hallucinates garbled voices or unwanted music over your narrator.
4. **Layer neural ambience + crisp procedural transients**: MMAudio/TangoFlux ambience + `synth` whip/pop transitions gives ultra-clean YouTube Shorts punch.
