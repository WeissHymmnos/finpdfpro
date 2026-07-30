//! CLI for Rust lite parser: `finreportparser-rs`.

use std::path::PathBuf;
use std::process::ExitCode;

use clap::{Parser, Subcommand};
use finreportparser::{parse_pdf, parse_pdf_to_files, render_markdown, VERSION};

#[derive(Parser, Debug)]
#[command(
    name = "finreportparser-rs",
    version = VERSION,
    about = "Rust core (lite) digital PDF parser for Chinese financial reports"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    /// Parse a single PDF to markdown + JSON (lite / text-layer path)
    Parse {
        /// Path to the PDF file
        input: PathBuf,
        /// Output directory (default: ./output)
        #[arg(long, default_value = "./output")]
        out: PathBuf,
    },
    /// Print version and brief capability info
    Doctor,
}

fn main() -> ExitCode {
    let cli = Cli::parse();
    match cli.command {
        Commands::Parse { input, out } => match parse_pdf_to_files(&input, &out) {
            Ok((md, js)) => {
                println!("markdown: {}", md.display());
                println!("json:     {}", js.display());
                if let Ok(doc) = parse_pdf(&input) {
                    let pages = doc.pages.len();
                    let tables = doc
                        .pages
                        .iter()
                        .flat_map(|p| p.blocks.iter())
                        .filter(|b| matches!(b.block_type, finreportparser::BlockType::Table))
                        .count();
                    let chars: usize = doc
                        .pages
                        .iter()
                        .flat_map(|p| p.blocks.iter())
                        .filter_map(|b| b.text.as_ref())
                        .map(|t| t.chars().count())
                        .sum();
                    println!("summary: pages={pages} tables={tables} chars={chars} engine=rust-lite");
                    let _ = render_markdown(&doc); // keep path warm / unused-ok
                }
                ExitCode::SUCCESS
            }
            Err(e) => {
                eprintln!("Error: {e}");
                ExitCode::FAILURE
            }
        },
        Commands::Doctor => {
            println!("OK    finreportparser-rs: {VERSION}");
            println!("OK    profile: lite (text-layer only; no OCR/VLM)");
            println!("OK    engine: rust-lite");
            println!("INFO  optional OCR/structure/VLM remain in the Python package");
            ExitCode::SUCCESS
        }
    }
}
