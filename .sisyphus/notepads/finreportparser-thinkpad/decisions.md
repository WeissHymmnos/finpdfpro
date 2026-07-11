# Decisions — finreportparser-thinkpad

## Architecture (Oracle/Metis locked)
- llama-server single sidecar for VLM
- Dynamic workers by page class
- Interfaces early: BaseTableExtractor, BaseVLMProvider
- VLM never for dense table numbers

## Packaging
- core + extras [vlm],[mineru],[openvino]
- Output: ./output/{stem}/ default + --sidecar
