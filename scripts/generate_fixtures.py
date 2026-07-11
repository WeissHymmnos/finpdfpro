#!/usr/bin/env python3
from pathlib import Path
import fitz

def generate_fixtures():
    fixtures_dir = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    doc_digital = fitz.open()
    page_digital = doc_digital.new_page()
    font = fitz.Font("cjk")
    page_digital.insert_font(fontname="cjk", fontbuffer=font.buffer)
    
    text_cn = "2025年度，公司实现营业收入 100.0 亿元，归母净利润 12.3 亿元，同比增长 15.2%。"
    page_digital.insert_text((50, 50), text_cn, fontname="cjk", fontsize=12)
    
    page_digital.insert_text((50, 120), "财务指标 | 2024年 | 2025年", fontname="cjk", fontsize=10)
    page_digital.insert_text((50, 140), "营业收入 | 80.0亿元 | 100.0亿元", fontname="cjk", fontsize=10)
    page_digital.insert_text((50, 160), "归母净利润 | 10.0亿元 | 12.3亿元", fontname="cjk", fontsize=10)
    
    digital_path = fixtures_dir / "sample_digital.pdf"
    doc_digital.subset_fonts()
    doc_digital.ez_save(digital_path)
    doc_digital.close()
    print(f"Generated {digital_path}")

    doc_blank = fitz.open()
    doc_blank.new_page()
    blank_path = fixtures_dir / "sample_blank.pdf"
    doc_blank.ez_save(blank_path)
    doc_blank.close()
    print(f"Generated {blank_path}")

    doc_en = fitz.open()
    page_en = doc_en.new_page()
    text_en = (
        "This is a sample English document for testing the financial report parser. "
        "It contains some financial metrics and text to verify that the parser can handle "
        "English content correctly and does not trigger the garbled CJK detection fallback "
        "unnecessarily. The company reported a net profit of 150 million USD, representing "
        "a year-on-year growth of 8.5%. Total revenue reached 1.2 billion USD."
    )
    rect_en = fitz.Rect(50, 50, 550, 300)
    page_en.insert_textbox(rect_en, text_en, fontname="helv", fontsize=11)
    
    en_path = fixtures_dir / "sample_english.pdf"
    doc_en.subset_fonts()
    doc_en.ez_save(en_path)
    doc_en.close()
    print(f"Generated {en_path}")

if __name__ == "__main__":
    generate_fixtures()
