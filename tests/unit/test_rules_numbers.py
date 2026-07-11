import json
from pathlib import Path
import pytest
from finreportparser.fusion.rules_numbers import parse_numbers

GOLDEN_FILE_PATH = Path(__file__).parent.parent / "fixtures" / "golden_numbers.json"

def load_golden_cases():
    with open(GOLDEN_FILE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def spans_to_dicts(spans):
    return [
        {
            "value": span.value,
            "unit": span.unit,
            "raw_text": span.raw_text,
            "start_idx": span.start_idx,
            "end_idx": span.end_idx
        }
        for span in spans
    ]

@pytest.mark.parametrize(
    "case",
    load_golden_cases(),
    ids=lambda c: c["id"]
)
def test_parse_numbers_current(case):
    actual = spans_to_dicts(parse_numbers(case["input"]))
    expected = case["expected_current"]
    assert actual == expected

def get_ideal_params():
    cases = load_golden_cases()
    params = []
    for case in cases:
        if case.get("xfail_until") == "T4":
            params.append(
                pytest.param(
                    case,
                    marks=pytest.mark.xfail(
                        reason=f"Ideal behavior fails on current implementation: {case['notes']}"
                    ),
                    id=f"{case['id']}_ideal"
                )
            )
        else:
            params.append(
                pytest.param(
                    case,
                    id=f"{case['id']}_ideal"
                )
            )
    return params

@pytest.mark.parametrize("case", get_ideal_params())
def test_parse_numbers_ideal(case):
    actual = spans_to_dicts(parse_numbers(case["input"]))
    expected = case["expected_ideal"]
    assert actual == expected
