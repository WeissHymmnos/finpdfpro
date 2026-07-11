#!/usr/bin/env python3
from pathlib import Path
import fitz

def generate_fixtures():
    fixtures_dir = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    doc_digital = fitz.open()
    page_digital = doc_digital.new_page()
    
    # Use insert_htmlbox to avoid character spacing issues with CJK fonts in PyMuPDF
    rect_text = fitz.Rect(50, 50, 550, 100)
    text_cn = "<p style='font-family: sans-serif; font-size: 12px;'>2025年度，公司实现营业收入 100.0 亿元，归母净利润 12.3 亿元，同比增长 15.2%。</p>"
    page_digital.insert_htmlbox(rect_text, text_cn)
    
    rect_table1 = fitz.Rect(50, 120, 550, 140)
    rect_table2 = fitz.Rect(50, 140, 550, 160)
    rect_table3 = fitz.Rect(50, 160, 550, 180)
    page_digital.insert_htmlbox(rect_table1, "<p style='font-family: sans-serif; font-size: 10px;'>财务指标 | 2024年 | 2025年</p>")
    page_digital.insert_htmlbox(rect_table2, "<p style='font-family: sans-serif; font-size: 10px;'>营业收入 | 80.0亿元 | 100.0亿元</p>")
    page_digital.insert_htmlbox(rect_table3, "<p style='font-family: sans-serif; font-size: 10px;'>归母净利润 | 10.0亿元 | 12.3亿元</p>")
    
    digital_path = fixtures_dir / "sample_digital.pdf"
    doc_digital.save(digital_path)
    doc_digital.close()
    print(f"Generated {digital_path}")

    doc_blank = fitz.open()
    doc_blank.new_page()
    blank_path = fixtures_dir / "sample_blank.pdf"
    doc_blank.save(blank_path)
    doc_blank.close()
    print(f"Generated {blank_path}")

    doc_en = fitz.open()
    page_en = doc_en.new_page()
    text_en = (
        "<p style='font-family: sans-serif; font-size: 11px;'>"
        "This is a sample English document for testing the financial report parser. "
        "It contains some financial metrics and text to verify that the parser can handle "
        "English content correctly and does not trigger the garbled CJK detection fallback "
        "unnecessarily. The company reported a net profit of 150 million USD, representing "
        "a year-on-year growth of 8.5%. Total revenue reached 1.2 billion USD."
        "</p>"
    )
    rect_en = fitz.Rect(50, 50, 550, 300)
    page_en.insert_htmlbox(rect_en, text_en)
    
    en_path = fixtures_dir / "sample_english.pdf"
    doc_en.save(en_path)
    doc_en.close()
    print(f"Generated {en_path}")

if __name__ == "__main__":
    generate_fixtures()
