from finreportparser.types import DocumentResult
from finreportparser.output.frontmatter import build_frontmatter

def render_markdown(doc: DocumentResult) -> str:
    parts = []
    parts.append(build_frontmatter(doc.metadata))
    
    if hasattr(doc, "toc") and doc.toc:
        parts.append("## 目录\n\n")
        for entry in doc.toc:
            indent = "  " * (entry.level - 1)
            parts.append(f"{indent}- [{entry.title}](#page-{entry.page})\n")
        parts.append("\n")
        
    for page in doc.pages:
        parts.append(f"<!-- page: {page.page_num} -->\n\n")
        for block in page.blocks:
            if not block.text:
                continue
            parts.append(block.text)
            parts.append("\n\n")
                
    content = "".join(parts).strip()
    if content:
        content += "\n"
    return content
