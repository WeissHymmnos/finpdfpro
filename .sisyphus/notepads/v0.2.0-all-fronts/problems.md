# problems

## 2026-07-14 Wave 1 blocked by Gemini quota
- Subagents (Sisyphus-Junior categories quick/deep/unspecified-high) all route to Gemini and fail with:
  `Quota protection: All 1 account(s) are over 90% usage for gemini. Quota resets in ~4h.`
- Wave 0 fully completed and committed before the outage.
- Wave 1 has **uncommitted partial work** in the working tree (metrics, paddle_vl, smolvlm, ruff style, annual harness).
- T1.4 (sidecar mock tests) **is committed**: `1dbf7b6`.
- Salvage commit could not be delegated (same quota). Manual resume needed after quota reset or with non-Gemini routing.

### Uncommitted salvage checklist
1. Fix 2x E501 in `paddle_vl.py` / `smolvlm.py`
2. Delete stray `test_heuristic.py`
3. Commit logical groups (metrics / paddle_vl / smolvlm / ruff / markers / annual harness)
4. Run annual bench smoke: `uv run python scripts/benchmark_annual.py --mode fast --max-pages 10`
5. Mark T1.1–T1.7 in plan after verification

