#!/usr/bin/env bash
# Shared setup for video-studio-skills:
#   bash kit/setup.sh              # JS/WebGL/font dependencies + Playwright Chromium
#   bash kit/setup.sh --voice      # Also installs Python voice venv + Kokoro & Parakeet models (~1 GB)
#   bash kit/setup.sh --voice-pro  # Includes --voice + Kyutai Pocket TTS (CPU voice cloning, MIT)
#   bash kit/setup.sh --audio-gpu  # Includes --voice-pro + Qwen3-TTS, VoxCPM2 & DeepFilterNet3 (GPU)
set -euo pipefail

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VOICE=0
VOICE_PRO=0
AUDIO_GPU=0
for arg in "$@"; do
  case "$arg" in
    --voice)     VOICE=1 ;;
    --voice-pro) VOICE=1; VOICE_PRO=1 ;;
    --audio-gpu) VOICE=1; VOICE_PRO=1; AUDIO_GPU=1 ;;
    -h|--help)
      echo "Usage: bash kit/setup.sh [--voice | --voice-pro | --audio-gpu]"
      echo "  (default)    Install Three.js, GSAP, Playwright, fonts, and Chromium"
      echo "  --voice      Also create kit/.venv and download Kokoro TTS + Parakeet ASR models (~1 GB)"
      echo "  --voice-pro  Also install Kyutai Pocket TTS for fast CPU voice cloning (MIT)"
      echo "  --audio-gpu  Also install Qwen3-TTS, VoxCPM2 (Apache-2.0) and DeepFilterNet3 for GPU audio AI"
      exit 0
      ;;
  esac
done

echo "==> Installing Node dependencies in $KIT"
(cd "$KIT" && npm install --no-audit --no-fund)

echo "==> Staging vendor/gsap.min.js"
mkdir -p "$KIT/vendor" "$KIT/fonts"
cp -f "$KIT/node_modules/gsap/dist/gsap.min.js" "$KIT/vendor/gsap.min.js"

echo "==> Staging web fonts into $KIT/fonts"
copy_font() {
  local src="$KIT/node_modules/@fontsource/$1"
  local dst="$KIT/fonts/$2"
  if [ -f "$src" ]; then
    cp -f "$src" "$dst"
  else
    echo "WARNING: missing font source $src" >&2
  fi
}

copy_font "archivo-black/files/archivo-black-latin-400-normal.woff2"     "archivo-black-400-normal.woff2"
copy_font "inter/files/inter-latin-500-normal.woff2"                     "inter-500-normal.woff2"
copy_font "inter/files/inter-latin-600-normal.woff2"                     "inter-600-normal.woff2"
copy_font "inter/files/inter-latin-700-normal.woff2"                     "inter-700-normal.woff2"
copy_font "inter-tight/files/inter-tight-latin-700-normal.woff2"         "inter-tight-latin-700-normal.woff2"
copy_font "jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff2"   "jetbrains-mono-latin-500-normal.woff2"
copy_font "montserrat/files/montserrat-latin-700-normal.woff2"           "montserrat-latin-700-normal.woff2"
copy_font "montserrat/files/montserrat-latin-800-normal.woff2"           "montserrat-latin-800-normal.woff2"
copy_font "newsreader/files/newsreader-latin-500-normal.woff2"           "Newsreader-500-normal.woff2"
copy_font "pixelify-sans/files/pixelify-sans-latin-700-normal.woff2"     "PixelifySans-700-normal.woff2"
copy_font "poppins/files/poppins-latin-400-normal.woff2"                 "poppins-latin-400-normal.woff2"
copy_font "poppins/files/poppins-latin-500-normal.woff2"                 "poppins-latin-500-normal.woff2"
copy_font "poppins/files/poppins-latin-600-normal.woff2"                 "poppins-latin-600-normal.woff2"

echo "==> Checking Playwright Chromium"
if ! (cd "$KIT" && node -e "import('playwright').then(async ({chromium}) => { const fs = await import('node:fs'); process.exit(fs.existsSync(chromium.executablePath()) ? 0 : 1); }).catch(() => process.exit(1))"); then
  echo "    Installing Playwright Chromium browser..."
  (cd "$KIT" && npx playwright install chromium)
else
  echo "    Playwright Chromium already available."
fi

if [ "$VOICE" -eq 1 ]; then
  echo "==> Setting up Python voice environment in $KIT/.venv"
  if [ ! -x "$KIT/.venv/bin/python" ]; then
    python3 -m venv "$KIT/.venv"
  fi
  "$KIT/.venv/bin/pip" install --upgrade pip
  "$KIT/.venv/bin/pip" install numpy soundfile kokoro-onnx espeakng-loader sherpa-onnx

  mkdir -p "$KIT/models"
  if [ ! -f "$KIT/models/kokoro-v1.0.onnx" ]; then
    echo "==> Downloading Kokoro v1.0 TTS model..."
    curl -fL "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx" \
      -o "$KIT/models/kokoro-v1.0.onnx"
  fi
  if [ ! -f "$KIT/models/voices-v1.0.bin" ]; then
    echo "==> Downloading Kokoro v1.0 voices..."
    curl -fL "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin" \
      -o "$KIT/models/voices-v1.0.bin"
  fi
  if ! ls -d "$KIT/models"/sherpa-onnx-nemo-parakeet* >/dev/null 2>&1; then
    echo "==> Downloading Sherpa-ONNX Parakeet word-alignment model..."
    curl -fL "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2" \
      | tar -xjf - -C "$KIT/models"
  fi

  if [ "$VOICE_PRO" -eq 1 ]; then
    echo "==> Installing CPU-only PyTorch + Kyutai Pocket TTS (MIT, CPU voice cloning) & Piper ONNX..."
    "$KIT/.venv/bin/pip" install torch --index-url https://download.pytorch.org/whl/cpu
    "$KIT/.venv/bin/pip" install pocket-tts scipy piper-tts
  fi

  if [ "$AUDIO_GPU" -eq 1 ]; then
    echo "==> Installing optional GPU audio AI stack (Qwen3-TTS, VoxCPM2, DeepFilterNet3)..."
    "$KIT/.venv/bin/pip" install -U qwen-tts voxcpm deepfilternet
    echo "    Optional repos (install in isolated venvs if needed):"
    echo "      - acestep.cpp (CPU GGML music):  https://github.com/ServeurpersoCom/acestep.cpp"
    echo "      - Dia2 (2-speaker dialogue):     git clone https://github.com/nari-labs/dia2.git && cd dia2 && uv sync"
    echo "      - MMAudio (video-to-audio SFX):  git clone https://github.com/hkchengrex/MMAudio.git && cd MMAudio && pip install -e ."
    echo "      - TangoFlux (text-to-SFX):       pip install git+https://github.com/declare-lab/TangoFlux"
  fi
fi

echo "==> kit setup complete."
