"""Text-layer display-formula reconstruction (geometry only, no model)."""

from finreportparser.fusion.math_layer import block_latex
from finreportparser.fusion.math_unicode import latex_equation_number, normalize_math_alphanumerics


def _span(text: str, size: float, y: float, x: float, font: str = "NewTXMI") -> dict:
    return {"text": text, "size": size, "origin": (x, y), "font": font}


def test_math_alphanumerics_fold_to_ascii() -> None:
    assert normalize_math_alphanumerics("𝑅𝐿𝑆,𝑡+1") == "RLS,t+1"
    assert normalize_math_alphanumerics("𝜎") == "σ"
    assert normalize_math_alphanumerics("普通文本") == "普通文本"


def test_prose_block_is_not_converted() -> None:
    lines = [{"spans": [_span("这是一个零投资组合", 10.0, 100.0, 40.0, "FandolKai-Regular")]}]
    assert block_latex(lines) == ("", None)


def test_superscript_and_subscript_levels() -> None:
    lines = [
        {
            "spans": [
                _span("R", 10.0, 100.0, 40.0),
                _span("it", 7.3, 101.5, 47.0),
                _span("=w", 10.0, 100.0, 56.0, "txmiaX"),
                _span("2", 7.3, 98.5, 66.0),
            ]
        }
    ]
    latex, _ = block_latex(lines)
    assert latex == "R_{it}=w^{2}"


def test_equation_number_is_split_out() -> None:
    lines = [
        {"spans": [_span("x=1", 10.0, 100.0, 40.0, "txmiaX")]},
        {"spans": [_span("(1.20)", 10.0, 130.0, 40.0, "TeXGyreTermesX-Regular")]},
    ]
    latex, number = block_latex(lines)
    assert latex == "x=1"
    assert number == "1.20"


def test_latex_equation_number_inline() -> None:
    assert latex_equation_number("x = 1 （2.3）") == ("x = 1", "2.3")
    assert latex_equation_number("x = 1") == ("x = 1", None)


def test_fraction_and_sqrt_rebuilt_from_rules():
    from finreportparser.fusion.math_layer import fraction_candidates

    spans = [
        {"text": "Rank(X)", "size": 7.3, "origin": (300, 638), "font": "NewTXMI7"},
        {"text": "N", "size": 7.3, "origin": (314, 652), "font": "NewTXMI7"},
        {"text": "t", "size": 5.5, "origin": (321, 653), "font": "NewTXMI5"},
    ]
    out = fraction_candidates(spans, [(287.0, 352.0, 642.0)])
    assert len(out) == 1
    latex, _bbox, _keys = out[0]
    assert latex == "\\frac{Rank(X)}{N_{t}}"


def test_sum_limits_tighten():
    from finreportparser.fusion.math_layer import _sum_limits

    assert _sum_limits("\\sum _{t=1} ^{T} x") == "\\sum_{t=1}^{T} x"


def test_table_rule_does_not_eat_prose() -> None:
    """A table row separator left of a paragraph must not form a fraction."""
    from finreportparser.fusion.math_layer import fraction_candidates

    # 'Business Unit ...' sits at x>=211 while the rule ends at x=210.
    spans = [
        {"text": "BU", "size": 9.0, "origin": (180.0, 320.0), "bbox": (180.0, 318.0, 195.0, 326.0), "font": "Times"},
        {
            "text": "Business Unit",
            "size": 9.0,
            "origin": (211.6, 340.6),
            "bbox": (211.6, 338.0, 263.2, 344.0),
            "font": "Times",
        },
    ]
    assert fraction_candidates(spans, [(182.0, 210.0, 331.0)]) == []
