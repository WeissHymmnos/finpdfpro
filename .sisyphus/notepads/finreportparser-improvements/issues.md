# issues.md

## Task 15: Broker Pipeline Integration Tests

### Issue: Shared cache_dir page leakage
- **Problem**: Setting `config.cache_dir` to a shared directory causes `load_all_page_results()` 
  to return pages from all previously parsed PDFs, not just the current one.
- **Impact**: Page count mismatch (broker_02: expected 3, got 4)
- **Root cause**: `PageCacheStore._iter_cache_files()` globs all `*.json` in the cache dir 
  regardless of which PDF produced them. Cache keys include pdf_hash but the load function 
  doesn't filter by it.
- **Workaround**: Use `cache_dir=None` so each PDF gets `out_dir/{stem}/.cache/` (per-PDF)
- **Potential fix for production**: `load_all_page_results()` could accept a pdf_hash filter, 
  or the cache store could use per-PDF subdirectories even when cache_dir is set.
