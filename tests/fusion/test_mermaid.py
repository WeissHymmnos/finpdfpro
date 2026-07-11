from finreportparser.fusion.mermaid import validate_mermaid, mermaid_or_fallback

def test_validate_mermaid():
    assert validate_mermaid("graph TD\n  A-->B") is True
    assert validate_mermaid("flowchart LR\n  A-->B") is True
    assert validate_mermaid("invalid code") is False
    assert validate_mermaid("") is False

def test_mermaid_or_fallback():
    code, fallback = mermaid_or_fallback("graph TD\n  A-->B", "Fallback")
    assert code == "graph TD\n  A-->B"
    assert fallback is None
    
    code, fallback = mermaid_or_fallback("invalid", "Fallback")
    assert code is None
    assert fallback == "Fallback"
