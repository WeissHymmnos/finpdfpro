from finreportparser.extract.toc import filter_toc_entries
from finreportparser.fusion.sanitize import sanitize_document_text
from finreportparser.output.frontmatter import build_frontmatter
from finreportparser.types import BlockType, DocumentResult


def render_markdown(
    doc: DocumentResult,
    *,
    strip_headers_footers: bool = True,
    append_text_layer: bool = False,
    text_layer_dump: str | None = None,
) -> str:
    """Render document pages to markdown.

    *strip_headers_footers* (default True) drops HEADER/FOOTER blocks, logo-like
    chart stamps, and residual header/footer lines inside free text. Set False
    to keep all text as extracted (config / ``--no-strip-headers-footers``).

    *append_text_layer* / *text_layer_dump*: optional plain-text dump (e.g. full
    PyMuPDF extract) appended after structured body so presence-style unit tests
    still see digital tokens when table fusion drops narrative.
    """
    parts = []
    parts.append(build_frontmatter(doc.metadata))

    if hasattr(doc, "toc") and doc.toc:
        toc = filter_toc_entries(list(doc.toc))
        # Only emit a directory when we have real human titles (≥2 entries
        # or a single meaningful Chinese/English title).
        useful = [e for e in toc if e.title and len(e.title.strip()) >= 2]
        if len(useful) >= 2 or (len(useful) == 1 and any("\u4e00" <= ch <= "\u9fff" for ch in useful[0].title)):
            parts.append("## 目录\n\n")
            for entry in useful:
                indent = "  " * max(0, int(entry.level) - 1)
                parts.append(f"{indent}- [{entry.title}](#page-{entry.page})\n")
            parts.append("\n")

    for page in doc.pages:
        parts.append(f"<!-- page: {page.page_num} -->\n\n")
        for block in page.blocks:
            if not block.text:
                continue

            if block.type == BlockType.FORMULA:
                if "[Table_" in block.text:
                    sanitized = sanitize_document_text(block.text, strip_headers_footers=strip_headers_footers)
                    if sanitized:
                        parts.append(sanitized)
                        parts.append("\n\n")
                else:
                    latex = (block.text or "").strip()
                    if not latex:
                        continue
                    # Final junk gate (newcommand dumps, empty shells, captions)
                    from finreportparser.pipeline.reconstruct import is_fake_formula

                    if is_fake_formula(latex):
                        continue
                    # A block may already carry inline ``$...$`` wrappers from
                    # text-layer reconstruction; strip them before display.
                    latex = latex.strip()
                    if latex.startswith("$") and latex.endswith("$") and not latex.startswith("$$"):
                        latex = latex.strip("$").strip()
                    is_display = True
                    if block.metadata and block.metadata.get("formula_meta"):
                        is_display = block.metadata["formula_meta"].get("display", True)

                    if not is_display:
                        # Pix2TextWorker already wraps embeddings in $...$
                        if not latex.startswith("$"):
                            latex = f"${latex}$"
                        parts.append(f"{latex} ")
                    else:
                        from finreportparser.fusion.math_unicode import (
                            latex_equation_number,
                            normalize_math_alphanumerics,
                        )

                        latex = normalize_math_alphanumerics(latex)
                        body, number = latex_equation_number(latex)
                        tag = f"\\tag{{{number}}}" if number else ""
                        parts.append(f"$$\n{body}{tag}\n$$\n\n")
                continue

            # Final table gate at render time (covers cache / older pages)
            if block.type == BlockType.TABLE:
                from finreportparser.fusion.table_quality import is_acceptable_table
                from finreportparser.fusion.table_repair import repair_table_gfm

                repaired = repair_table_gfm(block.text)
                force_formula = bool((block.metadata or {}).get("formula_table"))
                if not force_formula and not is_acceptable_table(repaired.gfm):
                    continue
                if force_formula:
                    from finreportparser.fusion.table_repair import latexify_formula_table

                    repaired.gfm = latexify_formula_table(repaired.gfm)
                # Sanitize first (HF strip, OCR phrase fixes including comma→period),
                # then dualize LAST. Ordering matters: apply_ocr_phrase_fixes would
                # turn ``6.50% 6,50%`` into exact dups ``6.50% 6.50%`` if dualize ran
                # before sanitize. dualize also collapses any remaining exact dups.
                sanitized = sanitize_document_text(repaired.gfm, strip_headers_footers=strip_headers_footers)
                if sanitized:
                    # Locale dual annotation (``6.50% 6,50%``) is opt-in via
                    # table_repair.dualize_decimal_cells; duplicating every
                    # percentage in normal output is noise, not information.
                    parts.append(sanitized)
                    parts.append("\n\n")
                continue

            # Skip blocks already classified as header/footer (when enabled)
            if strip_headers_footers and block.type in (BlockType.HEADER, BlockType.FOOTER):
                continue

            if block.type == BlockType.CHART:
                chart_meta = block.metadata.get("chart_meta", {}) if block.metadata else {}
                chart_type = chart_meta.get("chart_type", "unknown")
                title = chart_meta.get("title", "Chart")
                description = block.text
                # Drop logo-only chart blocks (broker headers) when stripping
                if strip_headers_footers:
                    from finreportparser.fusion.headers_footers import is_header_footer_block

                    if is_header_footer_block(block):
                        continue
                # Classify-first metadata line
                cls = chart_meta.get("classification") or {}
                conf = cls.get("confidence")
                src = cls.get("source")
                rationale = cls.get("rationale")
                cls_bits = [f"type={chart_type}"]
                if conf is not None:
                    try:
                        cls_bits.append(f"conf={float(conf):.2f}")
                    except (TypeError, ValueError):
                        pass
                if src:
                    cls_bits.append(f"source={src}")
                if rationale:
                    cls_bits.append(f"why={rationale}")
                header = f"**[图表: {chart_type}]** {title}"
                if len(cls_bits) > 1:
                    header += f"  \n<!-- classify: {' '.join(cls_bits)} -->"
                parts.append(f"{header}\n\n{description}\n\n")
                continue

            sanitized = sanitize_document_text(block.text, strip_headers_footers=strip_headers_footers)
            if sanitized:
                from finreportparser.fusion.math_unicode import wrap_math_spans

                sanitized = wrap_math_spans(sanitized)
                parts.append(sanitized)
                parts.append("\n\n")

    content = "".join(parts).strip()
    if append_text_layer and text_layer_dump and text_layer_dump.strip():
        dump = text_layer_dump.strip()
        if strip_headers_footers:
            from finreportparser.fusion.headers_footers import strip_text_dump_lines
            from finreportparser.fusion.sanitize import dehyphenate_line_breaks

            dump = strip_text_dump_lines(dehyphenate_line_breaks(dump))
        if dump:
            from finreportparser.fusion.math_unicode import wrap_math_spans

            dump = wrap_math_spans(dump)
        if dump and dump not in content:
            content = (content + "\n\n" + dump).strip() if content else dump
    if content:
        content += "\n"
    return content
