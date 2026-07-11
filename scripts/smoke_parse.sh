#!/usr/bin/env bash
set -euo pipefail

# FINREPORTPARSER_SAMPLE_DIR can be set to a directory containing real PDF samples
# for more extensive testing, e.g., export FINREPORTPARSER_SAMPLE_DIR="/path/to/samples"

OUT_DIR="/tmp/frp-smoke"
rm -rf "$OUT_DIR"

echo "Running smoke parse on sample_digital.pdf..."
uv run finreportparser parse tests/fixtures/sample_digital.pdf --mode fast --out "$OUT_DIR"

echo "Verifying sample_digital output files..."
if [ ! -s "$OUT_DIR/sample_digital/sample_digital.md" ]; then
    echo "Error: sample_digital.md is missing or empty"
    exit 1
fi

if [ ! -s "$OUT_DIR/sample_digital/sample_digital.json" ]; then
    echo "Error: sample_digital.json is missing or empty"
    exit 1
fi

echo "Running smoke parse on sample_blank.pdf..."
uv run finreportparser parse tests/fixtures/sample_blank.pdf --mode fast --out "$OUT_DIR"

echo "Verifying sample_blank output files..."
if [ ! -s "$OUT_DIR/sample_blank/sample_blank.md" ]; then
    echo "Error: sample_blank.md is missing or empty"
    exit 1
fi

echo "Running smoke parse on sample_english.pdf..."
uv run finreportparser parse tests/fixtures/sample_english.pdf --mode fast --out "$OUT_DIR"

echo "Verifying sample_english output files..."
if [ ! -s "$OUT_DIR/sample_english/sample_english.md" ]; then
    echo "Error: sample_english.md is missing or empty"
    exit 1
fi

echo "Running check_numbers.py..."
uv run python scripts/check_numbers.py "$OUT_DIR/sample_digital/sample_digital.md"

echo "Smoke test passed successfully!"
