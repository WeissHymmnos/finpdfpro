//! Shared document model (lite subset of the Python types).

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BlockType {
    Text,
    Table,
    Header,
    Footer,
    Heading,
    Formula,
    Chart,
    Image,
    Mermaid,
}

impl BlockType {
    pub fn as_str(self) -> &'static str {
        match self {
            BlockType::Text => "text",
            BlockType::Table => "table",
            BlockType::Header => "header",
            BlockType::Footer => "footer",
            BlockType::Heading => "heading",
            BlockType::Formula => "formula",
            BlockType::Chart => "chart",
            BlockType::Image => "image",
            BlockType::Mermaid => "mermaid",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PageBlock {
    #[serde(rename = "type")]
    pub block_type: BlockType,
    pub text: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub metadata: Option<serde_json::Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PageResult {
    pub page_num: u32,
    pub blocks: Vec<PageBlock>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DocumentMetadata {
    pub title: Option<String>,
    pub source: String,
    pub mode: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub created_at: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DocumentResult {
    pub metadata: DocumentMetadata,
    pub pages: Vec<PageResult>,
    #[serde(default)]
    pub engine: String,
}
