import re
from typing import List, Optional
from finreportparser.types import NumberSpan

# Regex to match numbers with optional signs, decimals, and units
# Matches: 12.3亿元, -45.6%, 100万, 50元, 12.3 YoY, 45.6同比
NUMBER_PATTERN = re.compile(
    r'([+-]?\d+(?:[,、]\d{3})*(?:\.\d+)?|\([+-]?\d+(?:[,、]\d{3})*(?:\.\d+)?\)|（[+-]?\d+(?:[,、]\d{3})*(?:\.\d+)?）)\s*(亿元|万元|万|元|%|同比|环比|YoY|QoQ)?',
    re.IGNORECASE
)

def parse_numbers(text: str) -> List[NumberSpan]:
    spans = []
    for match in NUMBER_PATTERN.finditer(text):
        val_str = match.group(1)
        unit = match.group(2)
        
        is_negative = False
        if val_str.startswith('(') and val_str.endswith(')'):
            is_negative = True
            val_str = val_str[1:-1]
        elif val_str.startswith('（') and val_str.endswith('）'):
            is_negative = True
            val_str = val_str[1:-1]
            
        val_str = val_str.replace(',', '').replace('、', '')
        
        try:
            value = float(val_str)
            if is_negative:
                value = -value
        except ValueError:
            continue
            
        if unit:
            if unit.lower() == 'yoy':
                unit = 'YoY'
            elif unit.lower() == 'qoq':
                unit = 'QoQ'
                
        spans.append(NumberSpan(
            value=value,
            unit=unit,
            raw_text=match.group(0),
            start_idx=match.start(),
            end_idx=match.end()
        ))
    return spans

def check_table_sum_consistency(numbers: List[float], total: float, tolerance: float = 0.01) -> bool:
    return abs(sum(numbers) - total) <= tolerance
