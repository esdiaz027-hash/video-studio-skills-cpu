#!/usr/bin/env bash
# Install all 24 video-studio-skills into an agent skills directory and set up the shared kit.
#
# Usage:
#   bash install.sh                              # Symlink into ~/.gemini/skills and run kit/setup.sh
#   bash install.sh --target ~/.claude/skills    # Symlink into Claude Code skills folder
#   bash install.sh --copy                       # Copy files (including sibling kit/) instead of symlinking
#   bash install.sh --voice                      # Also install Kokoro TTS + Parakeet ASR models (~1 GB)
#   bash install.sh --voice-pro                  # Also install Kyutai Pocket TTS (CPU voice cloning, MIT)
#   bash install.sh --audio-gpu                  # Also install Qwen3-TTS, VoxCPM2 & DeepFilterNet3 (GPU)
#   bash install.sh --skip-setup                 # Link/copy skills only without running kit/setup.sh
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${HOME}/.gemini/skills"
MODE="symlink"
VOICE_FLAG=""
SKIP_SETUP=0

while [ $# -gt 0 ]; do
  case "$1" in
    --target)     TARGET="${2:?--target requires a path}"; shift 2 ;;
    --copy)       MODE="copy"; shift ;;
    --symlink)    MODE="symlink"; shift ;;
    --voice)      VOICE_FLAG="--voice"; shift ;;
    --voice-pro)  VOICE_FLAG="--voice-pro"; shift ;;
    --audio-gpu)  VOICE_FLAG="--audio-gpu"; shift ;;
    --skip-setup) SKIP_SETUP=1; shift ;;
    -h|--help)
      sed -n '2,11p' "$0"
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

mkdir -p "$TARGET"
PARENT_DIR="$(cd "$TARGET/.." && pwd)"

echo "==> Installing 24 animation & audio AI skills into $TARGET (mode: $MODE)"
for skill_dir in "$REPO"/skills/*/; do
  name="$(basename "$skill_dir")"
  dest="$TARGET/$name"
  rm -rf "$dest"
  if [ "$MODE" = "symlink" ]; then
    ln -s "${skill_dir%/}" "$dest"
  else
    cp -R "${skill_dir%/}" "$dest"
  fi
  echo "  + $name"
done

if [ "$MODE" = "copy" ]; then
  echo "==> Copying shared kit/ into $PARENT_DIR/kit"
  mkdir -p "$PARENT_DIR/kit"
  for f in package.json setup.sh setup.ps1 anim.py render.mjs words.py cpu_upgrade.js; do
    cp -f "$REPO/kit/$f" "$PARENT_DIR/kit/$f"
  done
  KIT_DIR="$PARENT_DIR/kit"
else
  KIT_DIR="$REPO/kit"
fi

if [ "$SKIP_SETUP" -eq 0 ]; then
  if [ -n "$VOICE_FLAG" ]; then
    bash "$KIT_DIR/setup.sh" "$VOICE_FLAG"
  else
    bash "$KIT_DIR/setup.sh"
  fi
fi

echo "==> Done! All 24 skills are installed in $TARGET"
