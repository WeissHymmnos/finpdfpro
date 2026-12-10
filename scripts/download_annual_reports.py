#!/usr/bin/env python3
"""Download annual-report PDFs from cninfo (巨潮资讯网) public API.

Targets 5 listed-company annual reports across different sectors.
Primary: cninfo announcement query API (http://www.cninfo.com.cn/new/announcement/query).
Fallback: if API fails (rate limit, auth, network), print clear manual placement
instructions and exit 0.

Usage:
    uv run python scripts/download_annual_reports.py            # real download
    uv run python scripts/download_annual_reports.py --dry-run  # list targets only
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from typing import Any

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "annual"
LIST_FILE = DATA_DIR / "pdf-list.txt"

CNINFO_QUERY_URL = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
CNINFO_STATIC_BASE = "http://static.cninfo.com.cn/"

MAX_PDFS = 5
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
REQUEST_TIMEOUT = 30.0
DOWNLOAD_TIMEOUT = 120.0

TARGETS: list[dict[str, str]] = [
    {"name": "平安银行", "code": "000001", "plate": "szse", "orgId": "gssz0000001"},
    {"name": "贵州茅台", "code": "600519", "plate": "sse", "orgId": "gssh0600519"},
    {"name": "比亚迪", "code": "002594", "plate": "szse", "orgId": "gssz0002594"},
    {"name": "中国平安", "code": "601318", "plate": "sse", "orgId": "gssh0601318"},
    {"name": "万科A", "code": "000002", "plate": "szse", "orgId": "gssz0000002"},
]


def _headers() -> dict[str, str]:
    return {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": "http://www.cninfo.com.cn/new/commonUrl?url=disclosure/list/notice",
        "Content-Type": "application/x-www-form-urlencoded",
    }


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def query_annual_reports(
    client: httpx.Client,
    target: dict[str, str],
) -> list[dict[str, Any]]:
    column = "szse" if target["plate"] == "szse" else "sse"
    base_params = {
        "pageNum": "1",
        "pageSize": "30",
        "column": column,
        "tabName": "fulltext",
        "plate": target["plate"],
        "secid": "",
        "category": "category_ndbg_szsh",
        "trade": "",
        "seDate": "2022-01-01~2024-12-31",
        "sortName": "",
        "sortType": "",
        "isHLtitle": "true",
    }

    stock_params = {**base_params, "stock": f"{target['code']},{target['orgId']}", "searchkey": ""}
    resp = client.post(CNINFO_QUERY_URL, data=stock_params, headers=_headers(), timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    announcements = data.get("announcements") or []

    if not announcements:
        searchkey_params = {**base_params, "stock": "", "searchkey": target["name"]}
        resp = client.post(CNINFO_QUERY_URL, data=searchkey_params, headers=_headers(), timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        announcements = data.get("announcements") or []

    annual_reports = [
        ann
        for ann in announcements
        if "年度报告" in _strip_html(ann.get("announcementTitle", ""))
        and "摘要" not in _strip_html(ann.get("announcementTitle", ""))
        and "英文" not in _strip_html(ann.get("announcementTitle", ""))
        and "已取消" not in _strip_html(ann.get("announcementTitle", ""))
    ]
    for ann in annual_reports:
        ann["announcementTitle"] = _strip_html(ann.get("announcementTitle", ""))
    return annual_reports


def download_pdf(
    client: httpx.Client,
    url: str,
    dest: Path,
) -> tuple[bool, str]:
    try:
        with client.stream("GET", url, headers=_headers(), timeout=DOWNLOAD_TIMEOUT) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("content-length")
            if content_length and int(content_length) > MAX_FILE_SIZE_BYTES:
                return False, f"File too large: {int(content_length) / 1024 / 1024:.1f} MB > 50 MB limit"

            total = 0
            with open(dest, "wb") as f:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > MAX_FILE_SIZE_BYTES:
                        f.close()
                        dest.unlink(missing_ok=True)
                        return False, f"File too large during download: {total / 1024 / 1024:.1f} MB > 50 MB limit"
                    f.write(chunk)
            return True, f"Downloaded {total / 1024 / 1024:.1f} MB"
    except Exception as exc:
        dest.unlink(missing_ok=True)
        return False, f"{type(exc).__name__}: {exc}"


def validate_pdf(path: Path) -> tuple[bool, str]:
    try:
        import pymupdf as fitz

        doc = fitz.open(str(path))
        pages = doc.page_count
        doc.close()
        if pages > 0:
            return True, f"Valid PDF: {pages} pages"
        return False, "PDF has 0 pages"
    except ImportError:
        return True, "pymupdf not available, skipping validation"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def safe_filename(title: str, code: str) -> str:
    safe = title.replace("/", "_").replace("\\", "_").replace(":", "_")
    safe = safe.replace("*", "_").replace("?", "_").replace('"', "_")
    safe = safe.replace("<", "_").replace(">", "_").replace("|", "_")
    safe = safe.replace(" ", "_")
    return f"{code}_{safe}.pdf"


def run_dry_run() -> int:
    print("=" * 72)
    print("Annual Report Download — DRY RUN")
    print("=" * 72)
    print()
    print(f"Target companies: {len(TARGETS)}")
    print(f"Output directory: {DATA_DIR}")
    print(f"Max PDFs: {MAX_PDFS}")
    print(f"Max file size: {MAX_FILE_SIZE_BYTES / 1024 / 1024:.0f} MB")
    print()
    print("-" * 72)
    for i, t in enumerate(TARGETS, 1):
        print(f"  {i}. {t['name']} ({t['code']}) — plate: {t['plate']}")
    print("-" * 72)
    print()
    print("No files downloaded (--dry-run mode).")
    return 0


def run_download() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if httpx is None:
        print("[ERROR] httpx not available. Install with: uv sync")
        print_fallback_instructions()
        return 0

    downloaded_files: list[str] = []
    failed_targets: list[dict[str, str]] = []
    api_errors: list[str] = []

    try:
        with httpx.Client(http2=False, follow_redirects=True, trust_env=False) as client:
            for target in TARGETS:
                if len(downloaded_files) >= MAX_PDFS:
                    break

                name = target["name"]
                code = target["code"]
                print(f"\n[{len(downloaded_files) + 1}/{MAX_PDFS}] Querying: {name} ({code})")

                try:
                    reports = query_annual_reports(client, target)
                except Exception as exc:
                    msg = f"{type(exc).__name__}: {exc}"
                    print(f"  API ERROR: {msg}")
                    api_errors.append(f"{name} ({code}): {msg}")
                    failed_targets.append({"name": name, "code": code, "error": msg})
                    continue

                if not reports:
                    print(f"  No annual reports found for {name} ({code})")
                    failed_targets.append({"name": name, "code": code, "error": "No annual reports found"})
                    continue

                report = reports[0]
                title = report.get("announcementTitle", f"{name}_年度报告")
                adjunct_url = report.get("adjunctUrl", "")

                if not adjunct_url:
                    print(f"  No PDF URL for: {title}")
                    failed_targets.append({"name": name, "code": code, "error": "No adjunctUrl in API response"})
                    continue

                pdf_url = f"{CNINFO_STATIC_BASE}{adjunct_url}"
                filename = safe_filename(title, code)
                dest = DATA_DIR / filename

                print(f"  Title: {title}")
                print(f"  URL: {pdf_url}")
                print(f"  Saving to: {dest}")

                success, msg = download_pdf(client, pdf_url, dest)
                if success:
                    print(f"  ✓ {msg}")
                    v_ok, v_msg = validate_pdf(dest)
                    if v_ok:
                        print(f"  ✓ {v_msg}")
                        downloaded_files.append(filename)
                    else:
                        print(f"  ✗ Validation failed: {v_msg}")
                        dest.unlink(missing_ok=True)
                        failed_targets.append({"name": name, "code": code, "error": f"Validation: {v_msg}"})
                else:
                    print(f"  ✗ Download failed: {msg}")
                    failed_targets.append({"name": name, "code": code, "error": msg})

                time.sleep(1.0)

    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        print(f"\n[FATAL] Unexpected error: {msg}")
        api_errors.append(msg)

    list_content = "\n".join(downloaded_files)
    LIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    LIST_FILE.write_text(list_content + ("\n" if list_content else ""), encoding="utf-8")

    print("\n" + "=" * 72)
    print("Download Summary")
    print("=" * 72)
    print(f"  Downloaded: {len(downloaded_files)} / {MAX_PDFS}")
    print(f"  Failed:     {len(failed_targets)}")
    print(f"  API errors: {len(api_errors)}")
    print(f"  List file:  {LIST_FILE}")
    if downloaded_files:
        print("  Files:")
        for f in downloaded_files:
            print(f"    - {f}")
    if failed_targets:
        print("  Failures:")
        for ft in failed_targets:
            print(f"    - {ft['name']} ({ft['code']}): {ft['error']}")
    print("=" * 72)

    if not downloaded_files:
        print_fallback_instructions()
        return 0

    return 0


def print_fallback_instructions() -> None:
    print("\n" + "=" * 72)
    print("FALLBACK: Manual PDF Placement Instructions")
    print("=" * 72)
    print()
    print("The cninfo API download did not succeed. To manually place PDFs:")
    print()
    print(f"1. Create the directory: {DATA_DIR}")
    print(f"2. Download annual report PDFs from http://www.cninfo.com.cn/")
    print("   Search for these companies and download their latest 年度报告:")
    print()
    for i, t in enumerate(TARGETS, 1):
        print(f"   {i}. {t['name']} (stock code: {t['code']})")
    print()
    print("3. Place the PDF files in the directory above.")
    print("4. Create a pdf-list.txt file listing each PDF filename (one per line):")
    print(f"   {LIST_FILE}")
    print()
    print("Example pdf-list.txt content:")
    for t in TARGETS:
        print(f"   {t['code']}_{t['name']}_年度报告.pdf")
    print()
    print("5. Verify with pymupdf:")
    print("   uv run python -c \"import pymupdf; doc=pymupdf.open('data/annual/<file>.pdf'); print(doc.page_count)\"")
    print()
    print("The script exits 0 — manual placement is an accepted fallback.")
    print("=" * 72)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download annual-report PDFs from cninfo public API.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List target companies without downloading",
    )
    args = parser.parse_args()

    if args.dry_run:
        return run_dry_run()
    return run_download()


if __name__ == "__main__":
    sys.exit(main())
