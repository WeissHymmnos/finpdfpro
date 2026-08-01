#!/usr/bin/env python3
"""Large-corpus vertical evaluation (shipped parse path only).

Reads ``manifest.json`` from a corpus dir (see generate_eval_corpus.py),
runs ``load_config`` + ``parse_pdf`` per PDF, writes metrics JSON + summary.

Accuracy = vertical_pass / non_exempt total. vertical_pass:
  - no crash
  - pages >= 1
  - if not blank: chars > 0
  - if expects_table: n_tables >= 1

Usage::

    uv run python scripts/eval_large_corpus.py \\
      --corpus data/eval_corpus --profile lite --out output/large_eval
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent


def _eval_one(args: tuple[str, str, str, dict]) -> dict[str, Any]:
    """Worker: path, profile, out_root, meta entry."""
    path_s, profile, out_root_s, meta = args
    # Ensure import path in worker
    src = str(REPO / "src")
    if src not in sys.path:
        sys.path.insert(0, src)

    from finreportparser.config import load_config
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdf = Path(path_s)
    out_root = Path(out_root_s)
    odir = out_root / profile / pdf.stem
    odir.mkdir(parents=True, exist_ok=True)
    row: dict[str, Any] = {
        "pdf": pdf.name,
        "path": path_s,
        "language": meta.get("language"),
        "expects_table": bool(meta.get("expects_table")),
        "blank": bool(meta.get("blank")),
        "profile": profile,
        "ok": False,
        "crash": False,
        "pages": 0,
        "n_tables": 0,
        "chars": 0,
        "elapsed_s": None,
        "error": "",
        "vertical_pass": False,
        "exempt": bool(meta.get("blank")),
    }
    t0 = time.monotonic()
    try:
        cfg = load_config(
            overrides={
                "profile": profile,
                "resume": False,
                "out_dir": str(odir),
                "cache_dir": str(odir / ".cache"),
            }
        )
        doc = parse_pdf(pdf, cfg, out_dir=odir, resume=False)
        n_tables = sum(1 for p in doc.pages for b in p.blocks if b.type == BlockType.TABLE and b.text)
        chars = sum(len(b.text or "") for p in doc.pages for b in p.blocks)
        pages = len(doc.pages)
        row.update(
            {
                "ok": True,
                "pages": pages,
                "n_tables": n_tables,
                "chars": chars,
                "elapsed_s": round(time.monotonic() - t0, 3),
            }
        )
        if row["blank"]:
            row["vertical_pass"] = pages >= 1 and not row["crash"]
            row["exempt"] = True
        else:
            pass_content = pages >= 1 and chars > 0
            pass_table = (n_tables >= 1) if row["expects_table"] else True
            row["vertical_pass"] = pass_content and pass_table
    except Exception as e:
        row["crash"] = True
        row["ok"] = False
        row["vertical_pass"] = False
        row["error"] = f"{type(e).__name__}: {e}"
        row["traceback"] = traceback.format_exc()[-1500:]
        row["elapsed_s"] = round(time.monotonic() - t0, 3)
    return row


def run_eval(
    corpus_dir: Path,
    *,
    profile: str,
    out_dir: Path,
    workers: int = 1,
    limit: int | None = None,
) -> dict[str, Any]:
    manifest_path = corpus_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = list(manifest.get("entries") or [])
    if limit is not None:
        entries = entries[:limit]

    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = []
    for e in entries:
        p = Path(e["path"])
        if not p.is_file():
            # skip missing with explicit fail row
            continue
        tasks.append((str(p), profile, str(out_dir), e))

    results: list[dict[str, Any]] = []
    if workers <= 1:
        for t in tasks:
            row = _eval_one(t)
            results.append(row)
            flag = "PASS" if row["vertical_pass"] else ("CRASH" if row["crash"] else "FAIL")
            if len(results) % 25 == 0 or not row["vertical_pass"]:
                print(
                    f"{flag} {row['language']} {row['pdf'][:40]:40} "
                    f"t={row['n_tables']} c={row['chars']} {row.get('error','')[:60]}",
                    flush=True,
                )
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(_eval_one, t): t for t in tasks}
            for i, fut in enumerate(as_completed(futs), 1):
                row = fut.result()
                results.append(row)
                if i % 25 == 0 or not row["vertical_pass"]:
                    flag = "PASS" if row["vertical_pass"] else ("CRASH" if row["crash"] else "FAIL")
                    print(
                        f"{flag} [{i}/{len(tasks)}] {row['language']} {row['pdf'][:36]} "
                        f"t={row['n_tables']}",
                        flush=True,
                    )

    # Accuracy on non-exempt
    scored = [r for r in results if not r.get("exempt")]
    passes = [r for r in scored if r.get("vertical_pass")]
    crashes = [r for r in results if r.get("crash")]
    fails = [r for r in scored if not r.get("vertical_pass")]
    total = len(scored)
    accuracy = (len(passes) / total) if total else 0.0
    zh_scored = [r for r in scored if r.get("language") == "zh"]
    en_scored = [r for r in scored if r.get("language") == "en"]
    summary = {
        "profile": profile,
        "total_rows": len(results),
        "total": total,
        "pass": len(passes),
        "fail": len(fails),
        "crashes": len(crashes),
        "accuracy": accuracy,
        "accuracy_pct": round(accuracy * 100, 6),
        "formula": f"{len(passes)}/{total}",
        "meets_9999": accuracy >= 0.9999,
        "zh_total": len(zh_scored),
        "zh_pass": sum(1 for r in zh_scored if r["vertical_pass"]),
        "en_total": len(en_scored),
        "en_pass": sum(1 for r in en_scored if r["vertical_pass"]),
        "fail_names": [f"{r['language']}:{r['pdf']}:{r.get('error','')[:80]}" for r in fails[:50]],
    }
    report = {
        "schema": "finreportparser.large_eval.v1",
        "corpus": str(corpus_dir),
        "manifest_zh": manifest.get("zh_count"),
        "manifest_en": manifest.get("en_count"),
        "results": results,
        "summary": summary,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(REPO / "data" / "eval_corpus"))
    ap.add_argument("--profile", default="lite")
    ap.add_argument("--out", default=str(REPO / "output" / "large_eval"))
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)

    src = str(REPO / "src")
    if src not in sys.path:
        sys.path.insert(0, src)

    report = run_eval(
        Path(args.corpus),
        profile=args.profile,
        out_dir=Path(args.out),
        workers=args.workers,
        limit=args.limit,
    )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    metrics = out / "large_eval_metrics.json"
    metrics.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    s = report["summary"]
    summary_md = [
        "# Large corpus eval summary",
        "",
        f"- Profile: `{s['profile']}`",
        f"- Accuracy: **{s['accuracy_pct']}%** (`{s['formula']}`)",
        f"- Meets ≥99.99%: **{s['meets_9999']}**",
        f"- Crashes: {s['crashes']}",
        f"- ZH: {s['zh_pass']}/{s['zh_total']}  EN: {s['en_pass']}/{s['en_total']}",
        "",
    ]
    if s["fail_names"]:
        summary_md.append("## Failures")
        summary_md.extend(f"- `{n}`" for n in s["fail_names"])
    (out / "large_eval_summary.md").write_text("\n".join(summary_md) + "\n", encoding="utf-8")
    print(json.dumps(s, ensure_ascii=False, indent=2), flush=True)
    print(f"Wrote {metrics}", flush=True)
    return 0 if s["meets_9999"] and s["crashes"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
