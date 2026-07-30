//! High-value pure table GFM repair (subset of Python fusion/table_repair).

use regex::Regex;
use std::sync::OnceLock;

use crate::extract::{rows_to_gfm, split_pipe_row};

#[derive(Debug, Clone)]
pub struct TableRepairResult {
    pub gfm: String,
    pub repaired: bool,
    pub actions: Vec<String>,
}

fn phrase_fixes() -> &'static [(&'static str, &'static str)] {
    // Longer phrases first (callers sort at apply time).
    &[
        ("纯温价率", "纯债溢价率"),
        ("温价率", "溢价率"),
        ("温价", "溢价"),
        ("讨级", "评级"),
        ("年化收孟率", "年化收益率"),
        ("最大W撒", "最大回撤"),
        ("夏晋比率", "夏普比率"),
        ("卡比率", "卡玛比率"),
        ("因于IC", "因子IC"),
        ("超收盖", "超额收益"),
        ("2022年益", "2022年收益"),
    ]
}

/// Apply OCR phrase confusions (wrong → correct).
pub fn apply_ocr_phrase_fixes(text: &str) -> String {
    let mut out = text.to_string();
    let mut pairs: Vec<_> = phrase_fixes().to_vec();
    pairs.sort_by(|a, b| b.0.len().cmp(&a.0.len()));
    for (wrong, right) in pairs {
        if out.contains(wrong) {
            out = out.replace(wrong, right);
        }
    }
    out
}

fn is_sep_row(cells: &[String]) -> bool {
    !cells.is_empty()
        && cells.iter().all(|c| {
            let t = c.trim();
            !t.is_empty() && t.chars().all(|ch| ch == '-' || ch == ':' || ch == ' ')
        })
}

fn parse_gfm_rows(gfm: &str) -> Vec<Vec<String>> {
    gfm.lines()
        .map(str::trim)
        .filter(|l| l.starts_with('|') || l.contains('|'))
        .map(split_pipe_row)
        .filter(|r| !r.is_empty())
        .collect()
}

fn number_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"[+-]?\d+(?:\.\d+)?%?").expect("number regex"))
}

/// Split glued numeric cells (`7.24%10.11%`, `1.17 7.24%`).
pub fn split_merged_numeric_cell(cell: &str) -> Option<Vec<String>> {
    let cell = cell.trim();
    if cell.is_empty() {
        return None;
    }
    // space-separated two numbers
    let re_space =
        Regex::new(r"^([+-]?\d+(?:\.\d+)?%?)\s+([+-]?\d+(?:\.\d+)?%?)$").expect("space re");
    if let Some(c) = re_space.captures(cell) {
        return Some(vec![c[1].to_string(), c[2].to_string()]);
    }
    // glued percentages
    let re_glue = Regex::new(r"^([+-]?\d+(?:\.\d+)?%)([+-]?\d+(?:\.\d+)?%)$").expect("glue re");
    if let Some(c) = re_glue.captures(cell) {
        return Some(vec![c[1].to_string(), c[2].to_string()]);
    }
    // all numeric tokens if cell is only numbers + light separators
    let parts: Vec<String> = number_re()
        .find_iter(cell)
        .map(|m| m.as_str().to_string())
        .collect();
    if parts.len() >= 2 {
        let stripped: String = cell
            .chars()
            .filter(|c| !c.is_whitespace() && *c != ',' && *c != '，' && *c != '、')
            .collect();
        let joined: String = parts.concat();
        if stripped == joined {
            return Some(parts);
        }
        if Regex::new(r"^[+-]?\d+(?:\.\d+)?%?(?:\s+[+-]?\d+(?:\.\d+)?%?)+$")
            .unwrap()
            .is_match(cell)
        {
            return Some(parts);
        }
    }
    None
}

fn pad_or_trim(row: &[String], n: usize) -> Vec<String> {
    if row.len() == n {
        return row.to_vec();
    }
    if row.len() > n {
        let mut head = row[..n - 1].to_vec();
        head.push(row[n - 1..].join(" "));
        return head;
    }
    let mut out = row.to_vec();
    out.resize(n, String::new());
    out
}

/// Expand multi-value numeric cells to hit target column count.
pub fn repair_data_row_merges(row: &[String], target_cols: usize) -> Vec<String> {
    let mut cells = row.to_vec();
    let nonempty: Vec<String> = cells.iter().filter(|c| !c.is_empty()).cloned().collect();
    let mut token_count = 0usize;
    for c in &nonempty {
        if let Some(parts) = split_merged_numeric_cell(c) {
            token_count += parts.len();
        } else {
            token_count += 1;
        }
    }
    if token_count >= target_cols && nonempty.len() < cells.len() {
        cells = nonempty;
    } else if cells.len() > target_cols {
        while cells.len() > target_cols {
            if let Some(pos) = cells.iter().position(|c| c.is_empty()) {
                cells.remove(pos);
            } else {
                break;
            }
        }
    }

    let mut guard = 0;
    let mut changed = true;
    while changed && guard < 16 {
        guard += 1;
        changed = false;
        let mut next = Vec::new();
        let n = cells.len();
        for (idx, cell) in cells.iter().enumerate() {
            let remaining_after = n - idx - 1;
            if let Some(parts) = split_merged_numeric_cell(cell) {
                if next.len() + parts.len() + remaining_after <= target_cols {
                    if parts.len() > 1 {
                        changed = true;
                    }
                    next.extend(parts);
                    continue;
                }
            }
            next.push(cell.clone());
        }
        cells = next;
    }
    while cells.len() > target_cols {
        if let Some(pos) = cells.iter().position(|c| c.is_empty()) {
            cells.remove(pos);
        } else {
            break;
        }
    }
    pad_or_trim(&cells, target_cols)
}

/// Main entry: repair GFM table string.
pub fn repair_table_gfm(gfm: &str) -> TableRepairResult {
    if gfm.trim().is_empty() {
        return TableRepairResult {
            gfm: gfm.to_string(),
            repaired: false,
            actions: vec![],
        };
    }
    let mut actions = Vec::new();
    let rows = parse_gfm_rows(gfm);
    if rows.len() < 2 {
        let fixed = apply_ocr_phrase_fixes(gfm);
        return TableRepairResult {
            repaired: fixed != gfm,
            actions: if fixed != gfm {
                vec!["phrase_fix".into()]
            } else {
                vec![]
            },
            gfm: fixed,
        };
    }

    let body: Vec<Vec<String>> = rows.into_iter().filter(|r| !is_sep_row(r)).collect();
    if body.len() < 2 {
        let fixed = apply_ocr_phrase_fixes(gfm);
        return TableRepairResult {
            repaired: fixed != gfm,
            gfm: fixed,
            actions: vec![],
        };
    }

    let mut header: Vec<String> = body[0]
        .iter()
        .map(|c| apply_ocr_phrase_fixes(c))
        .collect();
    if header != body[0] {
        actions.push("header_phrase_fix".into());
    }

    let mut data_rows = Vec::new();
    for r in &body[1..] {
        let fixed: Vec<String> = r.iter().map(|c| apply_ocr_phrase_fixes(c)).collect();
        if fixed != *r {
            actions.push("body_phrase_fix".into());
        }
        data_rows.push(fixed);
    }

    let lengths: Vec<usize> = data_rows.iter().map(|r| r.len()).collect();
    let mut median_cols = if lengths.is_empty() {
        header.len()
    } else {
        let mut s = lengths.clone();
        s.sort_unstable();
        s[s.len() / 2]
    };
    if median_cols < 2 {
        median_cols = header.len().max(2);
    }
    let target = median_cols.max(header.len()).max(2);
    header = pad_or_trim(&header, target);
    let fixed_data: Vec<Vec<String>> = data_rows
        .iter()
        .map(|r| repair_data_row_merges(r, target))
        .collect();
    if data_rows.iter().any(|r| r.len() != target) {
        actions.push(format!("realign_cols→{target}"));
    }

    let mut all = vec![header];
    all.extend(fixed_data);
    let mut new_gfm = rows_to_gfm(&all);
    let final_gfm = apply_ocr_phrase_fixes(&new_gfm);
    if final_gfm != new_gfm {
        actions.push("final_phrase_fix".into());
        new_gfm = final_gfm;
    }
    let repaired = new_gfm != gfm || !actions.is_empty();
    TableRepairResult {
        gfm: new_gfm,
        repaired,
        actions,
    }
}

/// Repair table blocks in-place on a page's blocks.
pub fn repair_page_tables(blocks: &mut [crate::types::PageBlock]) {
    use crate::types::BlockType;
    for b in blocks.iter_mut() {
        if b.block_type == BlockType::Table {
            if let Some(ref text) = b.text {
                let res = repair_table_gfm(text);
                b.text = Some(res.gfm);
                if res.repaired {
                    let mut meta = b.metadata.take().unwrap_or_else(|| serde_json::json!({}));
                    if let Some(obj) = meta.as_object_mut() {
                        obj.insert("table_repaired".into(), serde_json::json!(true));
                        obj.insert("repair_actions".into(), serde_json::json!(res.actions));
                    }
                    b.metadata = Some(meta);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn phrase_fix_premium() {
        assert!(apply_ocr_phrase_fixes("纯温价率因子").contains("纯债溢价率"));
        assert!(apply_ocr_phrase_fixes("温价率").contains("溢价率"));
    }

    #[test]
    fn split_glued_percentages() {
        let parts = split_merged_numeric_cell("7.24%10.11%").expect("split");
        assert_eq!(parts, vec!["7.24%", "10.11%"]);
    }

    #[test]
    fn split_space_numbers() {
        let parts = split_merged_numeric_cell("1.17 7.24%").expect("split");
        assert_eq!(parts, vec!["1.17", "7.24%"]);
    }

    #[test]
    fn repair_row_expands_to_target() {
        let row = vec![
            "YTM".into(),
            "7.24%10.11%".into(),
            "1.17 7.24%".into(),
            "".into(),
        ];
        let fixed = repair_data_row_merges(&row, 5);
        assert_eq!(fixed.len(), 5);
        assert!(fixed.iter().any(|c| c == "7.24%"));
        assert!(fixed.iter().any(|c| c == "10.11%"));
    }

    #[test]
    fn repair_gfm_roundtrip() {
        let gfm = "| 指标 | 2024 | 2025 |\n| --- | --- | --- |\n| 营收 | 80 | 100 |\n";
        let res = repair_table_gfm(gfm);
        assert!(res.gfm.contains("指标"));
        assert!(res.gfm.contains("营收"));
        assert!(res.gfm.contains("---"));
    }
}
