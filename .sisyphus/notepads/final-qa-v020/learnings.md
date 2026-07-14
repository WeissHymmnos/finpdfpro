
## F3 Real Manual QA 2026-07-14T18:55:55+08:00
- pytest: 400 passed, 1 skipped with FLAGS_enable_pir_api=0
- kb_real fast: 100% success; tables=0 expected in fast
- kb_real balanced + FLAGS_enable_pir_api=0: tables=27, success 100%
- annual fast max-pages=5: parse success 100%; GT value match low on smoke pages
- doctor OK with 2 INFO warnings; ruff clean; tag v0.2.0 present; max_quality count=0
- edge parse_pdf on annual first 3 pages: EDGE_OK, metrics often 0 on front matter
