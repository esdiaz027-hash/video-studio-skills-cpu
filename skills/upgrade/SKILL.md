---
name: upgrade
description: Upgrades any 3D animation or scene (Three.js, Blender Python/bpy, React Three Fiber, or procedural WebGL) from a flat/low-poly look to a cinematic, film-grade render by applying a 10-pass visual upgrade pipeline (Noise Displacement, Procedural Modeling, Instanced Foliage, PBR Materials, Shadow Mapping, Water Shader, Volumetric Light, Sky Lighting, Particle Systems, and Bloom + Color Grading). Use whenever the user says "upgrade", "/upgrade", or asks to upgrade their animation.
---
# 10-Pass Cinematic Animation Upgrade (`/upgrade`)

When the user says **upgrade** (or `/upgrade`) on an existing 3D animation, scene, or script, inspect their current animation/codebase and apply all 10 visual upgrade passes below in order. Preserve the user's core subject, composition, camera motion, and timing while elevating every visual layer from flat/low-poly to a rich, filmic render.

## Step 0: Inspect the Current Animation

1. Locate the active animation file(s) in the workspace or recent conversation (e.g., Three.js HTML/JS/TS, React Three Fiber, Blender `bpy` Python script, or shader code).
2. Identify the engine/renderer (Three.js, Blender Cycles/EEVEE, etc.) and map the scene's existing elements:
   - Ground / terrain / base
   - Hero subject(s) / architecture / structures
   - Foliage / background props / secondary elements
   - Water / reflective surfaces (if any, or foreground ground/pool)
   - Lighting, sky/environment, and post-processing pipeline
3. Keep the original animation's motion, camera path, and story intact unless a pass specifically enhances them.

---

## The 10 Upgrade Passes

Apply every pass below, adapting each technique to the user's scene and 3D engine:

### 01 / 10 — NOISE DISPLACEMENT (*"flat ground"*)
- Replace flat planes and uniform low-poly ground with subdivided, noise-displaced terrain (layered fBM / Perlin / Simplex noise for hills, gentle slopes, and organic surface undulation).
- Add structural grounding where terrain meets architecture or water (e.g., weathered retaining walls, beveled stone ledges, or sculpted banks).
- Ensure vertices/normals are recomputed (`computeVertexNormals()` in Three.js, smooth shading + displacement modifier in Blender) so light catches the terrain naturally.

### 02 / 10 — PROCEDURAL MODELING (*"built piece by piece"*)
- Replace blocky, primitive-only hero meshes with multi-part procedural geometry built piece by piece.
- Add architectural and structural micro-detail: layered tiers, overhangs/eaves, trim, ridgelines, recessed windows/slats, bevels, and stacked stone or panel foundations.
- Break up flat silhouettes so every major object reads with crisp detail at both wide and close-up angles.

### 03 / 10 — INSTANCED FOLIAGE (*"one petal, copied"*)
- Replace faceted/cone/icosahedron trees or sparse props with organically branching structures and dense instanced foliage (`THREE.InstancedMesh` in Three.js; Geometry Nodes / particle instancing in Blender).
- Vary instance scale, rotation, and subtle color tint (e.g., blossoms, leaves, grass tufts, ground flowers) so repeated geometry looks lush and organic.
- If the scene is indoor/urban/sci-fi without trees, apply the same instancing pass to secondary environmental detail (e.g., potted plants, grass/moss crevices, debris, or small repeated architectural/prop details).

### 04 / 10 — PBR MATERIALS (*"gold looks like gold"*)
- Upgrade flat/basic/Lambert materials to Physically Based Rendering (`MeshStandardMaterial` / `MeshPhysicalMaterial` in Three.js; Principled BSDF in Blender).
- Tune `metalness`, `roughness`, `clearcoat`, and procedural/canvas-generated normal, roughness, and albedo maps:
  - Metals/trim: high metalness (`0.85–1.0`), low-to-mid roughness (`0.15–0.35`) so gold/brass/steel actually gleams.
  - Stone/plaster/wood: high roughness (`0.75–0.95`) with subtle bump/normal grain and color variation per block or plank.
  - Roof tiles/glazed surfaces: subtle sheen and micro-variation.

### 05 / 10 — SHADOW MAPPING (*"now it has weight"*)
- Enable high-resolution directional shadow mapping (`PCFSoftShadowMap` in Three.js with tuned shadow camera frustum, `2048x2048`+ map size, and `bias`/`normalBias` to prevent acne; soft sun shadows in Blender).
- Ensure hero geometry, overhangs, foliage, and retaining walls both `castShadow` and `receiveShadow`.
- Add subtle ambient occlusion (hemisphere/fill light contrast, SSAO/GTAO, or baked/vertex AO) so objects feel grounded with real weight.

### 06 / 10 — WATER SHADER (*"flat blue = real water"*)
- Replace any flat blue water plane with an animated, reflective water shader:
  - Animated multi-octave normal/ripple distortion
  - Fresnel reflectivity (glancing angles reflect sky and environment; steep angles show depth/tint)
  - Specular sun glints and subtle shoreline foam or depth darkening
  - Real planar reflection (`Reflector` / reflection render target) or environment-map reflection of the scene above it.
- If the scene has no water, upgrade any reflective/wet surface (puddles, glass, polished floor) with Fresnel reflections and subtle surface ripples/micro-roughness.

### 07 / 10 — VOLUMETRIC LIGHT (*"feel the mist"*)
- Add atmospheric depth with exponential/height fog (`FogExp2` or custom height-mist shader in Three.js; Volume Scatter in Blender).
- Add soft diagonal sunbeams / god rays streaming from the key light direction across the upper scene (additive soft-feathered volumetric light cones/planes with noise fade in Three.js, or volumetric spotlight/world scatter in Blender).

### 08 / 10 — SKY LIGHTING (*"blue turns pink"*)
- Replace flat solid-color backgrounds with a rich procedural gradient sky dome / atmospheric sky shader (warm pastel golden-hour / pink-peach horizon blending into soft dusk/sky tones).
- Match the scene's environment map (`PMREMGenerator` / HDRI), hemisphere light, and directional key light color to the sky so walls, foliage, and water reflections are bathed in cohesive warm light.

### 09 / 10 — PARTICLE SYSTEMS (*"hundreds of petals"*)
- Add a GPU-friendly animated particle system (`THREE.Points` or `InstancedMesh` with gentle sinusoidal drift, tumble, and wind wrap-around in Three.js; particle/Geometry Nodes system in Blender).
- Match particles to the scene's mood (e.g., hundreds of drifting blossom petals, floating dust motes, embers, or snow) drifting naturally across the foreground, hero subject, and background.

### 10 / 10 — BLOOM + COLOR GRADING (*"the movie look"*)
- Add a post-processing pipeline (`EffectComposer` in Three.js with `UnrealBloomPass` + ACES Filmic tone mapping + subtle vignette/color-grading shader; Blender Compositor with Glare/Fog Glow + AgX/Filmic + Color Balance).
- Keep bloom tasteful (high threshold so only sunlit highlights, metallic glints, and warm emissive accents softly glow).
- Apply final cinematic color grading: rich shadow contrast, warm highlights, and balanced saturation for a cohesive movie look.

---

## Execution & Verification

1. Apply all 10 passes cleanly to the user's animation code.
2. If the user asks for a **step-by-step / breakdown mode**, optionally wire a toggle or timeline that steps through `(01 / 10)` to `(10 / 10)` with on-screen labels; otherwise, apply the full upgraded look directly.
3. Verify the upgraded animation builds/runs without errors (and preview or render a check if applicable).
4. Summarize the specific upgrades made across the 10 passes concisely for the user.