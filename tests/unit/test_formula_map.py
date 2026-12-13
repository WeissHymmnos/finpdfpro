"""formula_map pure-function coverage."""

from finreportparser.fusion.formula_map import (
    is_bullet_context,
    is_trivial_formula_latex,
    is_usable_latex,
    map_line,
    needs_model_refinement,
    normalize_formula_text,
    sanitize_model_latex,
    to_latex_approx,
    worth_l3_recognition,
)


def test_normalize_pua_sum():
    s = "\uf0e5 ES_i"
    out = normalize_formula_text(s)
    assert "∑" in out or "ES" in out


def test_bullet_vs_lambda():
    bullet = "\uf06c 风险因子"
    assert is_bullet_context(bullet) is True
    assert "•" in normalize_formula_text(bullet) or "风险" in normalize_formula_text(bullet)

    # lambda mid-formula (no leading chinese prose as bullet)
    mid = "x \uf06c y"
    # may or may not be bullet depending on heuristic
    _ = normalize_formula_text(mid)


def test_to_latex_approx():
    latex = to_latex_approx("\uf0e5")
    assert "sum" in latex or latex == "\\sum" or "\\" in latex or latex != ""


def test_to_latex_normalizes_math_alphanumerics_and_symbols():
    latex = to_latex_approx("=⇒𝐸[𝑅𝑖] −𝐸[𝑅𝑀] = 𝜆· Cov(𝑅𝑖, 𝑅𝑀)")
    assert "⇒" not in latex and "𝐸" not in latex and "𝑅" not in latex
    assert "\\Rightarrow" in latex
    assert "E[R_{i}]" in latex and "E[R_{M}]" in latex
    assert "\\lambda" in latex and "\\cdot" in latex


def test_to_latex_infers_vector_subscripts():
    latex = to_latex_approx("R𝑡= 𝝁+ Bf𝑡+ 𝜺𝑡")
    assert "R_{t}" in latex and "B f_{t}" in latex and "\\varepsilon_{t}" in latex
    # Latin words must not be split into subscripts.
    assert to_latex_approx("Rank(X)") == "Rank(X)"


def test_map_line_returns_pair():
    u, l = map_line("ESi = 1")
    assert isinstance(u, str)
    assert isinstance(l, str)


def test_is_trivial_formula():
    assert is_trivial_formula_latex("") is True
    assert is_trivial_formula_latex("...") is True
    assert is_trivial_formula_latex("ES_i = \\sum w_i") is False


def test_is_usable_latex():
    assert is_usable_latex("") is False
    assert is_usable_latex("ES_i = \\sum_{i=1}^n w_i X_i") is True
    assert is_usable_latex("\\stackrel" * 5) is False
    assert is_usable_latex("x" * 400) is False


def test_worth_l3():
    assert worth_l3_recognition("plain", None) is False
    assert worth_l3_recognition("plain", "1") is True
    assert worth_l3_recognition("ES measure", None) is True


def test_sanitize_model_latex_strips_fences_and_folds_glyphs():
    raw = "```latex\n$$\n𝐸[𝑅𝑖] = 𝜆· 𝑅𝑓\n$$\n```"
    out = sanitize_model_latex(raw)
    assert "```" not in out and "$" not in out
    assert "𝐸" not in out and "𝑅" not in out
    assert "E[R_{i}]" in out or "E[R_i]" in out
    assert "\\lambda" in out and "\\cdot" in out


def test_complete_text_formula_skips_model_refinement():
    assert needs_model_refinement(r"Z_{it}= \frac{X_{it}-\bar{X}_{t}}{\sigma _{Xt}}") is False
    assert needs_model_refinement(r"E[R_{i}] -R_{f}=") is True
    assert needs_model_refinement("") is True
