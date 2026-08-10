"""Config.max_pages is honored by parse_pdf (page cap for audits/smokes)."""

from __future__ import annotations

from pathlib import Path

import pytest

from finreportparser.config import load_config
from finreportparser.pipeline.orchestrator import parse_pdf


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_digital.pdf"


@pytest.mark.skipif(not FIXTURE.exists(), reason="sample_digital.pdf missing")
def test_max_pages_caps_document_pages(tmp_path: Path):
    cfg = load_config(
        overrides={
            "profile": "lite",
            "max_pages": 1,
            "out_dir": str(tmp_path),
            "resume": False,
            "cache_dir": str(tmp_path / ".cache"),
        }
    )
    doc = parse_pdf(FIXTURE, config=cfg, out_dir=tmp_path, resume=False)
    assert len(doc.pages) == 1


def test_max_pages_config_default_zero():
    cfg = load_config(overrides={"mode": "fast"})
    assert getattr(cfg, "max_pages", None) == 0
