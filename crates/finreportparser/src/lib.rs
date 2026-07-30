//! FinReportParser Rust core — digital PDF lite path.
//!
//! Open PDF → text layer → page blocks (text/table) → GFM repair → markdown/JSON.

pub mod error;
pub mod extract;
pub mod output;
pub mod pipeline;
pub mod table_repair;
pub mod types;

pub use error::{Error, Result};
pub use output::{render_json, render_markdown};
pub use pipeline::{parse_pdf, parse_pdf_to_files};
pub use table_repair::{
    apply_ocr_phrase_fixes, repair_data_row_merges, repair_table_gfm, split_merged_numeric_cell,
};
pub use types::{BlockType, DocumentResult, PageBlock, PageResult};

/// Crate version from Cargo package metadata.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");
