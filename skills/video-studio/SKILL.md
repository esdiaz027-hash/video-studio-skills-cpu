---
name: video-studio
description: All-in-one video creation, animation, open-source audio/voice AI, and 3D visual upgrade studio combining 23 sub-skills (cartoon-3d-short, zach-d-films, zach-3d-films, stick-figure, vox, kurzgesagt, anthropic, breakdown, map-route, graph, dan-koe, minimalistic-graphics, minecraft, roblox, low-poly, ps2, sims, upgrade, voice-studio, dialogue-studio, sfx-foley, music-score, and audio-master). Use when the user runs /video-studio or asks to create, edit, voice, score, combine, or upgrade any animated short, reel, explainer, motion graphic, or 3D video.
---
# Video Studio — Unified Video, Animation & Audio AI Skill

This master skill unifies all 23 animation, open-source audio/voice AI, and 3D upgrade skills into a single workflow.

## How to Use This Skill

1. **Identify the style(s)** from the user's request (or suggest the best fit if they haven't picked one).
2. **Load the exact sub-skill(s)** by calling `lookup_skill` (or `lookup_skills` for audiovisual pipelines and mashups) on the matching skill name(s) below so you get all exact templates, shaders, audio engines, render pipelines, and QA rules.
3. **Execute the pipeline** end-to-end (script → voice/dialogue via `voice-studio`/`dialogue-studio` → 3D/2D scene → SFX & music via `sfx-foley`/`music-score` → broadcast mix & mux via `audio-master` → QA).
4. **Optional Cinematic Upgrade:** If the user asks to "upgrade", "make it cinematic", or adds `+ upgrade`, chain the `upgrade` skill's 10-pass visual pipeline on the resulting 3D scene.

---

## Complete Skill Catalog (23 Sub-Skills)

### 1. Story & Explainer Shorts (Voiceover + Full Scenes)
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `cartoon-3d-short` | `cartoon-3d-short` | 55–70s vertical 2D bean-head characters in a colourful inked 3D world (three.js + Remotion, synthesized SFX + march score, 2K vertical). |
| `zach-d-films` / `zach-3d-films` | `zach-d-films` | 9:16 3D cartoon "what if" / "could X stop Y" explainers with slow-mo impacts, red force ripples, whip cuts, and word-timed captions. |
| `stick-figure` | `stick-figure` | 30–45s bright cartoon stick-figure "what if" explainers with big white heads, thick outlines, whip transitions, and cartoon SFX. |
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

### 4. Visual Post-Processing & Upgrade
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `upgrade` | `upgrade` | 10-pass cinematic visual upgrade for any 3D scene (Noise Displacement, Procedural Modeling, Instanced Foliage, PBR Materials, Shadow Mapping, Water Shader, Volumetric Light, Sky Lighting, Particle Systems, Bloom + Color Grading). |

### 5. Free Open-Source Audio, Voice & Sound Design AI
| Command / Mode | Skill Name | Best For |
|---|---|---|
| `voice-studio` | `voice-studio` | Multi-engine open-source AI narration, voice design & voice cloning (Pocket TTS on CPU, Qwen3-TTS, VoxCPM2 48kHz, Kokoro-82M blending) + word alignment, SRT & lip-sync curves. |
| `dialogue-studio` | `dialogue-studio` | Multi-speaker character conversations & emotional voice acting (Dia2 `[S1]`/`[S2]` with laughs/gasps, or multi-cast Qwen3/Pocket/Kokoro) + stereo pan & per-character lip-sync. |
| `sfx-foley` | `sfx-foley` | AI sound effects & frame-synchronized video-to-audio foley (MMAudio MIT video-to-audio, TangoFlux 44.1kHz stereo text-to-SFX, plus zero-GPU procedural foley synth). |
| `music-score` | `music-score` | AI background music & style-matched underscores (ACE-Step 1.5 MIT + built-in CPU procedural composer) with presets for every animation style + `beats.json` beat grid. |
| `audio-master` | `audio-master` | Broadcast audio mixing, sidechain auto-ducking of music under voice, speech denoising (DeepFilterNet3/FFmpeg), Demucs stems, lip-sync/beat extraction, `-14 LUFS` mastering & MP4 muxing. |

---

## Multi-Style Mashups & Audiovisual Workflows

- **Single style:** `/video-studio <style> <topic>` → load `<style>` and build the video.
- **Full Audiovisual Short:** `/video-studio <style> <topic> + voice-studio + sfx-foley + music-score + audio-master` → generate AI voiceover + lip-sync, render visual shots, add synchronized SFX and style-matched underscore, and master/mux to `-14 LUFS` MP4.
- **Two-Character Skit:** `/video-studio <style> <topic> + dialogue-studio + sfx-foley + audio-master` → Dia2 or multi-cast dialogue with per-character mouth animation curves.
- **Style + Upgrade:** `/video-studio <style> <topic> + upgrade` → build in `<style>`, then apply `upgrade`.
- **Hybrid:** `/video-studio combine <styleA> + <styleB> for <topic>` → call `lookup_skills` on both and blend their visual/narrative elements.
- **Help / List:** `/video-studio list` → display the table of all 23 sub-skills and example prompts.