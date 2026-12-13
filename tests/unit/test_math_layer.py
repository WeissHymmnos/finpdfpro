"""Text-layer display-formula reconstruction (geometry only, no model)."""

from finreportparser.fusion.math_layer import block_latex, inline_latex_line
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


def test_inline_bold_math_run_is_not_fragmented() -> None:
    """Bold math fonts (NewTXBMI/txbmiaX) join the surrounding math run."""
    spans = [
        {
            "text": "Cov",
            "size": 10.0,
            "origin": (100.0, 100.0),
            "bbox": (100.0, 98.0, 112.0, 106.0),
            "font": "TeXGyreTermesX-Regular",
        },
        {"text": "(", "size": 10.0, "origin": (113.0, 100.0), "bbox": (113.0, 98.0, 116.0, 106.0), "font": "txsys"},
        {
            "text": "f",
            "size": 10.0,
            "origin": (117.0, 100.0),
            "bbox": (117.0, 98.0, 120.0, 106.0),
            "font": "TeXGyreTermesX-Bold",
        },
        {"text": "t", "size": 7.3, "origin": (120.0, 101.5), "bbox": (120.0, 100.0, 123.0, 105.0), "font": "NewTXMI7"},
        {"text": ", ", "size": 10.0, "origin": (123.0, 100.0), "bbox": (123.0, 98.0, 126.0, 106.0), "font": "txsys"},
        {"text": "𝜺", "size": 10.0, "origin": (127.0, 100.0), "bbox": (127.0, 98.0, 131.0, 106.0), "font": "NewTXBMI"},
        {"text": "t", "size": 7.3, "origin": (131.0, 101.5), "bbox": (131.0, 100.0, 134.0, 105.0), "font": "NewTXMI7"},
        {"text": ") = 0", "size": 10.0, "origin": (134.0, 100.0), "bbox": (134.0, 98.0, 146.0, 106.0), "font": "txsys"},
        {
            "text": "为因子",
            "size": 10.0,
            "origin": (147.0, 100.0),
            "bbox": (147.0, 98.0, 167.0, 106.0),
            "font": "FandolKai-Regular",
        },
    ]
    out = inline_latex_line(spans)
    assert out is not None
    assert out.endswith("为因子")
    assert out.count("$") == 2
    assert "Cov(f_{t}, \\varepsilon _{t}) = 0" in out


def test_multiline_english_abstract_is_text_not_formula() -> None:
    lines = [
        {"spans": [_span("In the present work we propose a new realized volatility model", 10.0, 100.0, 40.0)]},
        {"spans": [_span("to directly model and forecast the time series behavior of volatility", 10.0, 112.0, 40.0)]},
        {"spans": [_span("which is able to reproduce the memory persistence observed in data", 10.0, 124.0, 40.0)]},
    ]
    assert block_latex(lines) == ("", None)


def test_two_line_english_prose_is_not_formula() -> None:
    lines = [
        {"spans": [_span("The radial basis function network is similar in architecture", 10.0, 100.0, 40.0)]},
        {
            "spans": [
                _span("to the multilayer network except that the nodes have a localized activation", 10.0, 112.0, 40.0)
            ]
        },
    ]
    assert block_latex(lines) == ("", None)


def test_collapse_sparse_formula_grid() -> None:
    from finreportparser.extract.text_tables import _collapse_sparse_formula_grid

    grid = [
        ["因子类别", "因子基础算法", "", ""],
        ["", "∑ x", "", ""],
        ["商品成交", "∑ y", "", ""],
    ]
    out = _collapse_sparse_formula_grid(grid)
    assert out is not None
    assert len(out[0]) == 2
    assert out[0][0] == "因子类别"
    assert out[0][1] == "因子基础算法"


def test_english_caption_is_not_formula() -> None:
    lines = [{"spans": [_span("Figure 1: Snippet of the chart from DAX Future.", 10.9, 100.0, 40.0, "CMR10")]}]
    assert block_latex(lines) == ("", None)
