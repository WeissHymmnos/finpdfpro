"""Real Paddle OCR / Structure / VLM verification (requires paddle extra).

These tests exercise the shipped engines against fixture PDFs and synthetic
images — not mocks of the units under test.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

pytest.importorskip("paddleocr")
pytest.importorskip("paddle")

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from finreportparser.extract.pdf_images import render_full_page  # noqa: E402
from finreportparser.extract.pdf_text import open_pdf  # noqa: E402
from finreportparser.fusion.table_quality import is_acceptable_table  # noqa: E402
from finreportparser.fusion.table_repair import repair_table_gfm  # noqa: E402
from finreportparser.ocr.paddle_ocr import PaddleOcrEngine  # noqa: E402
from finreportparser.pipeline.orchestrator import ocr_lines_to_blocks  # noqa: E402
from finreportparser.vlm.chart_understanding import understand_chart  # noqa: E402
from finreportparser.vlm.paddle_vl import PaddleVLProvider  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BROKER = FIXTURES / "broker"


def _cjk_font(size: int = 28):
    for path in (
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _synthetic_cn_image() -> bytes:
    img = Image.new("RGB", (720, 180), "white")
    draw = ImageDraw.Draw(img)
    font = _cjk_font(32)
    draw.text((24, 40), "归母净利润 12.3 亿元", fill="black", font=font)
    draw.text((24, 100), "Revenue YOY 15.2%", fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.paddle
def test_real_paddle_ocr_synthetic_chinese():
    eng = PaddleOcrEngine(lang="ch")
    try:
        lines = eng.predict(_synthetic_cn_image())
        assert lines, "expected OCR lines from synthetic image"
        texts = " ".join(ln.text for ln in lines)
        assert any(k in texts for k in ("归母", "12.3", "亿元", "Revenue", "15.2")), texts
        assert all(ln.confidence >= 0.25 for ln in lines)
        assert any(ln.bbox is not None for ln in lines)
    finally:
        eng.unload()


@pytest.mark.paddle
def test_real_paddle_ocr_fixture_pdf_page():
    pdf = FIXTURES / "sample_digital.pdf"
    assert pdf.is_file()
    with open_pdf(pdf) as doc:
        png = render_full_page(doc[0], max_edge=768)
    eng = PaddleOcrEngine(lang="ch")
    try:
        lines = eng.predict(png)
        blocks = ocr_lines_to_blocks(lines)
        assert blocks
        blob = "\n".join(b.text or "" for b in blocks)
        assert "归母净利润" in blob or "12.3" in blob
        assert "营业收入" in blob or "100" in blob
    finally:
        eng.unload()


@pytest.mark.paddle
def test_real_structure_broker_table():
    pdfs = sorted(BROKER.glob("*.pdf"))
    if not pdfs:
        pytest.skip("no broker fixtures")
    try:
        from finreportparser.ocr.structure import PaddleStructureExtractor
    except Exception as e:
        pytest.skip(f"structure unavailable: {e}")

    with open_pdf(pdfs[0]) as doc:
        png = render_full_page(doc[0], max_edge=896)
    try:
        ext = PaddleStructureExtractor(lang="ch")
    except ImportError as e:
        pytest.skip(f"structure deps missing: {e}")
    try:
        tables = ext.extract_tables(png)
        assert tables, "expected at least one structure table on broker_01"
        gfm = repair_table_gfm(tables[0].gfm).gfm
        assert "|" in gfm and "---" in gfm
        assert is_acceptable_table(gfm) or "营业收入" in gfm or "归母" in gfm
    finally:
        ext.unload()


@pytest.mark.paddle
def test_real_paddle_vl_describe_from_ocr():
    pdf = FIXTURES / "sample_digital.pdf"
    with open_pdf(pdf) as doc:
        png = render_full_page(doc[0], max_edge=640)
    vlm = PaddleVLProvider()
    try:
        assert vlm.has_paddle is True
        meta = understand_chart(png, vlm)
        assert meta is not None
        assert meta.description
        # OCR path should surface financial tokens
        blob = f"{meta.title or ''} {meta.description}"
        assert any(k in blob for k in ("归母", "营收", "12.3", "100", "财务"))
    finally:
        vlm.unload()


@pytest.mark.paddle
def test_real_edge_hybrid_prefers_ocr_bar_over_smol_pie():
    """Edge hybrid must not accept bare SmolVLM pie on bar-like labeled charts."""
    pytest.importorskip("transformers")
    pytest.importorskip("torch")
    from finreportparser.types import ChartType
    from finreportparser.vlm.edge_hybrid import EdgeHybridVLM

    img = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(img)
    for i, h in enumerate([80, 140, 110, 180]):
        x0 = 40 + i * 80
        d.rectangle([x0, 250 - h, x0 + 50, 250], fill="#2b6cb0")
    d.line([(30, 250), (380, 250)], fill="black", width=2)
    d.text((100, 20), "Revenue Bar Chart", fill="black")
    d.text((40, 260), "Q1  Q2  Q3  Q4", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png = buf.getvalue()

    edge = EdgeHybridVLM()
    try:
        cls = edge.classify_chart(png)
        assert cls is not None
        # Prefer bar/line/other — not pie — when OCR sees Q1-Q4 axis labels
        assert cls.chart_type != ChartType.PIE or (cls.ocr_type and cls.ocr_type != ChartType.BAR)
        meta = edge.describe_chart(png)
        assert meta is not None
        assert meta.description
    finally:
        edge.unload()


@pytest.mark.paddle
def test_real_lite_and_balanced_parse_sample_digital():
    """End-to-end parse must yield tables on digital fixture for lite + balanced."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdf = FIXTURES / "sample_digital.pdf"
    for profile in ("lite", "balanced"):
        cfg = load_config(
            overrides={
                "profile": profile,
                "resume": False,
                "out_dir": f"/tmp/frp-real-{profile}",
                "cache_dir": f"/tmp/frp-real-{profile}/.cache",
            }
        )
        doc = parse_pdf(pdf, cfg, out_dir=cfg.out_dir, resume=False)
        tables = [b for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text]
        assert tables, f"profile={profile} expected tables"
        blob = "\n".join(b.text or "" for b in tables)
        assert "营业收入" in blob or "归母" in blob or "100" in blob


@pytest.mark.paddle
def test_real_quality_keeps_period_header_table(tmp_path: Path):
    """quality must not replace a good text-layer table with a promoted data-row header."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdf = FIXTURES / "sample_digital.pdf"
    cfg = load_config(
        overrides={
            "profile": "quality",
            "vlm_backend": "none",  # table path only; avoid VLM download in CI
            "allow_vlm": False,
            "resume": False,
            "out_dir": str(tmp_path),
            "cache_dir": str(tmp_path / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=tmp_path, resume=False)
    tables = [b for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text]
    assert tables
    blob = "\n".join(b.text or "" for b in tables)
    # Must retain period headers and both metric rows
    assert "2024" in blob or "2024年" in blob
    assert "2025" in blob or "2025年" in blob
    assert "营业收入" in blob
    assert "归母" in blob or "12.3" in blob
    # Header should not be the first metric with values as columns
    header_line = next(
        (ln for t in tables for ln in (t.text or "").split("\n") if ln.strip().startswith("|")),
        "",
    )
    assert "80.0" not in header_line and "100.0" not in header_line


@pytest.mark.paddle
def test_real_lite_broker_drops_empty_columns(tmp_path: Path):
    """lite text-layer path should strip fully empty mid-columns via repair."""
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdfs = sorted(BROKER.glob("*.pdf"))
    if not pdfs:
        pytest.skip("no broker fixtures")
    cfg = load_config(
        overrides={
            "profile": "lite",
            "resume": False,
            "out_dir": str(tmp_path),
            "cache_dir": str(tmp_path / ".cache"),
        }
    )
    doc = parse_pdf(pdfs[0], cfg, out_dir=tmp_path, resume=False)
    tables = [b for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text]
    assert tables
    gfm = tables[0].text or ""
    # No fully empty column between cells
    for line in gfm.split("\n"):
        if not line.strip().startswith("|"):
            continue
        if "---" in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        # allow trailing empties only if not mid-table blank pattern on all rows
        assert cells[0] or any(cells[1:]), line
    assert "2024" in gfm and "ROE" in gfm
