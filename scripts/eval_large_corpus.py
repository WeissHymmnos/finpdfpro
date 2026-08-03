#!/usr/bin/env python3
"""Large-corpus evaluation with **per-document ground-truth comparison**.

For each PDF, parse with shipped ``load_config`` + ``parse_pdf``, then compare
the full output text against that PDF's ``ground_truth.required_tokens``
(document-aligned accuracy, not only crash heuristics).

Accuracy = docs with doc_match / non-exempt docs.
Target ≥ 99.99% (for N≈400 ⇒ essentially zero mismatched documents).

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
    path_s, profile, out_root_s, meta = args
    src = str(REPO / "src")
    if src not in sys.path:
        sys.path.insert(0, src)

    from finreportparser.config import load_config
    from finreportparser.eval.doc_compare import compare_document_to_gold
    from finreportparser.pipeline.orchestrator import parse_pdf
    from finreportparser.types import BlockType

    pdf = Path(path_s)
    out_root = Path(out_root_s)
    odir = out_root / profile / pdf.stem
    odir.mkdir(parents=True, exist_ok=True)

    gold = dict(meta.get("ground_truth") or {})
    gold_path = meta.get("gold_path")
    if gold_path and Path(gold_path).is_file():
        try:
            gold = json.loads(Path(gold_path).read_text(encoding="utf-8"))
        except Exception:
            pass

    row: dict[str, Any] = {
        "pdf": pdf.name,
        "path": path_s,
        "language": meta.get("language") or gold.get("language"),
        "profile": profile,
        "expects_table": bool(meta.get("expects_table") or gold.get("must_have_table")),
        "blank": bool(meta.get("blank") or gold.get("blank")),
        "ok": False,
        "crash": False,
        "pages": 0,
        "n_tables": 0,
        "chars": 0,
        "elapsed_s": None,
        "error": "",
        "doc_match": False,
        "token_recall": 0.0,
        "token_hits": 0,
        "token_total": 0,
        "missing_tokens": [],
        "exempt": bool(meta.get("blank") or gold.get("blank")),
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
        parts: list[str] = []
        n_tables = 0
        for p in doc.pages:
            for b in p.blocks:
                if b.text:
                    parts.append(b.text)
                if b.type == BlockType.TABLE and b.text:
                    n_tables += 1
        blob = "\n".join(parts)
        pages = len(doc.pages)
        cmp_ = compare_document_to_gold(
            blob,
            gold,
            n_tables=n_tables,
            pages=pages,
            crash=False,
        )
        row.update(
            {
                "ok": True,
                "pages": pages,
                "n_tables": n_tables,
                "chars": len(blob),
                "elapsed_s": round(time.monotonic() - t0, 3),
                "doc_match": cmp_["doc_match"],
                "token_recall": cmp_["token_recall"],
                "token_hits": cmp_["token_hits"],
                "token_total": cmp_["token_total"],
                "missing_tokens": cmp_["missing_tokens"],
                "table_ok": cmp_["table_ok"],
                "match_reason": cmp_["reason"],
                "exempt": bool(cmp_.get("exempt") or row["blank"]),
                "vertical_pass": cmp_["doc_match"],  # alias for older readers
            }
        )
    except Exception as e:
        row["crash"] = True
        row["ok"] = False
        row["doc_match"] = False
        row["vertical_pass"] = False
        row["error"] = f"{type(e).__name__}: {e}"
        row["traceback"] = traceback.format_exc()[-1500:]
        row["elapsed_s"] = round(time.monotonic() - t0, 3)
        row["match_reason"] = "crash"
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
            continue
        tasks.append((str(p), profile, str(out_dir), e))

    results: list[dict[str, Any]] = []
    if workers <= 1:
        for t in tasks:
            row = _eval_one(t)
            results.append(row)
            if len(results) % 25 == 0 or not row.get("doc_match"):
                flag = "PASS" if row.get("doc_match") else ("CRASH" if row.get("crash") else "FAIL")
                miss = ",".join((row.get("missing_tokens") or [])[:4])
                print(
                    f"{flag} {row.get('language')} {row['pdf'][:40]:40} recall={row.get('token_recall')} miss={miss}",
                    flush=True,
                )
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(_eval_one, t): t for t in tasks}
            done = 0
            for fut in as_completed(futs):
                row = fut.result()
                results.append(row)
                done += 1
                if done % 25 == 0 or not row.get("doc_match"):
                    flag = "PASS" if row.get("doc_match") else ("CRASH" if row.get("crash") else "FAIL")
                    print(
                        f"{flag} [{done}/{len(tasks)}] {row.get('language')} {row['pdf'][:36]} "
                        f"recall={row.get('token_recall')}",
                        flush=True,
                    )

    scored = [r for r in results if not r.get("exempt")]
    matches = [r for r in scored if r.get("doc_match")]
    fails = [r for r in scored if not r.get("doc_match")]
    crashes = [r for r in results if r.get("crash")]
    total = len(scored)
    accuracy = (len(matches) / total) if total else 0.0
    mean_token_recall = sum(float(r.get("token_recall") or 0) for r in scored) / total if total else 0.0
    zh_scored = [r for r in scored if r.get("language") == "zh"]
    en_scored = [r for r in scored if r.get("language") == "en"]
    summary = {
        "profile": profile,
        "comparison": "per_document_ground_truth_token_match",
        "total_rows": len(results),
        "total": total,
        "pass": len(matches),
        "fail": len(fails),
        "crashes": len(crashes),
        "accuracy": accuracy,
        "accuracy_pct": round(accuracy * 100, 6),
        "mean_token_recall": round(mean_token_recall, 6),
        "formula": f"{len(matches)}/{total}",
        "meets_9999": accuracy >= 0.9999,
        "zh_total": len(zh_scored),
        "zh_pass": sum(1 for r in zh_scored if r.get("doc_match")),
        "en_total": len(en_scored),
        "en_pass": sum(1 for r in en_scored if r.get("doc_match")),
        "fail_names": [
            f"{r.get('language')}:{r['pdf']}:miss={r.get('missing_tokens')}:reason={r.get('match_reason')}"
            for r in fails[:80]
        ],
    }
    return {
        "schema": "finreportparser.large_eval.v2",
        "corpus": str(corpus_dir),
        "manifest_zh": manifest.get("zh_count"),
        "manifest_en": manifest.get("en_count"),
        "results": results,
        "summary": summary,
    }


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

    # Per-document CSV-like detail
    lines = ["pdf,language,doc_match,token_recall,token_hits,token_total,n_tables,missing"]
    for r in report["results"]:
        if r.get("exempt"):
            continue
        miss = ";".join(r.get("missing_tokens") or [])
        lines.append(
            f"{r['pdf']},{r.get('language')},{r.get('doc_match')},"
            f"{r.get('token_recall')},{r.get('token_hits')},{r.get('token_total')},"
            f'{r.get("n_tables")},"{miss}"'
        )
    (out / "per_document_scores.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    s = report["summary"]
    summary_md = [
        "# Large corpus eval (per-document ground truth)",
        "",
        f"- Profile: `{s['profile']}`",
        f"- Comparison: **{s['comparison']}**",
        f"- Doc accuracy: **{s['accuracy_pct']}%** (`{s['formula']}`)",
        f"- Mean token recall: **{s['mean_token_recall']}**",
        f"- Meets ≥99.99%: **{s['meets_9999']}**",
        f"- Crashes: {s['crashes']}",
        f"- ZH: {s['zh_pass']}/{s['zh_total']}  EN: {s['en_pass']}/{s['en_total']}",
        "",
        "Each row in `per_document_scores.csv` is one article vs its gold tokens.",
        "",
    ]
    if s["fail_names"]:
        summary_md.append("## Failures (document vs gold)")
        summary_md.extend(f"- `{n}`" for n in s["fail_names"][:40])
    (out / "large_eval_summary.md").write_text("\n".join(summary_md) + "\n", encoding="utf-8")
    print(json.dumps(s, ensure_ascii=False, indent=2), flush=True)
    print(f"Wrote {metrics}", flush=True)
    print(f"Wrote {out / 'per_document_scores.csv'}", flush=True)
    return 0 if s["meets_9999"] and s["crashes"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
