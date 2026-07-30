use thiserror::Error;

#[derive(Debug, Error)]
pub enum Error {
    #[error("PDF open/extract failed: {0}")]
    Pdf(String),
    #[error("IO error: {0}")]
    Io(#[from] std::io::Error),
    #[error("JSON error: {0}")]
    Json(#[from] serde_json::Error),
    #[error("invalid argument: {0}")]
    Arg(String),
}

pub type Result<T> = std::result::Result<T, Error>;
