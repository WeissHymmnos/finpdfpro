from typing import Dict

GLOSSARY: Dict[str, str] = {
    "归属于母公司股东的净利润": "归母净利润",
    "归属于上市公司股东的净利润": "归母净利润",
    "归属于母公司所有者的净利润": "归母净利润",
    "扣除非经常性损益后的净利润": "扣非净利润",
    "归属于上市公司股东的扣除非经常性损益的净利润": "扣非净利润",
    "营业收入": "营收",
    "销售毛利率": "毛利率",
    "净资产收益率": "ROE",
    "加权平均净资产收益率": "ROE",
    "市盈率": "PE",
    "滚动市盈率": "PE_TTM",
    "市盈率(TTM)": "PE_TTM",
    "市盈率（TTM）": "PE_TTM",
}

def canonicalize(term: str) -> str:
    term_clean = term.strip()
    return GLOSSARY.get(term_clean, term_clean)
