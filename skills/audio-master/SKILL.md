---
name: audio-master
description: Free, open-source broadcast audio mixing, intelligent sidechain auto-ducking, voice denoising (DeepFilterNet3 / FFmpeg), dual-pass EBU R128 loudness mastering (-14 LUFS), stem separation (Demucs), frame-accurate lip-sync curve extraction, beat detection, and MP4 video muxing with automated audio QA. Works out of the box on CPU with FFmpeg and Python. Use when the user runs /audio-master or asks to mix voiceover + music + SFX, duck music under voice, denoise vocals, master audio for YouTube/Reels/Shorts, extract lip-sync or beats, or mux audio onto an animation.
---
# /audio-master — Broadcast Mixing, Auto-Ducking, Denoising & Video Muxing

Turns separate voiceover (`vo.wav`), background music (`music.wav`), and sound effects (`sfx_stem.wav`) stems into a polished, broadcast-ready **-14 LUFS / -1.5 dBTP** soundtrack—and optionally muxes it directly onto any rendered animation `.mp4` with automated loudness & clipping QA.

Works **100% locally on CPU** with zero extra downloads (uses `ffmpeg` + Python stdlib), with optional open-source AI upgrades for neural speech denoising (**DeepFilterNet3**, MIT/Apache-2.0) and music stem separation (**Demucs**, MIT).

---

## Capabilities

| Subcommand | What It Does | Dependencies |
|---|---|---|
| **`mix`** | Voice polish (80 Hz HPF + presence EQ + compression + optional denoise) → sidechain auto-ducking of music under voice → SFX blend → dual-pass EBU R128 `-14 LUFS` mastering → optional H.264+AAC MP4 mux + `audio_qa.json` | `ffmpeg` + Python |
| **`lipsync`** | Extracts a smooth frame-accurate mouth-open envelope (`0.0..1.0` per frame) from any voiceover WAV into `lipsync.json` for character animation | Python stdlib only |
| **`beats`** | Detects musical energy onsets and estimates BPM from any WAV track into `beats.json` for beat-synced video cuts | Python stdlib only |
| **`separate`** | Splits any song/audio clip into `vocals`, `drums`, `bass`, `other` stems via **Demucs** (`htdemucs`, MIT) | Optional: `pip install demucs` |
| **`qa`** | Runs FFmpeg EBU R128 integrated loudness, loudness range (LRA), true peak (dBTP), and stream metadata checks | `ffmpeg` + `ffprobe` |

---

## CLI Usage

```bash
# 1. Mix voiceover + auto-ducked music + SFX into a -14 LUFS master AND mux onto silent.mp4
python3 skills/audio-master/master.py mix \
  --vo audio/vo.wav \
  --music audio/music.wav \
  --sfx audio/sfx_stem.wav \
  --video silent.mp4 \
  --lufs -14 \
  --music-db -11 \
  --sfx-db -6 \
  --out audio/mix.wav \
  --out-video final.mp4

# 2. Mix with AI voice denoising (uses DeepFilterNet3 if installed, else FFmpeg afftdn)
python3 skills/audio-master/master.py mix \
  --vo raw_recording.wav --music audio/music.wav \
  --denoise auto --out audio/mix.wav

# 3. Extract 30 fps mouth-open curve for animated characters (zach-d-films / stick-figure / cartoon-3d-short)
python3 skills/audio-master/master.py lipsync audio/vo.wav --fps 30 --out audio/lipsync.json

# 4. Detect beats & onsets from any AI or human music track
python3 skills/audio-master/master.py beats audio/music.wav --out audio/beats.json

# 5. Run broadcast audio QA on any finished WAV or MP4
python3 skills/audio-master/master.py qa final.mp4

# 6. Optional: Separate stems with Demucs (MIT)
# pip install demucs
python3 skills/audio-master/master.py separate song.wav --out audio/stems
```

---

## Broadcast Targets Used by Default

| Platform | Integrated Loudness | True Peak Ceiling | Sample Rate / Codec |
|---|---|---|---|
| YouTube Shorts / Reels / TikTok (default) | **-14.0 LUFS** | **-1.5 dBTP** | 48 kHz stereo / AAC 192 kbps |
| Podcasts / Long-form Spoken Word | **-16.0 LUFS** | **-1.5 dBTP** | 48 kHz mono/stereo |

---

## Optional AI Audio Add-Ons (All MIT / Apache-2.0)

```bash
# DeepFilterNet3 — real-time neural speech denoiser (removes room hiss/fan noise before cloning or mixing)
pip install deepfilternet

# Demucs — SOTA open-source 4-stem music & vocal separator
pip install demucs
```
