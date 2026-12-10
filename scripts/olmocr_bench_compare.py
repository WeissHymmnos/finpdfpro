"""Compare multiple olmOCR-bench candidate directories and generate summary table.

Usage:
    uv run python scripts/olmocr_bench_compare.py \
        --candidates finreportparser:./candidates/frp,marker:./candidates/marker,pymupdf:./candidates/pymupdf \
        --out docs/bench/competitor_comparison.md
"""

import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Compare multiple benchmark results")
    parser.add_argument("--candidates", type=str, required=True, help="Comma separated list of name:dir")
    parser.add_argument("--out", type=str, required=True, help="Output markdown file path")
    args = parser.parse_args()

    candidates_info = args.candidates.split(",")
    results = {}

    for info in candidates_info:
        if ":" not in info:
            print(f"Invalid format for candidate: {info}. Must be name:dir")
            sys.exit(1)
        name, path = info.split(":", 1)
        # Typically, scoring would have run on each candidate dir and produced a score.json or something similar.
        # This script would aggregate those json files and produce a markdown table.
        # For now, this is a skeleton since actual olmOCR-bench score format depends on how score.py is implemented.
        results[name] = {"path": path, "score_file": Path(path) / "score.json"}

    out_file = Path(args.out)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    md = [
        "# Competitor Benchmark Comparison",
        "",
        "| Tool | overall | tables | multi-column | present_tests |",
        "| --- | --- | --- | --- | --- |",
    ]

    # In a real scenario, this would load the score.json for each candidate and populate the table.
    for name, info in results.items():
        score_file = info["score_file"]
        if score_file.exists():
            import json

            try:
                data = json.loads(score_file.read_text())
                overall = data.get("overall", "N/A")
                tables = data.get("tables", "N/A")
                multi = data.get("multi-column", "N/A")
                present = data.get("present_tests", "N/A")
                md.append(f"| {name} | {overall} | {tables} | {multi} | {present} |")
            except Exception as e:
                md.append(f"| {name} | Error: {e} | - | - | - |")
        else:
            md.append(f"| {name} | Pending score.json | - | - | - |")

    out_file.write_text("\n".join(md) + "\n")
    print(f"Comparison report written to {out_file}")


if __name__ == "__main__":
    main()
