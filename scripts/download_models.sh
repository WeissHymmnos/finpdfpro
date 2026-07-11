#!/bin/bash

set -e

MODEL_DIR="${HOME}/.cache/finreportparser/models"
DRY_RUN=0

if [ "$1" = "--dry-run" ]; then
    DRY_RUN=1
    echo "Running in dry-run mode. No files will be downloaded."
fi

echo "FinReportParser Model Downloader"
echo "================================"
echo "Models will be downloaded to: ${MODEL_DIR}"
echo ""
echo "Note: Models are downloaded lazily by default when first used."
echo "This script allows you to pre-download them."
echo ""

declare -A MODELS
MODELS=(
    ["PaddleOCR_ch_PP-OCRv4_det"]="https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_det_infer.tar (Size: ~4.7MB)"
    ["PaddleOCR_ch_PP-OCRv4_rec"]="https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_rec_infer.tar (Size: ~10.6MB)"
    ["PaddleStructure_ch_ppstructure_mobile_v2.0_SLANet"]="https://paddleocr.bj.bcebos.com/ppstructure/models/slanet/ch_ppstructure_mobile_v2.0_SLANet_infer.tar (Size: ~9.4MB)"
)

if [ $DRY_RUN -eq 0 ]; then
    mkdir -p "${MODEL_DIR}"
fi

for model_name in "${!MODELS[@]}"; do
    model_info="${MODELS[$model_name]}"
    url=$(echo "$model_info" | awk '{print $1}')
    size_info=$(echo "$model_info" | cut -d' ' -f2-)
    
    echo "Model: ${model_name}"
    echo "URL: ${url}"
    echo "Info: ${size_info}"
    echo "Destination: ${MODEL_DIR}/${model_name}"
    
    if [ $DRY_RUN -eq 0 ]; then
        echo "Downloading..."
        echo "Download skipped in this stub script."
    fi
    echo "--------------------------------"
done

echo "Done."
