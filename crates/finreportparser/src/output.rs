//! Markdown and JSON emitters.

use crate::types::{BlockType, DocumentResult};
use chrono::Utc;

pub fn render_markdown(doc: &DocumentResult) -> String {
    let mut parts = Vec::new();
    parts.push(build_frontmatter(doc));
    for page in &doc.pages {
        parts.push(format!("<!-- page: {} -->\n\n", page.page_num));
        for block in &page.blocks {
            let Some(text) = block.text.as_deref() else {
                continue;
            };
            if text.trim().is_empty() {
                continue;
            }
            match block.block_type {
                BlockType::Header | BlockType::Footer => continue,
                BlockType::Table => {
                    parts.push(text.trim().to_string());
                    parts.push("\n\n".into());
                }
                BlockType::Formula => {
                    parts.push(format!("$$\n{}\n$$\n\n", text.trim()));
                }
                _ => {
                    parts.push(text.trim().to_string());
                    parts.push("\n\n".into());
                }
            }
        }
    }
    let mut content = parts.join("");
    content = content.trim_end().to_string();
    if !content.is_empty() {
        content.push('\n');
    }
    content
}

fn build_frontmatter(doc: &DocumentResult) -> String {
    let created = doc
        .metadata
        .created_at
        .clone()
        .unwrap_or_else(|| Utc::now().to_rfc3339());
    let mut map = serde_yaml::Mapping::new();
    if let Some(ref t) = doc.metadata.title {
        map.insert(
            serde_yaml::Value::String("title".into()),
            serde_yaml::Value::String(t.clone()),
        );
    }
    map.insert(
        serde_yaml::Value::String("source".into()),
        serde_yaml::Value::String(doc.metadata.source.clone()),
    );
    map.insert(
        serde_yaml::Value::String("mode".into()),
        serde_yaml::Value::String(doc.metadata.mode.clone()),
    );
    map.insert(
        serde_yaml::Value::String("created_at".into()),
        serde_yaml::Value::String(created),
    );
    map.insert(
        serde_yaml::Value::String("engine".into()),
        serde_yaml::Value::String(doc.engine.clone()),
    );
    let yaml = serde_yaml::to_string(&serde_yaml::Value::Mapping(map)).unwrap_or_default();
    format!("---\n{yaml}---\n")
}

pub fn render_json(doc: &DocumentResult) -> crate::error::Result<String> {
    Ok(serde_json::to_string_pretty(doc)?)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::{DocumentMetadata, PageBlock, PageResult};

    #[test]
    fn markdown_has_page_marker() {
        let doc = DocumentResult {
            metadata: DocumentMetadata {
                title: Some("t".into()),
                source: "s.pdf".into(),
                mode: "lite".into(),
                created_at: Some("2026-01-01T00:00:00Z".into()),
            },
            pages: vec![PageResult {
                page_num: 1,
                blocks: vec![PageBlock {
                    block_type: BlockType::Text,
                    text: Some("hello 归母净利润".into()),
                    metadata: None,
                }],
            }],
            engine: "rust-lite".into(),
        };
        let md = render_markdown(&doc);
        assert!(md.contains("<!-- page: 1 -->"));
        assert!(md.contains("归母净利润"));
        assert!(md.contains("---"));
    }
}
