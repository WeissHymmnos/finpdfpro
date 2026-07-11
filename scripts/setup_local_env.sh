#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "==> uv sync (core + dev + vlm + paddle)"
uv sync --extra dev --extra vlm --extra paddle

echo "==> paddlepaddle CPU (official Paddle index)"
uv pip install "paddlepaddle==3.2.0" -i https://www.paddlepaddle.org.cn/packages/stable/cpu/

echo "==> paddleclas (no-deps; resolver conflicts with opencv pins)"
uv pip install "paddleclas==2.5.2" --no-deps

echo "==> ABI pins (numpy 1.26 / opencv 4.10 / scipy 1.13) + paddleclas runtime deps"
uv pip install "numpy==1.26.4" "scipy>=1.11,<1.14" \
  "opencv-python==4.10.0.84" "opencv-python-headless==4.10.0.84" "opencv-contrib-python==4.10.0.84" \
  easydict prettytable visualdl faiss-cpu scikit-learn matplotlib pandas gast rarfile ujson bce-python-sdk

echo "==> model cache"
mkdir -p "${HOME}/.cache/finreportparser/models"

echo "==> doctor"
uv run finreportparser doctor

echo "==> smoke fast"
uv run finreportparser parse tests/fixtures/broker/broker_01.pdf --mode fast --out /tmp/finreportparser-env-smoke-fast

echo "==> smoke balanced (first run may download OCR models)"
uv run finreportparser parse tests/fixtures/broker/broker_01.pdf --mode balanced --out /tmp/finreportparser-env-smoke-balanced

echo "Done."
