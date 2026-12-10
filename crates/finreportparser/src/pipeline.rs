//! Lite parse pipeline: PDF → blocks → repair → document.

use std::path::Path;

use chrono::Utc;

use crate::error::{Error, Result};
use crate::extract::{extract_pdf_text_pages, pages_from_page_texts};
use crate::output::{render_json, render_markdown};
use crate::table_repair::repair_page_tables;
use crate::types::{DocumentMetadata, DocumentResult};

/// Parse a digital PDF into a structured document (Rust lite path).
pub fn parse_pdf(path: impl AsRef<Path>) -> Result<DocumentResult> {
    let path = path.as_ref();
    if !path.is_file() {
        return Err(Error::Arg(format!("file not found: {}", path.display())));
    }
    let path_str = path
        .to_str()
        .ok_or_else(|| Error::Arg("path is not valid UTF-8".into()))?;
    let page_texts = extract_pdf_text_pages(path_str)?;
    let mut pages = pages_from_page_texts(&page_texts);
    if pages.is_empty() {
        // still emit one empty page so callers see structure
        pages.push(crate::types::PageResult {
            page_num: 1,
            blocks: vec![],
        });
    }
    for page in &mut pages {
        repair_page_tables(&mut page.blocks);
    }
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .map(|s| s.to_string());
    Ok(DocumentResult {
        metadata: DocumentMetadata {
            title: stem,
            source: path.display().to_string(),
            mode: "lite".into(),
            created_at: Some(Utc::now().to_rfc3339()),
        },
        pages,
        engine: "rust-lite".into(),
    })
}

/// Parse and write markdown + JSON next to `out_dir / {stem}/`.
pub fn parse_pdf_to_files(
    path: impl AsRef<Path>,
    out_dir: impl AsRef<Path>,
) -> Result<(std::path::PathBuf, std::path::PathBuf)> {
    let path = path.as_ref();
    let doc = parse_pdf(path)?;
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("output");
    let dir = out_dir.as_ref().join(stem);
    std::fs::create_dir_all(&dir)?;
    let md_path = dir.join(format!("{stem}.md"));
    let json_path = dir.join(format!("{stem}.json"));
    std::fs::write(&md_path, render_markdown(&doc))?;
    std::fs::write(&json_path, render_json(&doc)?)?;
    Ok((md_path, json_path))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::BlockType;
    use std::path::PathBuf;

    fn fixture_digital() -> PathBuf {
        // workspace-relative when run from crate or repo root
        let candidates = [
            PathBuf::from("tests/fixtures/sample_digital.pdf"),
            PathBuf::from("../../tests/fixtures/sample_digital.pdf"),
            PathBuf::from("../../../tests/fixtures/sample_digital.pdf"),
        ];
        for c in candidates {
            if c.is_file() {
                return c;
            }
        }
        // CARGO_MANIFEST_DIR
        let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let p = manifest
            .join("../../tests/fixtures/sample_digital.pdf")
            .canonicalize()
            .unwrap_or_else(|_| manifest.join("../../tests/fixtures/sample_digital.pdf"));
        p
    }

    #[test]
    fn parse_sample_digital_has_content() {
        let pdf = fixture_digital();
        assert!(pdf.is_file(), "fixture missing: {}", pdf.display());
        let doc = parse_pdf(&pdf).expect("parse");
        assert!(!doc.pages.is_empty());
        let chars: usize = doc
            .pages
            .iter()
            .flat_map(|p| p.blocks.iter())
            .filter_map(|b| b.text.as_ref())
            .map(|t| t.chars().count())
            .sum();
        assert!(chars > 0, "expected non-empty text/table content");
        let has_text_or_table = doc.pages.iter().flat_map(|p| p.blocks.iter()).any(|b| {
            matches!(b.block_type, BlockType::Text | BlockType::Table)
                && b.text.as_ref().is_some_and(|t| !t.trim().is_empty())
        });
        assert!(has_text_or_table);
        let md = render_markdown(&doc);
        assert!(md.contains("<!-- page:"), "markdown page markers");
        assert!(
            md.contains("归母净利润") || md.contains("营业收入") || md.contains("亿元"),
            "expected financial keywords from fixture: {md}"
        );
    }

    #[test]
    fn parse_multipage_fixture_preserves_pages() {
        let candidates = [
            PathBuf::from("tests/fixtures/broker/broker_02.pdf"),
            PathBuf::from("../../tests/fixtures/broker/broker_02.pdf"),
            PathBuf::from("../../../tests/fixtures/broker/broker_02.pdf"),
        ];
        let pdf = candidates
            .into_iter()
            .find(|p| p.is_file())
            .expect("broker_02 fixture missing");
        let doc = parse_pdf(&pdf).expect("parse");
        assert_eq!(doc.pages.len(), 3, "page boundaries must be preserved");
        assert_eq!(
            doc.pages.iter().map(|p| p.page_num).collect::<Vec<_>>(),
            vec![1, 2, 3]
        );
        let md = render_markdown(&doc);
        assert_eq!(md.matches("<!-- page:").count(), 3);
    }

    #[test]
    fn write_outputs() {
        let pdf = fixture_digital();
        let tmp = tempfile::tempdir().unwrap();
        let (md, js) = parse_pdf_to_files(&pdf, tmp.path()).expect("write");
        assert!(md.is_file());
        assert!(js.is_file());
        let md_text = std::fs::read_to_string(&md).unwrap();
        assert!(md_text.contains("<!-- page:"));
        let json_text = std::fs::read_to_string(&js).unwrap();
        assert!(json_text.contains("rust-lite"));
        assert!(json_text.contains("pages"));
    }
}
