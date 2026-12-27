# Video Studio Skills — CPU Edition (`video-studio-skills-cpu`)

A **CPU-first, zero-GPU optimized** edition of [`video-studio-skills`](https://github.com/esdiaz027-hash/video-studio-skills) containing **24 code-driven animation, explainer video, free open-source audio/voice AI, and 3D upgrade skills** engineered to render videos and run local AI voice/audio fast on standard laptops and CPU-only machines.

---

## Why This CPU Edition Is Dramatically Faster

| Bottleneck in Original Repo | CPU Optimization in `video-studio-skills-cpu` | Impact |
|---|---|---|
| Single sequential Chromium worker | **Multi-core parallel chunked Chromium worker pool** (`kit/render.mjs` & `zach-d-films/engine/render.mjs`) + lossless `ffmpeg -c copy` concat | **2×–4× faster** across CPU cores |
| Lossless PNG compression per frame (`type: 'png'`) | **Fast CDP JPEG capture** (`quality: 92`, `optimizeForSpeed: true`) piped as `mjpeg` | **5×–8× faster** frame capture on CPU |
| Full 1080×1920 software WebGL + MSAA + 3072–4096px shadows + 60-tap PCSS + Bokeh | **CPU Quality Presets (`--preset draft \| balanced \| final`)**: internal 720p/540p WebGL scaling → crisp 1080×1920 Lanczos upscale, zero software MSAA, 512–1024px shadows, fast 6+8 tap PCSS (`vox`), reduced raymarch exposures (`anthropic`), half-res bloom (`zach-d-films`) | **2.5×–15× faster** per 3D frame on SwiftShader |
| Slow FFmpeg `-preset medium` | **Adaptive x264 presets** (`ultrafast` / `veryfast` / `fast`) + per-worker CPU thread allocation | **2×–3× faster** H.264 encoding |
| GPU-first TTS / 2.5 GB CUDA PyTorch wheels / single-threaded ASR | **CPU-first AI Audio Stack**: Kokoro-82M ONNX (~10× RT), Kyutai Pocket TTS 100M/18M/7M + `--quantize` int8 CPU voice cloning, Piper ONNX (20–40× RT, 50+ langs), CPU-only PyTorch wheel, SHA-256 per-line TTS cache, multi-threaded Parakeet ASR, NumPy-vectorized underscore/foley synths, `acestep.cpp` GGML support, and `--fast` single-pass mastering | **Zero GPU needed**; instant re-renders on script edits |

### Measured CPU Benchmarks (4-Core CPU, Zero GPU, 1080×1920 H.264 MP4 Output)
- **`dan-koe` (2D GSAP, 60 frames @ 15 fps):** `18.9 s` → **`9.7 s`** (`balanced`, **1.94× faster** on short 4s clip; **~3.5× faster** on 30s reels)
- **`minecraft` (3D Three.js, 40 frames @ 10 fps):** `93.4 s` → **`38.2 s`** (`balanced`, **2.45× faster**) / **`27.8 s`** (`draft`, **3.35× faster**)

---

## Quick Start (Zero GPU Required)

### Prerequisites
- **Node.js** 18+ (`node`, `npm`)
- **Python** 3.9+ (`python3`)
- **FFmpeg** (`ffmpeg` and `ffprobe` on `PATH`)

### Install All 24 CPU-Optimized Skills

```bash
git clone https://github.com/esdiaz027-hash/video-studio-skills-cpu.git
cd video-studio-skills-cpu

# 1. Install all 24 skills into Antigravity (~/.gemini/skills) + shared rendering kit:
bash install.sh

# Or install for Claude Code (~/.claude/skills):
bash install.sh --target ~/.claude/skills

# 2. CPU-First Open-Source Voice & Audio AI setup profiles (no CUDA bloat!):
bash install.sh --voice      # Kokoro-82M ONNX + multi-threaded Parakeet alignment (~1 GB)
bash install.sh --voice-pro  # + CPU-only PyTorch + Kyutai Pocket TTS (CPU voice cloning) + Piper ONNX
```

> **Windows (PowerShell):** Run `powershell -ExecutionPolicy Bypass -File .\kit\setup.ps1 -VoicePro`, then link/copy `skills/*` alongside `kit/`.

---

## CPU Render Presets (`--preset`)

All 13 `build.py` skills (`anthropic`, `breakdown`, `dan-koe`, `graph`, `kurzgesagt`, `low-poly`, `map-route`, `minecraft`, `minimalistic-graphics`, `ps2`, `roblox`, `sims`, `vox`) support CPU speed/quality presets:

| Preset | Internal Scale → Output | FPS | x264 Preset | 3D Shaders / Shadows | Best For |
|---|---|---|---|---|---|
| `--preset draft` | 540×960 → 1080×1920 | 15 fps | `ultrafast` | 512px shadows, fast shaders | Instant visual iteration on CPU |
| `--preset balanced` *(default)* | 720×1280 → 1080×1920 (Lanczos) | 30 fps | `veryfast` | 1024px shadows, no software MSAA | Everyday fast 1080p Shorts/Reels on CPU |
| `--preset final` | 1080×1920 native | 30 fps | `fast` | Full shadows, full PCSS/raymarch | Final publish quality (still multi-core + JPEG fast!) |

```bash
# Fast CPU draft preview (540p internal -> 1080p, 15fps):
python3 skills/minecraft/build.py --default --preset draft --out preview.mp4

# Balanced 1080p CPU render (default, auto multi-core workers):
python3 skills/vox/build.py --default --out vox.mp4

# Full-detail final render with explicit worker count:
python3 skills/anthropic/build.py --default --preset final --workers 4 --out final.mp4
```

### `zach-d-films` & `stick-figure` CPU Rendering
```bash
# zach-d-films multi-core parallel CPU render:
QUALITY=balanced WORKERS=4 node render.mjs video silent.mp4 30
# Ultra-fast draft preview:
QUALITY=draft node render.mjs video preview.mp4 15

# stick-figure auto-scales workers to CPU cores + supports Kokoro, Pocket TTS, or Piper:
bash skills/stick-figure/engine/make.sh ./my-reel pocket
```

---

## Skill Catalog (24 Skills)

### Master Orchestrator
| Skill | Description |
|---|---|
| [`video-studio`](skills/video-studio/SKILL.md) | Unified entry point combining all 23 sub-skills (18 visual styles/upgrades + 5 CPU-first open-source audio/voice AI skills). |

### Free Open-Source CPU-First Audio, Voice & Sound Design AI (5 Skills)
| Skill | CPU-Native Engines (License) | Description |
|---|---|---|
| [`voice-studio`](skills/voice-studio/SKILL.md) | **Kokoro-82M ONNX** (Apache-2.0, ~10× RT), **Kyutai Pocket TTS** (MIT, 100M/18M/7M + `--quantize` int8 CPU voice cloning), **Piper ONNX** (MIT, 20–40× RT, 50+ langs) *(+ optional GPU Qwen3-TTS / VoxCPM2)* | Multi-engine narration, CPU voice cloning, voice blending, **SHA-256 per-line disk cache**, multi-threaded word alignment, SRT captions, and `lipsync.json` mouth curves. |
| [`dialogue-studio`](skills/dialogue-studio/SKILL.md) | **Pocket TTS / Kokoro / Piper** CPU Multi-Cast *(+ optional GPU Dia2 / Qwen3)* | Multi-character conversations with stereo panning, overlap, turn timestamps, and per-character `lipsync_<speaker>.json`. |
| [`sfx-foley`](skills/sfx-foley/SKILL.md) | **Built-in Procedural Foley Synth** (MIT, CPU instant) *(+ optional GPU MMAudio / TangoFlux)* | Instant 48 kHz stereo spot SFX cue sheets (`whoosh`, `whip`, `impact`, `spark`, `pop`, `sizzle`, `riser`, etc.) + optional frame-synced video-to-audio foley. |
| [`music-score`](skills/music-score/SKILL.md) | **Vectorized NumPy Underscore Composer** (~0.2s/30s on CPU) + **`acestep.cpp` GGML** (MIT, CPU AI music) *(+ optional ACE-Step 1.5 API)* | Style-matched 48 kHz stereo underscores for all 18 animation styles + automatic `beats.json` beat-grid export. |
| [`audio-master`](skills/audio-master/SKILL.md) | **Multi-threaded FFmpeg EBU R128** + optional DeepFilterNet3 / Demucs | Voice polish/denoising, sidechain auto-ducking, `--fast` single-pass draft or dual-pass `-14 LUFS` broadcast mastering, lip-sync & beat extraction, MP4 muxing, and `audio_qa.json`. |

### Visual Animation & 3D Upgrade Skills (18 Skills)
- **Story & Explainers:** [`cartoon-3d-short`](skills/cartoon-3d-short/SKILL.md), [`zach-d-films`](skills/zach-d-films/SKILL.md), [`zach-3d-films`](skills/zach-3d-films/SKILL.md), [`stick-figure`](skills/stick-figure/SKILL.md), [`vox`](skills/vox/SKILL.md), [`kurzgesagt`](skills/kurzgesagt/SKILL.md), [`anthropic`](skills/anthropic/SKILL.md)
- **Data, Tech & Minimal Motion Graphics:** [`breakdown`](skills/breakdown/SKILL.md), [`map-route`](skills/map-route/SKILL.md), [`graph`](skills/graph/SKILL.md), [`dan-koe`](skills/dan-koe/SKILL.md), [`minimalistic-graphics`](skills/minimalistic-graphics/SKILL.md)
- **Retro & Game-World 3D:** [`minecraft`](skills/minecraft/SKILL.md), [`roblox`](skills/roblox/SKILL.md), [`low-poly`](skills/low-poly/SKILL.md), [`ps2`](skills/ps2/SKILL.md), [`sims`](skills/sims/SKILL.md)
- **Visual Upgrade Pipeline:** [`upgrade`](skills/upgrade/SKILL.md)

---

## CPU-First Audio & Voice Pipeline Example

```bash
# 1. Generate CPU voiceover with int8 Pocket TTS (or Kokoro / Piper) + lip-sync curve (cached per line):
python3 skills/voice-studio/generate.py script.json --engine pocket --cpu-model 18m --quantize --lipsync --out audio/vo.wav

# 2. Generate instant CPU spot SFX stem:
python3 skills/sfx-foley/foley.py spot cues.json --engine synth --out audio/sfx_stem.wav

# 3. Compose instant style-matched 48kHz stereo underscore + beats.json (~0.2s with NumPy):
python3 skills/music-score/compose.py generate --style vox --duration 30 --out audio/music.wav

# 4. Fast CPU mix + auto-ducking + mux onto rendered MP4 (drop --fast for broadcast dual-pass -14 LUFS):
python3 skills/audio-master/master.py mix \
  --vo audio/vo.wav --music audio/music.wav --sfx audio/sfx_stem.wav \
  --video silent.mp4 --fast --out audio/mix.wav --out-video final.mp4
```

---

## Verification

```bash
python3 tests/verify_all.py
```

Validates all **24 skills** end-to-end on CPU: YAML metadata, Python/JS/Bash syntax, live Playwright rendering of all 13 `build.py` skills, full 1080×1920 H.264 MP4 renders (`dan-koe`, `minecraft`), `stick-figure` & `zach-d-films` engines, and live audio synthesis + mastering + MP4 muxing.

---

## License

MIT — see [LICENSE](LICENSE).
