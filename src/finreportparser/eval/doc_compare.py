"""Per-document comparison of parse output against ground-truth tokens.

Used by large-corpus evaluation so accuracy is **document-aligned**, not only
crash/table-presence heuristics.
"""

from __future__ import annotations

import re
from typing import Any


def normalize_blob(text: str) -> str:
    """Collapse whitespace for robust token containment checks."""
    if not text:
        return ""
    return re.sub(r"\s+", "", text)


def compare_document_to_gold(
    blob: str,
    gold: dict[str, Any],
    *,
    n_tables: int = 0,
    pages: int = 0,
    crash: bool = False,
) -> dict[str, Any]:
    """Compare full-document text (all blocks) to per-PDF ground truth.

    A document **matches** when:
    - no crash
    - pages >= 1
    - blank gold: no further content requirements
    - non-blank: chars > 0
    - every required_token appears in the normalized blob
    - if must_have_table: n_tables >= 1

    Returns hit list, misses, token_recall, and doc_match bool.
    """
    if crash:
        return {
            "doc_match": False,
            "token_total": len(gold.get("required_tokens") or []),
            "token_hits": 0,
            "token_recall": 0.0,
            "missing_tokens": list(gold.get("required_tokens") or []),
            "table_ok": False,
            "reason": "crash",
        }

    if pages < 1:
        return {
            "doc_match": False,
            "token_total": len(gold.get("required_tokens") or []),
            "token_hits": 0,
            "token_recall": 0.0,
            "missing_tokens": list(gold.get("required_tokens") or []),
            "table_ok": False,
            "reason": "zero_pages",
        }

    if gold.get("blank"):
        return {
            "doc_match": True,
            "token_total": 0,
            "token_hits": 0,
            "token_recall": 1.0,
            "missing_tokens": [],
            "table_ok": True,
            "reason": "blank_exempt",
            "exempt": True,
        }

    raw = blob or ""
    norm = normalize_blob(raw)
    if not norm and gold.get("require_nonempty", True):
        return {
            "doc_match": False,
            "token_total": len(gold.get("required_tokens") or []),
            "token_hits": 0,
            "token_recall": 0.0,
            "missing_tokens": list(gold.get("required_tokens") or []),
            "table_ok": n_tables >= 1,
            "reason": "empty_content",
        }

    required = [str(t) for t in (gold.get("required_tokens") or []) if str(t).strip()]
    missing: list[str] = []
    hits = 0
    for tok in required:
        nt = normalize_blob(tok)
        if not nt:
            continue
        if nt in norm or tok in raw:
            hits += 1
        else:
            missing.append(tok)

    token_total = len(required)
    token_recall = (hits / token_total) if token_total else 1.0
    must_table = bool(gold.get("must_have_table") or gold.get("expects_table"))
    table_ok = (n_tables >= 1) if must_table else True

    # Strict document match: all gold tokens present + table expectation
    doc_match = table_ok and token_recall >= 1.0 and not missing

    return {
        "doc_match": doc_match,
        "token_total": token_total,
        "token_hits": hits,
        "token_recall": token_recall,
        "missing_tokens": missing,
        "table_ok": table_ok,
        "reason": "ok" if doc_match else ("missing_tokens" if missing else "table_missing"),
        "exempt": False,
    }
