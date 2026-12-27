---
name: upgrade
description: CPU-engineered 10-pass cinematic upgrade pipeline for any 3D animation or scene (Three.js, Blender Python/bpy, React Three Fiber, or procedural WebGL) that delivers film-grade visuals at 4x-8x faster CPU rendering speed (Noise Displacement with baked vertex AO, Merged Procedural Modeling, Budgeted Instanced Foliage, Fast PBR Materials, Static Shadow Baking, Single-Pass Fresnel Water, Additive Volumetric Light, Analytical Sky Lighting, Vertex-Shader Particles, and FFmpeg SIMD Bloom + Color Grading). Use whenever the user says "upgrade", "/upgrade", or asks to upgrade their animation.
---
# 10-Pass CPU-Engineered Cinematic Upgrade (`/upgrade`)

Upgrades any flat/low-poly 3D animation into a rich, film-grade render while keeping **CPU-only rendering 4× to 8× faster** than naive GPU post-processing pipelines.

> **Core CPU Rule:** Never use `Reflector` (doubles scene render cost), never run `EffectComposer` + `UnrealBloomPass` / `BokehPass` on SwiftShader CPU, never use `MeshPhysicalMaterial` clearcoat/transmission, and **always bake static shadows once** (`renderer.shadowMap.autoUpdate = false`) + offload Pass 10 Bloom & Color Grading to **FFmpeg SIMD (`--grade cinematic`)**!

A ready-to-import helper library is bundled in this repo at **`/vendor/cpu_upgrade.js`** (`kit/cpu_upgrade.js`).

---

## Step 0: Inspect & Budget for CPU

1. Locate the active 3D scene (`template.html`, `src/shots.js`, or Blender `bpy` script).
2. Read `window.__CPU_QUALITY` (`'draft' | 'balanced' | 'high'`) and `window.__CPU_SCALE` (`0.5 | 0.667 | 1.0`).
3. Import `/vendor/cpu_upgrade.js` in Three.js templates (served automatically by `kit/render.mjs`) or apply the exact CPU patterns below.

---

## The 10 CPU-Engineered Upgrade Passes

### 01 / 10 — NOISE DISPLACEMENT (*"flat ground"*)
- Replace flat ground with a **48×48 to 64×64** fBM displaced mesh (`createDisplacedTerrain` in `cpu_upgrade.js`)—never `256×256` on CPU.
- **Bake ambient occlusion & height tinting directly into vertex colors** (`vertexColors: true`) so hills, banks, and valleys have grounded depth with **zero runtime SSAO cost**.

### 02 / 10 — PROCEDURAL MODELING (*"built piece by piece"*)
- Build multi-part architectural/hero micro-detail (eaves, ledges, trim, stacked stone, beveled silhouettes).
- **Merge static sub-meshes per material** (`mergeGeometries`) so hero buildings render in **2–6 draw calls** instead of 300+ separate meshes.

### 03 / 10 — INSTANCED FOLIAGE (*"one petal, copied"*)
- Use a single `THREE.InstancedMesh` (`createInstancedFoliage`) per foliage type with varied scale, rotation, and per-instance color tint.
- **CPU budget:** cap foliage instances cleanly (`300–1,200` scaled by `getCpuProfile().foliageScale`) and set **`castShadow = false`** on small leaves/grass/blossoms (only trunks/canopy cores cast shadows).

### 04 / 10 — PBR MATERIALS (*"gold looks like gold"*)
- Use **`MeshStandardMaterial`** (NEVER `MeshPhysicalMaterial` clearcoat/transmission on CPU SwiftShader!).
- Pre-bake **256×256 or 512×512** procedural Canvas2D albedo/bump maps once at startup with `anisotropy = 1` in CPU mode.
- Tune `metalness: 0.85–0.95`, `roughness: 0.2–0.35` on metals; `roughness: 0.8–0.95` on stone/wood/plaster.

### 05 / 10 — SHADOW MAPPING (*"now it has weight"*)
- Use `setupCpuShadows(renderer, sunLight, { staticBake: true })`:
  - `THREE.PCFShadowMap` at **`512×512` (draft) / `1024×1024` (balanced)** — never `3072–4096` on CPU.
  - **Static shadow baking (`renderer.shadowMap.autoUpdate = false; renderer.shadowMap.needsUpdate = true;`)**: if the sun and buildings don't move, render the shadow map **ONCE on frame 0 instead of 2,000 times** (~40% instant render speedup!). If only a hero character moves, update shadows every 2nd/3rd frame or give moving characters a crisp ground contact blob.

### 06 / 10 — WATER SHADER (*"flat blue = real water"*)
- **NEVER use `Reflector` on CPU** (it renders the entire 3D scene twice per frame!).
- Use `createFastWater(w, d, opts)` — a **single-pass Fresnel + sky-gradient reflection + animated ripple + specular sun glint GLSL shader** on a 2-triangle quad (~0.5 ms on CPU, visually rich reflective water!).

### 07 / 10 — VOLUMETRIC LIGHT (*"feel the mist"*)
- Use `createVolumetricBeams(scene, opts)` — `THREE.FogExp2` plus 3–5 soft-feathered additive alpha-gradient sunbeam planes (**zero raymarching**, ~0.2 ms/frame!).

### 08 / 10 — SKY LIGHTING (*"blue turns pink"*)
- Use `createSkyAndEnv(renderer, scene, opts)` — lightweight 24×14 analytical gradient sky dome + a **one-time `PMREMGenerator`** baked from a tiny 16×8 sky sphere at startup (immediately `pmrem.dispose()`).

### 09 / 10 — PARTICLE SYSTEMS (*"hundreds of petals"*)
- Use `createCpuParticles(count, opts)` — a **single `THREE.Points` draw call** (`150–400` particles) animated in the **vertex shader** (zero per-frame JS loops or matrix uploads!).

### 10 / 10 — BLOOM + COLOR GRADING (*"the movie look"*)
- **DO NOT run `EffectComposer` + `UnrealBloomPass` on CPU SwiftShader** (wastes 400–700 ms/frame!).
- Instead, use Three.js's built-in `renderer.toneMapping = THREE.ACESFilmicToneMapping` + render with **`--grade cinematic`** in `build.py` (which runs native **FFmpeg SIMD Gaussian highlight bloom + filmic S-curve contrast + warm vignette + micro-sharpening** in **~4 ms/frame — 100× faster than WebGL post-processing!**).

---

## Fast CPU Render Command for Upgraded Scenes

```bash
# Turbo CPU render (540p @ 15fps -> crisp 1080p @ 30fps smooth interpolate + FFmpeg SIMD bloom/grade):
python3 skills/<skill>/build.py spec.json --preset turbo --grade cinematic --out upgraded_turbo.mp4

# Balanced CPU render (720p @ 15fps -> crisp 1080p @ 30fps + FFmpeg SIMD bloom/grade):
python3 skills/<skill>/build.py spec.json --preset balanced --render-fps 15 --grade cinematic --out upgraded_balanced.mp4

# Full-detail CPU render (native 1080p @ 30fps + FFmpeg SIMD bloom/grade):
python3 skills/<skill>/build.py spec.json --preset final --grade cinematic --out upgraded_final.mp4
```

### Blender (`bpy`) CPU Equivalent
If upgrading a Blender Python scene without a GPU: use **EEVEE Next** (or Cycles CPU with `samples=16–32`, OpenImageDenoise `use_denoising=True`, `max_bounces=4`, `diffuse_bounces=2`), disable volumetrics in world shaders in favor of Mist pass compositing, and keep Compositor Glare (`FOG_GLOW`) + AgX color management.