import re
from typing import List
from finreportparser.types import MetricItem
from finreportparser.fusion.terms import canonicalize
from finreportparser.fusion.rules_numbers import parse_numbers

METRIC_NAMES = [
    r"营业收入", r"营收",
    r"归属于母公司股东的净利润", r"归属于上市公司股东的净利润", r"归属于母公司所有者的净利润", r"归母净利润",
    r"扣除非经常性损益后的净利润", r"归属于上市公司股东的扣除非经常性损益的净利润", r"扣非净利润", r"扣非",
    r"销售毛利率", r"毛利率",
    r"净资产收益率", r"加权平均净资产收益率", r"ROE",
    r"市盈率(?:\(TTM\)|\（TTM\）)?", r"滚动市盈率", r"PE(?:_TTM)?", r"TTM"
]

METRIC_PATTERN = re.compile(
    r'(?:(?:\d{4})\s*年\s*[:：]?\s*)?(' + '|'.join(METRIC_NAMES) + r')\s*[:：]?\s*(?:(?:\d{4})\s*年\s*[:：]?\s*)?([+-]?\d+(?:\.\d+)?)\s*(亿元|万元|万|元|%)?',
    re.IGNORECASE
)

def extract_metrics(text: str, page_num: int = None) -> List[MetricItem]:
    metrics = []
    for match in METRIC_PATTERN.finditer(text):
        raw_name = match.group(1)
        val_str = match.group(2)
        unit = match.group(3)
        
        try:
            value = float(val_str)
        except ValueError:
            continue
            
        name = canonicalize(raw_name)
        
        yoy = None
        qoq = None
        
        lookahead_text = text[match.end():min(len(text), match.end() + 20)]
        numbers_ahead = parse_numbers(lookahead_text)
        for num in numbers_ahead:
            if num.unit == 'YoY' or num.unit == '同比':
                yoy = num.value
            elif num.unit == 'QoQ' or num.unit == '环比':
                qoq = num.value
                
        metrics.append(MetricItem(
            name=name,
            raw_name=raw_name,
            value=value,
            unit=unit,
            raw_value=match.group(0),
            yoy=yoy,
            qoq=qoq,
            page_num=page_num
        ))
    return metrics

def extract_metrics_from_table(markdown: str, page_num: int = None) -> List[MetricItem]:
    metrics = []
    lines = markdown.strip().split('\n')
    for line in lines:
        line = line.strip()
        if not line.startswith('|') or not line.endswith('|'):
            continue
        # Skip separator rows
        if re.match(r'^\|(?:\s*-+\s*\|)+$', line):
            continue
            
        cells = [c.strip() for c in line.strip('|').split('|')]
        if not cells:
            continue
            
        first_cell = cells[0]
        if not first_cell:
            continue
            
        # Check if first cell is a known metric
        name = canonicalize(first_cell)
        is_known = False
        if name != first_cell:
            is_known = True
        else:
            for pattern in METRIC_NAMES:
                if re.fullmatch(pattern, first_cell, re.IGNORECASE):
                    is_known = True
                    break
                    
        if not is_known:
            continue
            
        for cell in cells[1:]:
            if not cell:
                continue
            synthetic_text = f"{first_cell} {cell}"
            cell_metrics = extract_metrics(synthetic_text, page_num=page_num)
            if cell_metrics:
                metrics.extend(cell_metrics)
            else:
                # Fallback to parse_numbers
                nums = parse_numbers(cell)
                if nums:
                    num = nums[0]
                    metrics.append(MetricItem(
                        name=name,
                        raw_name=first_cell,
                        value=num.value,
                        unit=num.unit,
                        raw_value=cell,
                        yoy=None,
                        qoq=None,
                        page_num=page_num
                    ))
                    
    return metrics

def metrics_to_markdown_table(metrics: List[MetricItem]) -> str:
    if not metrics:
        return ""
        
    lines = [
        "| Metric | Value | Unit | YoY | QoQ | Page |",
        "|---|---|---|---|---|---|"
    ]
    
    for m in metrics:
        val_str = str(m.value) if m.value is not None else "-"
        unit_str = m.unit if m.unit else "-"
        yoy_str = f"{m.yoy}%" if m.yoy is not None else "-"
        qoq_str = f"{m.qoq}%" if m.qoq is not None else "-"
        page_str = str(m.page_num) if m.page_num is not None else "-"
        
        lines.append(f"| {m.name} | {val_str} | {unit_str} | {yoy_str} | {qoq_str} | {page_str} |")
        
    return "\n".join(lines)
