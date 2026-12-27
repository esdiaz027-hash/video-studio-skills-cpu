param(
  [switch]$Voice,
  [switch]$VoicePro,
  [switch]$AudioGpu
)

if ($AudioGpu) { $VoicePro = $true }
if ($VoicePro) { $Voice = $true }

$ErrorActionPreference = "Stop"
$KIT = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "==> Installing Node dependencies in $KIT"
Push-Location $KIT
try {
  npm install --no-audit --no-fund
} finally {
  Pop-Location
}

New-Item -ItemType Directory -Force -Path (Join-Path $KIT "vendor") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $KIT "fonts") | Out-Null
Copy-Item -Force (Join-Path $KIT "node_modules\gsap\dist\gsap.min.js") (Join-Path $KIT "vendor\gsap.min.js")

$fontMap = @{
  "archivo-black\files\archivo-black-latin-400-normal.woff2"     = "archivo-black-400-normal.woff2"
  "inter\files\inter-latin-500-normal.woff2"                     = "inter-500-normal.woff2"
  "inter\files\inter-latin-600-normal.woff2"                     = "inter-600-normal.woff2"
  "inter\files\inter-latin-700-normal.woff2"                     = "inter-700-normal.woff2"
  "inter-tight\files\inter-tight-latin-700-normal.woff2"         = "inter-tight-latin-700-normal.woff2"
  "jetbrains-mono\files\jetbrains-mono-latin-500-normal.woff2"   = "jetbrains-mono-latin-500-normal.woff2"
  "montserrat\files\montserrat-latin-700-normal.woff2"           = "montserrat-latin-700-normal.woff2"
  "montserrat\files\montserrat-latin-800-normal.woff2"           = "montserrat-latin-800-normal.woff2"
  "newsreader\files\newsreader-latin-500-normal.woff2"           = "Newsreader-500-normal.woff2"
  "pixelify-sans\files\pixelify-sans-latin-700-normal.woff2"     = "PixelifySans-700-normal.woff2"
  "poppins\files\poppins-latin-400-normal.woff2"                 = "poppins-latin-400-normal.woff2"
  "poppins\files\poppins-latin-500-normal.woff2"                 = "poppins-latin-500-normal.woff2"
  "poppins\files\poppins-latin-600-normal.woff2"                 = "poppins-latin-600-normal.woff2"
}

foreach ($entry in $fontMap.GetEnumerator()) {
  $src = Join-Path $KIT (Join-Path "node_modules\@fontsource" $entry.Key)
  $dst = Join-Path $KIT (Join-Path "fonts" $entry.Value)
  if (Test-Path $src) {
    Copy-Item -Force $src $dst
  }
}

Push-Location $KIT
try {
  npx playwright install chromium
} finally {
  Pop-Location
}

if ($Voice) {
  Write-Host "==> Setting up Python voice environment in $KIT\.venv"
  $venv = Join-Path $KIT ".venv"
  if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) {
    python -m venv $venv
  }
  & (Join-Path $venv "Scripts\pip.exe") install --upgrade pip
  & (Join-Path $venv "Scripts\pip.exe") install numpy soundfile kokoro-onnx espeakng-loader sherpa-onnx

  $models = Join-Path $KIT "models"
  New-Item -ItemType Directory -Force -Path $models | Out-Null
  $kokoro = Join-Path $models "kokoro-v1.0.onnx"
  $voices = Join-Path $models "voices-v1.0.bin"
  if (-not (Test-Path $kokoro)) {
    Invoke-WebRequest -Uri "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx" -OutFile $kokoro
  }
  if (-not (Test-Path $voices)) {
    Invoke-WebRequest -Uri "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin" -OutFile $voices
  }
  if (-not (Get-ChildItem -Path $models -Directory -Filter "sherpa-onnx-nemo-parakeet*" -ErrorAction SilentlyContinue)) {
    $tarPath = Join-Path $models "parakeet.tar.bz2"
    Invoke-WebRequest -Uri "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2" -OutFile $tarPath
    tar -xjf $tarPath -C $models
    Remove-Item -Force $tarPath
  }

  if ($VoicePro) {
    Write-Host "==> Installing CPU-only PyTorch + Kyutai Pocket TTS (MIT, CPU voice cloning) & Piper ONNX..."
    & (Join-Path $venv "Scripts\pip.exe") install torch --index-url https://download.pytorch.org/whl/cpu
    & (Join-Path $venv "Scripts\pip.exe") install pocket-tts scipy piper-tts
  }
  if ($AudioGpu) {
    Write-Host "==> Installing GPU open-source audio AI stack (Qwen3-TTS, VoxCPM2, DeepFilterNet3)..."
    & (Join-Path $venv "Scripts\pip.exe") install -U qwen-tts voxcpm deepfilternet
  }
}

Write-Host "==> kit setup complete."
