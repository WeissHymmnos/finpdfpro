from typing import Dict, Any
from finreportparser.types import DocumentResult

def reprocess_low_conf(doc: DocumentResult) -> DocumentResult:
    return doc

def run_quality_checks(doc: DocumentResult) -> Dict[str, Any]:
    low_conf_count = 0
    for page in doc.pages:
        for block in page.blocks:
            if block.confidence is not None and block.confidence < 0.8:
                low_conf_count += 1
                
    mermaid_invalid_count = 0
    for mermaid in doc.mermaid:
        if not mermaid.code.strip().startswith("graph") and not mermaid.code.strip().startswith("pie") and not mermaid.code.strip().startswith("sequenceDiagram"):
            mermaid_invalid_count += 1
            
    metrics_count = len(doc.metrics)
    
    quality_dict = {
        "low_conf_count": low_conf_count,
        "mermaid_invalid_count": mermaid_invalid_count,
        "metrics_count": metrics_count
    }
    
    doc.quality = quality_dict
    
    if low_conf_count > 10:
        doc = reprocess_low_conf(doc)
        
    return quality_dict
