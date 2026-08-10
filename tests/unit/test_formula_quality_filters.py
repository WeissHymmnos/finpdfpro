"""Formula junk filters + table dual-column reject (zero-cost heuristics)."""

from __future__ import annotations

from finreportparser.fusion.formula_map import is_usable_latex
from finreportparser.fusion.table_quality import is_acceptable_table, score_table
from finreportparser.output.markdown import render_markdown
from finreportparser.pipeline.reconstruct import is_fake_formula, promote_formulas
from finreportparser.types import (
    BlockType,
    DocumentMetadata,
    DocumentResult,
    PageBlock,
    PageResult,
    QualityMode,
)


def test_is_fake_formula_rejects_newcommand_and_shells():
    assert is_fake_formula("")
    assert is_fake_formula(r"$$ \text{Failed to extract formula} $$")
    assert is_fake_formula(r"$$ \text{Formula placeholder} $$")
    assert is_fake_formula(r"\newcommand{\R} {\mathbb R} \newcommand{\1} {\mathrm{div}}")
    assert is_fake_formula(r"1 . 1 . 2 \intertext{} 1 . 1 . 2 \textit{}")
    assert is_fake_formula(r"\mathrm{Figure 1. Returns}")
    # Real-looking equation keeps
    assert not is_fake_formula(r"w_i = \frac{1/\sigma_i}{\sum_j 1/\sigma_j}")
    assert not is_fake_formula(r"ES = \sum_i w_i ES_i")


def test_is_usable_latex_rejects_newcommand():
    assert not is_usable_latex(r"\newcommand{\R}{\mathbb{R}}")
    assert is_usable_latex(r"ES_i = \sum w_i")


def test_promote_formulas_drops_empty_and_fake_without_shells():
    blocks = [
        PageBlock(type=BlockType.FORMULA, text=""),  # empty
        PageBlock(type=BlockType.FORMULA, text=r"$$ \text{Failed to extract formula} $$"),
        PageBlock(type=BlockType.FORMULA, text=r"\newcommand{\R}{\mathbb R}"),
        PageBlock(type=BlockType.FORMULA, text=r"w_i = 1/\sigma_i"),
        PageBlock(type=BlockType.TEXT, text="普通正文"),
    ]
    out = promote_formulas(blocks, recognizer=None, crop_callback=None)
    formulas = [b for b in out if b.type == BlockType.FORMULA]
    assert len(formulas) == 1
    assert "w_i" in (formulas[0].text or "")
    assert not any("Failed to extract" in (b.text or "") for b in out)
    assert not any("placeholder" in (b.text or "").lower() for b in out)


def test_render_markdown_skips_fake_formula_blocks():
    doc = DocumentResult(
        metadata=DocumentMetadata(title="t", source="s.pdf", mode=QualityMode.BALANCED),
        pages=[
            PageResult(
                page_num=1,
                blocks=[
                    PageBlock(type=BlockType.FORMULA, text=r"\newcommand{\R}{\mathbb R}"),
                    PageBlock(type=BlockType.FORMULA, text=r"ES = \sum_i w_i"),
                    PageBlock(type=BlockType.TEXT, text="body"),
                ],
            )
        ],
    )
    md = render_markdown(doc)
    assert "newcommand" not in md
    assert "ES" in md
    assert "body" in md


def test_score_table_rejects_contact_prose_dual_column():
    gfm = (
        "| 联系人:周一洋 | 而在基于波动率倒数加权的FOF 组合中，95%以上的资产都配置于国债之上，"
        "因此不论是收益还是风险都是最低的。虽然风险平价FOF 的总回报率不及等权 |\n"
        "| --- | --- |\n"
        "| Tel:(021)23219774 | 因此不论是收益还是风险都是最低的。虽然风险平价FOF 的总回报率不及等权 |\n"
    )
    assert score_table(gfm) == 0.0
    assert not is_acceptable_table(gfm)


def test_score_table_keeps_real_numeric_grid():
    gfm = (
        "| 指标 | 2022 | 2023 |\n"
        "| --- | --- | --- |\n"
        "| 营业收入 | 100.0 | 120.0 |\n"
        "| 净利润 | 10.0 | 15.0 |\n"
        "| ROE | 12.0% | 14.5% |\n"
    )
    assert score_table(gfm) >= 0.42
    assert is_acceptable_table(gfm)


def test_score_table_rejects_title_date_stamp_from_research_pdf():
    """Frozen multi-factor PDFs: empty col + 专题报告 / date must not pass."""
    gfm = (
        "|  | 量化投资专题报告 |\n"
        "| --- | --- |\n"
        "|  | 2010年05月26日 |\n"
    )
    assert score_table(gfm) == 0.0
    assert not is_acceptable_table(gfm)

    gfm2 = (
        "|  | 风格因子驱动下的行业选择：超配金融地产 |\n"
        "| --- | --- |\n"
        "|  | ——2010年中期量化投资专题系列报告二 |\n"
    )
    assert score_table(gfm2) == 0.0
    assert not is_acceptable_table(gfm2)

    # 3-col cover header (学海纵横 series)
    gfm3 = (
        "| 金融工程深度 | 报告日期：2024年03月26日 |  |\n"
        "| --- | --- | --- |\n"
        "|  |  | 报告日期：2024年03月26日 |\n"
        "| 全球宏观投资：宏观趋势与宏观套利 |  |  |\n"
        "| ——学海纵横系列之六 |  |  |\n"
    )
    assert score_table(gfm3) == 0.0
    assert not is_acceptable_table(gfm3)


def test_is_fake_formula_rejects_picture_chart_axis_junk():
    """Balanced multi-factor PDF emitted chart OCR as formula with picture env."""
    latex = (
        r"\begin{array} {c} {\mathrm{~ 2 4 0 , ~ 0 0^9_6 ~} "
        r"\left[ \begin{picture} {-----------------------} \\ "
        r"{--------------} \\ \end{picture} \right]} \\ "
        r"{\mathrm{~ 2 0 0 , ~ 0 0^9_6 ~} ]} \\ \end{array}"
    )
    assert is_fake_formula(latex) is True


def test_is_fake_formula_rejects_intertext_garbage():
    """Pix2Text: S_T=\\intertext{F e g s s...} must not survive export."""
    assert is_fake_formula(r"S_{T}=\, \intertext{F e g s s s s s s}")
    assert is_fake_formula(r"1 . 1 . 2 \intertext{} 1 . 1 . 2")
    # Real weight formula still kept
    assert not is_fake_formula(r"w_i = \frac{1/\sigma_i}{\sum_j 1/\sigma_j}")


def test_is_fake_formula_rejects_pure_symbol_array():
    """Chart legend markers misread as formula (ddag/star array)."""
    latex = (
        r"\begin{array} {c} {\ddag_{3} \mathrm{:}} \\ "
        r"{\ddag_{4} \mathrm{:}} \\ {\ddag_{4} \mathrm{:}} \\ "
        r"{\star_{4} \mathrm{:}} \\ \end{array}"
    )
    assert is_fake_formula(latex) is True


def test_is_fake_formula_rejects_email_and_contact_in_latex():
    """Cover contact OCR into array/texttt must be dropped."""
    latex = (
        r"\begin{array} {l} {{\texttt{A n s i t i o n=\# \pm} "
        r"\texttt{s i n g} \texttt{s i t i o n=}}} \\ "
        r"{{\texttt{t h e r s i t i o n : y a n g y e 1 @ g s z q . c o m}}} \\ "
        r"\end{array}"
    )
    # Spaced letters alone would catch; also explicit email form
    assert is_fake_formula(latex) is True
    assert is_fake_formula(r"contact: foo.bar@example.com")
    assert is_fake_formula(r"电话：021-38674835 邮箱：a@b.com")


def test_is_fake_formula_rejects_empty_digit_matrix():
    """Axis-tick residue: matrix of empty cells + 1,2,3 only."""
    latex = r"\begin{matrix} {} & {} & {1} \\ {} & {} & {2} \\ {} & {} & {3} \\ \end{matrix}"
    assert is_fake_formula(latex) is True


def test_is_fake_formula_rejects_dotted_axis_array():
    latex = (
        r"\begin{array} {l} {\mathtt{N i s y p .} \mp{. . . . . . . . . . . . . .}} \\ "
        r"{\mathcal{N i s} \mathcal{N i t}} \\ \end{array}"
    )
    assert is_fake_formula(latex) is True


def test_is_fake_formula_rejects_phone_and_spaced_digit_salad():
    """Broker cover phones / dates OCR'd as formula must drop."""
    assert is_fake_formula(r"\qquad\qquad\qquad0 2 1 \mathrm{-} 6 3 3 2 5 8 8 8^{*} 6 0 7 7")
    assert is_fake_formula(r"\begin{matrix} 1 5 : 5 m \\ 8 6-2 1-6 8 4 0 7 2 7 6 \end{matrix}")
    assert is_fake_formula(r"- 2 0 1 7-0 3-1 7 \parallel2 0 1 7-0 3-1 9")
    # Real short valuation identity keeps
    assert not is_fake_formula(r"P = EPS \times PE")
    assert not is_fake_formula(r"E=\frac{7}{x}")


def test_is_fake_formula_rejects_prose_dashes_and_citation_residue():
    assert is_fake_formula(r"综合打分。我们令策略的中证800 权重=max(min(50%+综合打分,100%),0%)，")
    assert is_fake_formula(r"\begin{array} {c} {-----} \\ {-----} \\ {-----} \\ \end{array}")
    assert is_fake_formula(r"[27–31].")
    assert is_fake_formula(r"\sharp\mathbb{Z} \neq2 0 2 1 / 1 2 / 2 5")
    assert is_fake_formula(r"\frac{5} {\approx}")
    # real correlation formula keeps
    assert not is_fake_formula(
        r"C_{ij}^{\varepsilon}=\frac{\langle R_i^{\varepsilon}(t) R_j^{\varepsilon}(t)\rangle}{\sigma}"
    )


def test_render_markdown_drops_residual_ocr_garble_classes():
    """Export path must not emit residual OCR formula classes from real PDFs."""
    junks = [
        r"S_{T}=\, \intertext{F e g s s s s s s}",
        r"\begin{array} {c} {\ddag_{3} \mathrm{:}} \\ {\star_{4} \mathrm{:}} \\ \end{array}",
        r"\begin{matrix} {} & {} & {1} \\ {} & {} & {2} \\ \end{matrix}",
        r"email a@b.com in fake math",
        r"\qquad0 2 1 \mathrm{-} 6 3 3 2 5 8 8 8^{*} 6 0 7 7",
    ]
    blocks = [PageBlock(type=BlockType.FORMULA, text=j) for j in junks]
    blocks.append(PageBlock(type=BlockType.FORMULA, text=r"ES = \sum_i w_i ES_i"))
    doc = DocumentResult(
        metadata=DocumentMetadata(title="t", source="s.pdf", mode=QualityMode.BALANCED),
        pages=[PageResult(page_num=1, blocks=blocks)],
    )
    md = render_markdown(doc)
    assert "intertext" not in md
    assert "ddag" not in md
    assert "a@b.com" not in md
    assert r"\begin{matrix}" not in md
    assert "ES" in md
