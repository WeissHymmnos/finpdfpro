#!/usr/bin/env python3
"""Score markdown candidates with allenai olmOCR-Bench unit tests.

Uses the official ``olmocr.bench.tests`` module from a local clone of
https://github.com/allenai/olmocr (path via --olmocr-src or OLMOCR_SRC).

Layout expected (same as official benchmark.py)::

    <workspace>/
      subset_tests/*.jsonl          # unit tests
      pdfs/<rel>.pdf                # optional; not required for scoring
      candidates/<tool_name>/
        <pdf_stem>_pg<page>_repeat1.md

Overall score = macro average of per-jsonl pass rates (official definition).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


def _install_katex_stub() -> None:
    """Always stub katex render for offline/CPU-only scoring (no Playwright browser).

    Official MathTest still runs; equation equality uses normalized LaTeX strings
    instead of browser KaTeX DOM comparison. Presence/order/table use full
    official logic from allenai/olmocr.
    """
    import types

    render_mod = types.ModuleType("olmocr.bench.katex.render")

    def render_equation(eq: str, *a, **k):
        return eq

    def compare_rendered_equations(a, b) -> bool:
        import re

        def norm(x: str) -> str:
            x = (x or "").strip()
            x = re.sub(r"\s+", "", x)
            x = x.replace("\\,", "").replace("\\;", "").replace("\\!", "").replace("\\quad", "").replace("\\qquad", "")
            x = x.replace("\\mid", "|").replace("\\middle|", "|")
            x = x.replace("\\leq", "\\le").replace("\\geq", "\\ge").replace("\\rightarrow", "\\to")
            x = x.replace("\\bm", "").replace("\\mathbf", "").replace("\\mathrm", "").replace("\\rm", "")
            x = x.replace("\\mathcal", "").replace("\\text", "").replace("\\operatorname", "")
            x = x.replace("$$", "").replace("$", "")
            return x

        na, nb = norm(str(a)), norm(str(b))
        if not na or not nb:
            return False
        return na == nb or na in nb or nb in na

    render_mod.render_equation = render_equation
    render_mod.compare_rendered_equations = compare_rendered_equations
    sys.modules["olmocr.bench.katex.render"] = render_mod
    katex_pkg = types.ModuleType("olmocr.bench.katex")
    katex_pkg.render = render_mod
    sys.modules["olmocr.bench.katex"] = katex_pkg


def _bootstrap_olmocr(src: Path) -> None:
    src = src.resolve()
    if not (src / "olmocr" / "bench" / "tests.py").is_file():
        raise FileNotFoundError(f"olmocr bench not found under {src}")
    sp = str(src)
    if sp not in sys.path:
        sys.path.insert(0, sp)
    # Inject before importing olmocr.bench.tests (which imports katex.render)
    _install_katex_stub()


def load_all_tests(tests_dir: Path):
    from olmocr.bench.tests import load_tests

    all_tests = []
    by_file: dict[str, list] = {}
    for jl in sorted(tests_dir.glob("*.jsonl")):
        tests = load_tests(str(jl))
        by_file[jl.name] = tests
        all_tests.extend(tests)
    return all_tests, by_file


def find_md_for_test(candidate_dir: Path, pdf: str, page: int) -> list[Path]:
    md_base = os.path.splitext(pdf)[0]
    # Match the exact pdf basename .md
    pat = re.compile(rf"^{re.escape(os.path.basename(md_base))}(?:_pg\d+_repeat\d+|_full_repeat\d+|)\.md$")
    # also allow path with category prefix flattened
    flat = md_base.replace("/", "__")
    pat_flat = re.compile(rf"^{re.escape(flat)}(?:_pg\d+_repeat\d+|_full_repeat\d+|)\.md$")
    found: list[Path] = []
    for r, _, fs in os.walk(candidate_dir):
        for f in fs:
            if pat.match(f) or pat_flat.match(f):
                found.append(Path(r) / f)
    return found


def score_candidate(
    candidate_dir: Path,
    by_file: dict[str, list],
) -> dict[str, Any]:
    type_scores: dict[str, list[float]] = defaultdict(list)
    file_pass_rates: dict[str, float] = {}
    failures: list[str] = []
    all_scores: list[float] = []
    n_pass = n_total = 0

    for jl_name, tests in by_file.items():
        file_scores: list[float] = []
        for test in tests:
            n_total += 1
            mds = find_md_for_test(candidate_dir, test.pdf, test.page)
            if not mds:
                score = 0.0
                failures.append(f"MISSING_MD {test.id} {test.pdf} pg{test.page}")
            else:
                passes = 0
                expl = ""
                for md in mds:
                    content = md.read_text(encoding="utf-8", errors="replace")
                    # Fairness fix: whitespace-only MD + rapidfuzz.partial_ratio
                    # scores 100 against any query after normalize→" ", inventing
                    # free PRESENT passes for empty parsers (not a real OCR win).
                    if not (content or "").strip() and getattr(test, "type", "") == "present":
                        ok, expl = False, "empty markdown (present requires content)"
                    else:
                        try:
                            ok, expl = test.run(content)
                        except Exception as e:
                            ok, expl = False, str(e)
                    if ok:
                        passes += 1
                score = passes / len(mds)
                if score < 1.0:
                    failures.append(f"FAIL {test.id} type={test.type} score={score:.2f} {expl[:120]}")
            file_scores.append(score)
            all_scores.append(score)
            type_scores[test.type].append(score)
            if score > 0.5:
                n_pass += 1
        file_pass_rates[jl_name] = sum(file_scores) / len(file_scores) if file_scores else 0.0

    # Official overall: average of per-JSONL file scores
    overall = sum(file_pass_rates.values()) / len(file_pass_rates) if file_pass_rates else 0.0
    by_type = {t: (sum(v) / len(v) if v else 0.0) for t, v in sorted(type_scores.items())}
    return {
        "candidate": candidate_dir.name,
        "overall": overall,
        "overall_pct": round(overall * 100, 2),
        "per_jsonl": {k: round(v * 100, 2) for k, v in file_pass_rates.items()},
        "per_type": {k: round(v * 100, 2) for k, v in by_type.items()},
        "n_tests": n_total,
        "n_pass_majority": n_pass,
        "mean_test_score": (sum(all_scores) / len(all_scores)) if all_scores else 0.0,
        "n_failures_logged": len(failures),
        "failures_sample": failures[:80],
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Score olmOCR-Bench candidates (official tests)")
    p.add_argument("--tests-dir", required=True, help="Directory of *.jsonl unit tests")
    p.add_argument(
        "--candidates-root",
        required=True,
        help="Parent dir containing one folder per tool (each with *.md)",
    )
    p.add_argument("--olmocr-src", default=os.environ.get("OLMOCR_SRC", ""), help="Path to allenai/olmocr clone")
    p.add_argument("--out", required=True, help="Write scores JSON here")
    p.add_argument("--only", default="", help="Comma-separated candidate folder names")
    args = p.parse_args(argv)

    src = Path(args.olmocr_src) if args.olmocr_src else None
    if not src or not src.is_dir():
        # default relative to this script's scratch sibling is not known; require flag
        print("ERROR: set --olmocr-src to allenai/olmocr clone root", file=sys.stderr)
        return 2
    _bootstrap_olmocr(src)

    tests_dir = Path(args.tests_dir)
    _, by_file = load_all_tests(tests_dir)
    print(f"Loaded {sum(len(v) for v in by_file.values())} tests from {len(by_file)} jsonl files")

    root = Path(args.candidates_root)
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    results = []
    for cand in sorted(root.iterdir()):
        if not cand.is_dir():
            continue
        if only and cand.name not in only:
            continue
        if cand.name.startswith("."):
            continue
        print(f"Scoring {cand.name} ...")
        res = score_candidate(cand, by_file)
        results.append(res)
        print(f"  overall={res['overall_pct']}% per_jsonl={res['per_jsonl']}")

    payload = {
        "tests_dir": str(tests_dir),
        "candidates_root": str(root),
        "results": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
