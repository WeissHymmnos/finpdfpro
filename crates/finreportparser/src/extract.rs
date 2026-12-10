//! Digital PDF text-layer extraction and page splitting.

use crate::error::{Error, Result};
use crate::types::{BlockType, PageBlock, PageResult};

/// Extract raw text from a PDF path (all pages concatenated with form-feed separators when possible).
pub fn extract_pdf_text(path: &str) -> Result<String> {
    pdf_extract::extract_text(path).map_err(|e| Error::Pdf(e.to_string()))
}

/// Extract text page-by-page. Unlike `extract_text`, this preserves page
/// boundaries even when the extractor does not emit form-feed separators.
pub fn extract_pdf_text_pages(path: &str) -> Result<Vec<String>> {
    let pages = pdf_extract::extract_text_by_pages(path).map_err(|e| Error::Pdf(e.to_string()))?;
    Ok(pages)
}

/// Split extracted text into pages.
///
/// `pdf-extract` does not always insert page breaks; we try form-feed first, then
/// keep a single page if no separators are found.
pub fn split_pages(full_text: &str) -> Vec<String> {
    if full_text.contains('\u{0c}') {
        return full_text
            .split('\u{0c}')
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .collect();
    }
    // Some extractors use "\n\n\n" between pages; prefer non-empty single page fallback.
    let trimmed = full_text.trim();
    if trimmed.is_empty() {
        vec![]
    } else {
        vec![trimmed.to_string()]
    }
}

/// Detect pipe-style table regions and remaining prose as text blocks.
pub fn page_text_to_blocks(page_text: &str) -> Vec<PageBlock> {
    let mut blocks = Vec::new();
    let mut prose: Vec<String> = Vec::new();
    let mut table_lines: Vec<String> = Vec::new();

    let flush_prose = |prose: &mut Vec<String>, blocks: &mut Vec<PageBlock>| {
        let t = prose.join("\n").trim().to_string();
        prose.clear();
        if !t.is_empty() {
            blocks.push(PageBlock {
                block_type: BlockType::Text,
                text: Some(t),
                metadata: None,
            });
        }
    };

    let flush_table = |table_lines: &mut Vec<String>, blocks: &mut Vec<PageBlock>| {
        if table_lines.len() < 2 {
            // not enough for a table — fold into prose
            return;
        }
        let gfm = lines_to_gfm(table_lines);
        table_lines.clear();
        if !gfm.is_empty() {
            blocks.push(PageBlock {
                block_type: BlockType::Table,
                text: Some(gfm),
                metadata: Some(serde_json::json!({"table_source": "text_layer"})),
            });
        }
    };

    for line in page_text.lines() {
        let trimmed = line.trim();
        if looks_like_table_line(trimmed) {
            if !prose.is_empty() {
                flush_prose(&mut prose, &mut blocks);
            }
            table_lines.push(trimmed.to_string());
        } else if trimmed.is_empty() {
            // Blank lines inside a table region are common in text-layer extract;
            // do not flush a partial table on whitespace alone.
            if table_lines.is_empty() && !prose.is_empty() {
                flush_prose(&mut prose, &mut blocks);
            }
        } else {
            if table_lines.len() >= 2 {
                flush_table(&mut table_lines, &mut blocks);
            } else if !table_lines.is_empty() {
                // orphan table-ish lines → prose
                prose.extend(table_lines.drain(..));
            }
            prose.push(trimmed.to_string());
        }
    }
    if table_lines.len() >= 2 {
        flush_table(&mut table_lines, &mut blocks);
    } else if !table_lines.is_empty() {
        prose.extend(table_lines.drain(..));
    }
    flush_prose(&mut prose, &mut blocks);
    blocks
}

fn looks_like_table_line(line: &str) -> bool {
    if line.is_empty() {
        return false;
    }
    // pipe-separated cells (at least one pipe) or markdown separator
    if line.contains('|') {
        return true;
    }
    // spaced multi-column heuristic: many numbers separated by 2+ spaces
    let parts: Vec<&str> = line.split_whitespace().collect();
    if parts.len() >= 3 {
        let numeric = parts
            .iter()
            .filter(|p| p.chars().any(|c| c.is_ascii_digit()))
            .count();
        if numeric >= 2 && parts.len() >= 3 {
            // still prefer explicit pipes; only treat as table if line looks tabular
            return line.matches("  ").count() >= 2;
        }
    }
    false
}

/// Convert pipe or whitespace table lines into GFM.
pub fn lines_to_gfm(lines: &[String]) -> String {
    let mut rows: Vec<Vec<String>> = Vec::new();
    for line in lines {
        let cells = if line.contains('|') {
            split_pipe_row(line)
        } else {
            line.split_whitespace()
                .map(|s| s.to_string())
                .collect::<Vec<_>>()
        };
        if cells.is_empty() {
            continue;
        }
        // skip pure separator rows for now; re-add later
        if cells.iter().all(|c| is_sep_cell(c)) {
            continue;
        }
        rows.push(cells);
    }
    if rows.len() < 2 {
        return String::new();
    }
    let n = rows.iter().map(|r| r.len()).max().unwrap_or(0);
    if n < 2 {
        return String::new();
    }
    for r in &mut rows {
        while r.len() < n {
            r.push(String::new());
        }
        if r.len() > n {
            let head: Vec<String> = r[..n - 1].to_vec();
            let tail = r[n - 1..].join(" ");
            *r = head;
            r.push(tail);
        }
    }
    rows_to_gfm(&rows)
}

pub fn split_pipe_row(line: &str) -> Vec<String> {
    let mut s = line.trim();
    if s.starts_with('|') {
        s = &s[1..];
    }
    if s.ends_with('|') {
        s = &s[..s.len() - 1];
    }
    s.split('|').map(|c| c.trim().to_string()).collect()
}

fn is_sep_cell(c: &str) -> bool {
    let t = c.trim();
    if t.is_empty() {
        return false;
    }
    t.chars().all(|ch| ch == '-' || ch == ':' || ch == ' ')
}

pub fn rows_to_gfm(rows: &[Vec<String>]) -> String {
    if rows.is_empty() {
        return String::new();
    }
    let n = rows.iter().map(|r| r.len()).max().unwrap_or(0);
    if n == 0 {
        return String::new();
    }
    let mut out = String::new();
    for (i, row) in rows.iter().enumerate() {
        let mut cells = row.clone();
        while cells.len() < n {
            cells.push(String::new());
        }
        out.push('|');
        for c in &cells {
            out.push(' ');
            out.push_str(c);
            out.push_str(" |");
        }
        out.push('\n');
        if i == 0 {
            out.push('|');
            for _ in 0..n {
                out.push_str(" --- |");
            }
            out.push('\n');
        }
    }
    out
}

pub fn pages_from_text(full_text: &str) -> Vec<PageResult> {
    split_pages(full_text)
        .into_iter()
        .enumerate()
        .map(|(i, text)| PageResult {
            page_num: (i + 1) as u32,
            blocks: page_text_to_blocks(&text),
        })
        .collect()
}

/// Build page results from already page-split text (preferred path).
pub fn pages_from_page_texts(page_texts: &[String]) -> Vec<PageResult> {
    page_texts
        .iter()
        .enumerate()
        .map(|(i, text)| PageResult {
            page_num: (i + 1) as u32,
            blocks: page_text_to_blocks(text),
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pipe_table_detection() {
        let page = "前言段落\n财务指标 | 2024年 | 2025年\n营业收入 | 80.0亿元 | 100.0亿元\n归母净利润 | 10.0亿元 | 12.3亿元\n结尾";
        let blocks = page_text_to_blocks(page);
        assert!(blocks.iter().any(|b| b.block_type == BlockType::Table));
        assert!(blocks.iter().any(|b| b.block_type == BlockType::Text));
        let table = blocks
            .iter()
            .find(|b| b.block_type == BlockType::Table)
            .unwrap();
        let gfm = table.text.as_deref().unwrap();
        assert!(gfm.contains("财务指标"));
        assert!(gfm.contains("---"));
        assert!(gfm.contains("归母净利润"));
    }

    #[test]
    fn pipe_table_with_blank_lines_between_rows() {
        let page = "财务指标 | 2024年 | 2025年\n\n营业收入 | 80.0亿元 | 100.0亿元\n\n归母净利润 | 10.0亿元 | 12.3亿元\n";
        let blocks = page_text_to_blocks(page);
        assert!(
            blocks.iter().any(|b| b.block_type == BlockType::Table),
            "expected table despite blank lines: {:?}",
            blocks
        );
    }

    #[test]
    fn split_pipe_row_strips_edges() {
        let cells = split_pipe_row("| a | b | c |");
        assert_eq!(cells, vec!["a", "b", "c"]);
    }
}
