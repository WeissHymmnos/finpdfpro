"""Large-corpus generator + vertical_pass on synthetic zh/en PDFs.

Uses shipped ``load_config`` + ``parse_pdf`` (no mock of the parser).
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gen_mod():
    return _load("generate_eval_corpus", REPO / "scripts" / "generate_eval_corpus.py")


@pytest.fixture(scope="module")
def eval_mod():
    return _load("eval_large_corpus", REPO / "scripts" / "eval_large_corpus.py")


def test_generate_zh_en_minimum_counts(gen_mod, tmp_path: Path) -> None:
    m = gen_mod.generate(tmp_path / "corpus", zh=3, en=3)
    assert m["zh_generated"] >= 3
    assert m["en_generated"] >= 3
    for e in m["entries"]:
        if e.get("source") == "repo_fixture":
            continue
        assert Path(e["path"]).is_file()
        assert e["language"] in ("zh", "en")


def test_synthetic_zh_en_parse_tables_via_shipped_path(gen_mod, tmp_path: Path) -> None:
    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    m = gen_mod.generate(tmp_path / "corpus", zh=2, en=2)
    for e in m["entries"]:
        if e.get("source") == "repo_fixture":
            continue
        pdf = Path(e["path"])
        odir = tmp_path / "out" / pdf.stem
        cfg = load_config(
            overrides={
                "profile": "lite",
                "resume": False,
                "out_dir": str(odir),
                "cache_dir": str(odir / ".cache"),
            }
        )
        doc = parse_pdf(pdf, cfg, out_dir=odir, resume=False)
        n_tables = sum(1 for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text)
        chars = sum(len(b.text or "") for p in doc.pages for b in p.blocks)
        assert len(doc.pages) >= 1
        assert chars > 0
        if e.get("expects_table"):
            assert n_tables >= 1, f"{pdf.name} expected table"


def test_large_eval_runner_smoke_per_document_gold(gen_mod, eval_mod, tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    gen_mod.generate(corpus, zh=2, en=2)
    import json

    man = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    man["entries"] = [e for e in man["entries"] if e.get("source") != "repo_fixture"]
    (corpus / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    report = eval_mod.run_eval(corpus, profile="lite", out_dir=tmp_path / "eval", workers=1)
    s = report["summary"]
    assert s["comparison"] == "per_document_ground_truth_token_match"
    assert s["crashes"] == 0
    assert s["fail"] == 0
    assert s["total"] >= 4
    assert s["accuracy"] >= 0.9999
    for r in report["results"]:
        if r.get("exempt"):
            continue
        assert r.get("doc_match") is True
        assert float(r.get("token_recall") or 0) >= 1.0
        assert Path(r["path"]).is_file()
