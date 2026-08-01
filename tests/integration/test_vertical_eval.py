"""Integration: vertical eval harness on offline Chinese fixtures.

Drives shipped ``load_config`` + ``parse_pdf`` via ``scripts/eval_vertical.py``
logic (imported as a module) — not a reimplementation of the parser.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "eval_vertical.py"


def _load_eval_module():
    spec = importlib.util.spec_from_file_location("eval_vertical", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["eval_vertical"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def eval_mod():
    if not SCRIPT.is_file():
        pytest.skip("eval_vertical.py missing")
    return _load_eval_module()


def test_vertical_eval_lite_all_fixtures_pass(eval_mod, tmp_path: Path) -> None:
    report = eval_mod.run_eval(profiles=["lite"], out_dir=tmp_path / "eval")
    summary = report["summary"]
    assert summary["crashes"] == 0, summary.get("fail_names")
    assert summary["vertical_fail"] == 0, summary.get("fail_names")
    # Table-bearing Chinese fixtures must show tables
    for row in report["results"]:
        if row.get("expects_tables") and row["profile"] == "lite":
            assert row["n_tables"] >= 1, row
            assert row["chars"] > 0


def test_vertical_eval_sample_digital_headers(eval_mod, tmp_path: Path) -> None:
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdf = REPO / "tests" / "fixtures" / "sample_digital.pdf"
    assert pdf.is_file()
    odir = tmp_path / "digital"
    cfg = load_config(
        overrides={
            "profile": "lite",
            "resume": False,
            "out_dir": str(odir),
            "cache_dir": str(odir / ".cache"),
        }
    )
    doc = parse_pdf(pdf, cfg, out_dir=odir, resume=False)
    tables = [b.text or "" for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE]
    assert tables
    blob = "\n".join(tables)
    assert "营业收入" in blob or "归母" in blob or "100" in blob
    assert "2024" in blob or "2025" in blob
