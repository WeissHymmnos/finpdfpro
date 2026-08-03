"""Unit tests for per-document gold comparison (shipped helper)."""

from finreportparser.eval.doc_compare import compare_document_to_gold


def test_all_tokens_match() -> None:
    gold = {
        "required_tokens": ["财务指标", "营业收入", "100.0", "2024年"],
        "must_have_table": True,
    }
    blob = "| 财务指标 | 2024年 |\n| 营业收入 | 100.0亿元 |"
    r = compare_document_to_gold(blob, gold, n_tables=1, pages=1)
    assert r["doc_match"] is True
    assert r["token_recall"] == 1.0
    assert r["missing_tokens"] == []


def test_missing_token_fails_doc() -> None:
    gold = {"required_tokens": ["财务指标", "归母净利润", "12.3"], "must_have_table": True}
    blob = "| 财务指标 | 营收 | 100 |"
    r = compare_document_to_gold(blob, gold, n_tables=1, pages=1)
    assert r["doc_match"] is False
    assert "归母净利润" in r["missing_tokens"] or "12.3" in r["missing_tokens"]


def test_blank_exempt() -> None:
    gold = {"blank": True, "required_tokens": []}
    r = compare_document_to_gold("", gold, n_tables=0, pages=1)
    assert r["doc_match"] is True
    assert r.get("exempt") is True
