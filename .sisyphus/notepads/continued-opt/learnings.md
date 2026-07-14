- When normalizing markdown table headers for comparison, it's safer to remove all pipes rather than just stripping them from the ends, as trailing empty columns can leave pipes in the middle after stripping whitespace.

## T24: Balanced Mode Benchmark on Real KB PDFs (2026-07-12)

### Balanced vs Fast Comparison (10 real KB PDFs, paddle missing)

| Metric             | Fast (T22) | Balanced (T24) | Delta   |
|--------------------|------------|----------------|---------|
| Success rate       | 100.0%     | 100.0%         | 0       |
| Total elapsed      | 4.428 s    | 4.622 s        | +4.4%   |
| Mean sec/page      | 0.0492     | 0.0514         | +4.5%   |
| Total metrics      | 25         | 25             | 0       |
| Total table blocks | 0          | 0              | 0       |
| Total text blocks  | 2829       | 2829           | 0       |
| Total text chars   | 81984      | 83594          | +2.0%   |

### Key Learnings

1. **Balanced mode degrades gracefully without PaddlePaddle**: 100% success
   rate, no exceptions. OCR and table structure extraction are skipped with
   log messages ("PaddleOCR not available, skipping OCR" / "paddle not
   available, skipping structure extraction"). The pipeline falls through
   to PyMuPDF text extraction.

2. **Balanced overhead vs fast is ~4.4%** when paddle is missing. This
   overhead comes from OCR-candidacy probing (garbled-text detection,
   image detection) that ultimately no-ops. Acceptable for production.

3. **Balanced recovers +1610 text chars (+2.0%)** over fast on 4 PDFs
   (国泰君安, 海通证券, 申万宏源, 中信期货). This is NOT OCR recovery
   (paddle absent) — it's PyMuPDF-level fallback: balanced mode's
   garbled-text detection triggers alternate extraction paths in PyMuPDF
   that fast mode skips.

4. **Chart detection runs in balanced mode independent of paddle**: 35
   chart blocks detected across 4 PDFs (PDF 3: 5, PDF 4: 8, PDF 9: 19,
   PDF 10: 3). Fast mode aggregate does not report these.

5. **Metrics are text-layer only**: balanced mode does not change metric
   extraction (25 → 25). Metric extraction operates on the text layer,
   not on OCR output or table structure.

6. **Tables remain 0 without paddle**: table structure extraction requires
   PaddlePaddle (PP-StructureV3). This is the expected graceful degradation
   documented in T0. Installing paddle is the only way to get tables > 0.

7. **max_quality mode has a script bug**: `benchmark_kb_real.py` argparse
   accepts `max_quality` (underscore) but `Config.mode` Literal expects
   `max-quality` (hyphen). This causes a pydantic ValidationError. The
   script's `--mode` choices should use `max-quality` to match the config.
   Not fixed here (no src changes, evidence only). Even if fixed,
   max_quality without paddle would produce identical results to balanced.

8. **PDF #8 (招商证券) is the persistent timing outlier**: 0.5988 s/page
   in balanced (0.6052 in fast). This PDF has complex layout/image content
   that slows PyMuPDF rendering. Not a regression — consistent across
   all modes.

### Conclusion

Balanced mode is production-safe without paddle. The 4.4% overhead is
acceptable. Installing PaddlePaddle would unlock table extraction (the
primary value-add of balanced mode) but is not required for the pipeline
to run. The graceful degradation pattern (skip OCR, skip tables, fall
through to PyMuPDF) is well-designed and should be preserved.
