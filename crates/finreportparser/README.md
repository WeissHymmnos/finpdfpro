# finreportparser (Rust)

Rust **core / lite** path for FinReportParser: digital PDF text layer → page blocks → markdown + JSON.

Optional OCR/VLM backends remain in the Python package. This crate is CPU-only and CI-friendly.

## Build & test

From the repository root (Cargo workspace):

```bash
cargo test -p finreportparser
cargo build -p finreportparser --release
```

## CLI

```bash
cargo run -p finreportparser -- parse tests/fixtures/sample_digital.pdf --out /tmp/out
# or after install:
# cargo install --path crates/finreportparser
# finreportparser-rs parse report.pdf --out ./output
```

## Library

```rust
use finreportparser::parse_pdf;
let doc = parse_pdf("tests/fixtures/sample_digital.pdf")?;
let md = finreportparser::render_markdown(&doc);
```
