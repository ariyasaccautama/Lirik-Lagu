#!/usr/bin/env bash
set -euo pipefail

echo "Installing ffmpeg + JetBrains Mono + Inter fonts..."
sudo apt-get update -qq
sudo apt-get install -y -qq ffmpeg fonts-jetbrains-mono fonts-inter

if ! python3 -c "import playwright" 2>/dev/null; then
  pip install -q playwright
  python3 -m playwright install chromium
fi

echo "Setup complete! Ready to render with: python3 engine/render_all.py songs/<song>.json"
