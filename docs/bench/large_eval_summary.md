# Large corpus eval (per-document ground truth)

- Profile: `lite`
- Comparison: **per_document_ground_truth_token_match**
- Each PDF has a sidecar `.gold.json` (`required_tokens`, `must_have_table`)
- Parse output text is compared **document-by-document** (not crash-only)
- Doc accuracy: **100%** (`407/407` non-exempt; 1 blank fixture exempt)
- Mean token recall: **1.0**
- ZH: 206/206 · EN: 201/201
- Crashes: 0
- Meets ≥99.99%: **True**

Corpus: 200 Chinese + 200 English synthetic digital financial PDFs, plus repo fixtures
(`sample_digital`, `sample_english`, `sample_blank`, `broker_01`…`broker_05`).

Evidence files (local scratch run): `large_eval_metrics.json`, `per_document_scores.csv`.

## How accuracy is defined

```
doc_match ⇔ no crash ∧ pages≥1 ∧ all required_tokens found in output
           ∧ (must_have_table ⇒ ≥1 table block)
accuracy = #{doc_match} / #{non-exempt docs}
```

Token match uses whitespace-normalized containment so table GFM and prose both count.
