---
name: video-studio
description: All-in-one CPU-optimized video creation, animation, free open-source audio/voice AI, and 10-pass 3D visual upgrade studio combining 23 sub-skills (cartoon-3d-short, zach-d-films, zach-3d-films, stick-figure, vox, kurzgesagt, anthropic, breakdown, map-route, graph, dan-koe, minimalistic-graphics, minecraft, roblox, low-poly, ps2, sims, upgrade, voice-studio, dialogue-studio, sfx-foley, music-score, and audio-master). Includes turbo 15->30fps SIMD rendering, FFmpeg SIMD cinematic bloom/grade, CPU-engineered /upgrade (kit/cpu_upgrade.js), and zero-GPU voice/audio AI. Use when the user runs /video-studio or asks to create, edit, voice, score, combine, or upgrade any animated short, reel, explainer, motion graphic, or 3D video.
---
# Video Studio — Unified CPU-Optimized Video, Animation & Audio AI Skill

This master skill unifies all 23 animation, CPU-first open-source audio/voice AI, and 10-pass 3D upgrade skills into a single fast, zero-GPU-friendly workflow.

## How to Use This Skill

1. **Identify the style(s)** from the user's request (or suggest the best fit if they haven't picked one).
2. **Load the exact sub-skill(s)** by calling `lookup_skill` (or `lookup_skills` for audiovisual pipelines and mashups) on the matching skill name(s) below so you get all exact templates, shaders, audio engines, render pipelines, and QA rules.
3. **Execute the pipeline** end-to-end (script → CPU voice/dialogue via `voice-studio`/`dialogue-studio` → 3D/2D scene → SFX & music via `sfx-foley`/`music-score` → broadcast mix & mux via `audio-master` → QA).
4. **Optional Cinematic Upgrade (`+ upgrade`):** When the user asks to "upgrade", "make it cinematic", or adds `+ upgrade`, load `upgrade` and **always follow the CPU-Engineered 10-Pass rules** (`kit/cpu_upgrade.js` + `--grade cinematic` in FFmpeg SIMD + `--preset turbo` / `--render-fps 15`) so upgraded 3D scenes render **10×–20× faster on CPU-only machines**.

---

## Complete Skill Catalog (23 Sub-Skills)

### 1. Story & Explainer Shorts (Voiceover + Full Scenes)
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `cartoon-3d-short` | `cartoon-3d-short` | 55–70s vertical 2D bean-head characters in a colourful inked 3D world (three.js + Remotion, synthesized SFX + march score, 2K vertical). |
| `zach-d-films` / `zach-3d-films` | `zach-d-films` | 9:16 3D cartoon "what if" / "could X stop Y" explainers with slow-mo impacts, red force ripples, whip cuts, and word-timed captions. Supports `QUALITY=turbo GRADE=cinematic`. |
| `stick-figure` | `stick-figure` | 30–45s bright cartoon stick-figure "what if" explainers with big white heads, thick outlines, whip transitions, and cartoon SFX. Supports `kokoro`, `pocket`, and `piper` CPU voices. |
| `vox` | `vox` | Paper-collage stop-motion explainers: folded desk map, halftone cut-outs, yellow highlights, red yarn routes, and serif headlines. |
| `kurzgesagt` | `kurzgesagt` | Flat-vector space & science explainers: deep navy-purple space, twinkling stars, crescent-lit planets, bright rounded labels. |
| `anthropic` | `anthropic` | Quiet, film-like "locked horizon" launch films: procedural photographic worlds hard-cutting around one curved horizon with a walking traveller. |

### 2. Data, Tech & Minimal Motion Graphics
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `breakdown` | `breakdown` | 3D exploded-view device teardowns on a dark studio backdrop with thin leader lines and labels. |
| `map-route` | `map-route` | Clean white 3D city map with parks/river, animated route line, bouncing red pin, ETA countdown, and destination card. |
| `graph` | `graph` | Minimal self-drawing line graph with a big animated counter landing on a final stat (e.g., 0 to 100K). |
| `dan-koe` | `dan-koe` | Minimal black-and-white branching hairline tree from a single white dot, lit tips, pulse ring, sparks, and quiet lowercase text. |
| `minimalistic-graphics` | `minimalistic-graphics` | Minimal black-and-white rising steps with a hopping white dot, top orbit, and calm lowercase text. |

### 3. Retro & Game-World 3D Shorts
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `minecraft` | `minecraft` | Voxel blocky 3D animations (procedural 16x16 pixel textures, block-by-block builds, dust puffs, pixel-font title). |
| `roblox` | `roblox` | Blocky rounded-plastic game characters with drawn faces, bright rooms, and one-word white captions. |
| `low-poly` | `low-poly` | PS1/N64-era chunky low-res 3D with wobbly vertices, dithering, warm flat lighting, and yellow outlined captions. |
| `ps2` | `ps2` | Early-2000s PS2 open-world night scenes: wet neon streets, fog, interlace lines, radar/wanted stars HUD, and gold MISSION PASSED title. |
| `sims` | `sims` | 2004 life-sim cutaway house from above, striped wallpaper, floating crystal, glossy blue need bars, and pop-up game messages. |

### 4. Visual Post-Processing & CPU-Engineered Upgrade
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `upgrade` | `upgrade` | CPU-engineered 10-pass cinematic upgrade (`kit/cpu_upgrade.js` + FFmpeg SIMD `--grade cinematic`): baked vertex-AO terrain, merged procedural meshes, budgeted `InstancedMesh` foliage, fast PBR, **static shadow baking** (`shadowMap.autoUpdate = false`), **single-pass Fresnel water** (no `Reflector`), additive god rays, analytical sky dome + one-time PMREM, vertex-shader particles, and FFmpeg C/SIMD bloom + filmic color grading (~10×–20× faster on CPU). |

### 5. Free Open-Source CPU-First Audio, Voice & Sound Design AI
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `voice-studio` | `voice-studio` | CPU-first open-source narration & cloning (**Kokoro-82M ONNX** ~10× RT, **Kyutai Pocket TTS** 100M/18M/7M + `--quantize` int8 CPU voice cloning, **Piper ONNX** 20–40× RT, + optional GPU Qwen3-TTS/VoxCPM2), SHA-256 per-line disk cache, multi-threaded Parakeet word alignment, SRT & `lipsync.json`. |
| `dialogue-studio` | `dialogue-studio` | Multi-speaker character conversations & voice acting (CPU-first **Pocket / Kokoro / Piper** multi-cast, or GPU **Dia2** `[S1]`/`[S2]` with laughs/gasps) + stereo pan, overlap & per-character `lipsync_<speaker>.json`. |
| `sfx-foley` | `sfx-foley` | Instant CPU procedural spot SFX (`whoosh`, `whip`, `impact`, `spark`, `pop`, `sizzle`, `riser`, etc.) + optional GPU **MMAudio** (MIT video-to-audio) & **TangoFlux** (44.1kHz stereo text-to-SFX). |
| `music-score` | `music-score` | Vectorized NumPy CPU style-matched underscores (~0.2s per 30s stereo track) + **`acestep.cpp`** (MIT GGML CPU AI music) / **ACE-Step 1.5** + `beats.json` beat-grid export for all 18 animation styles. |
| `audio-master` | `audio-master` | Multi-threaded FFmpeg broadcast mixing, sidechain auto-ducking, speech denoising (DeepFilterNet3/FFmpeg), `--fast` single-pass draft or dual-pass `-14 LUFS` mastering, lip-sync/beat extraction & MP4 muxing. |

---

## CPU-Only Fast Rendering & `/upgrade` Rules (Always Apply Without GPU)

When running on a CPU-only machine (no NVIDIA/Apple GPU), **always** follow these rules for single styles, combined mashups, and `+ upgrade` scenes:

1. **Use CPU Render Presets (`kit/anim.py` + `kit/render.mjs`):**
   - **Fastest 30 fps 1080p production (especially for `/upgrade` or 1,000–2,000+ frames):**
     `python3 skills/<style>/build.py spec.json --preset turbo --grade cinematic --out output.mp4`
     *(Captures 540×960 @ 15 fps → Lanczos 1080×1920 + smooth SIMD 30 fps blend + native FFmpeg SIMD bloom/grade; ~6–9 min for 2,000 frames on 4 CPU cores vs 1–3.3 hrs naive.)*
   - **Higher-res balanced 30 fps:** `--preset balanced --render-fps 15 --grade cinematic` (720×1280 → 1080×1920 Lanczos + smooth 30 fps).
   - **Draft check:** `--preset draft` (540×960 @ 15 fps, `ultrafast`).
   - **Full native 1080p:** `--preset final` (still multi-core + fast CDP JPEG capture).
2. **Engine-Aware Workers:** `kit/render.mjs` automatically uses all CPU cores for 2D/GSAP/SVG and `floor(cores/2)` (capped at 4) for 3D SwiftShader WebGL to prevent SwiftShader thread thrashing.
3. **Never Run Heavy GPU Post-Processing on SwiftShader:**
   - Import `/vendor/cpu_upgrade.js` (`kit/cpu_upgrade.js`) for `/upgrade` scenes.
   - Bake static shadows once (`setupCpuShadows(..., { staticBake: true })`), use `createFastWater` (never `Reflector`), disable software MSAA, and use **`--grade cinematic`** (FFmpeg C/SIMD bloom + contrast + vignette at ~4 ms/frame) instead of Three.js `EffectComposer` + `UnrealBloomPass` (~500 ms/frame).
   - Define `window.getFrameKey(t, f)` on scenes with static holds so identical frames skip WebGL completely (`0 ms`).
4. **CPU-First Audio AI:**
   - Voice: `voice-studio` with `--engine kokoro` or `--engine pocket --cpu-model 18m --quantize` (cached per line in `.tts_cache/`).
   - Music + SFX: `music-score` (`--engine synth` NumPy or `acestep-cpp`) + `sfx-foley` (`--engine synth`).
   - Mix & Mux: `audio-master` with `--fast` for drafts or default dual-pass `-14 LUFS` for finals.

---

## Multi-Style Mashups & Audiovisual Workflows

- **Single style:** `/video-studio <style> <topic>` → load `<style>` and render with `--preset balanced` (or `--preset turbo` for fast 3D on CPU).
- **Style + CPU Upgrade:** `/video-studio <style> <topic> + upgrade` → load `<style>` + `upgrade`, build with `/vendor/cpu_upgrade.js`, and render with `--preset turbo --grade cinematic` (or `QUALITY=turbo GRADE=cinematic` for `zach-d-films`).
- **Full Audiovisual Short (Zero GPU):** `/video-studio <style> <topic> + voice-studio + sfx-foley + music-score + audio-master` → CPU TTS + lip-sync → parallel CPU visual render → instant SFX & style-matched underscore → broadcast `-14 LUFS` mix & mux.
- **Two-Character Skit:** `/video-studio <style> <topic> + dialogue-studio + sfx-foley + audio-master` → CPU multi-cast (or GPU Dia2) dialogue with per-character `lipsync_<speaker>.json`.
- **Hybrid Mashup:** `/video-studio combine <styleA> + <styleB> for <topic>` → call `lookup_skills` on both, blend their visual/narrative elements, and render using the CPU presets & `--grade cinematic` pipeline above.
- **Help / List:** `/video-studio list` → display the table of all 23 sub-skills and example prompts.