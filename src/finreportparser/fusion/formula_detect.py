import re
from dataclasses import dataclass

from finreportparser.fusion.math_unicode import normalize_math_alphanumerics


@dataclass
class FormulaSpan:
    start_idx: int
    end_idx: int
    lines: list[str]


def l0_regex_formulas(text: str) -> list[FormulaSpan]:
    """L0: Pure regex formula extraction (zero dependencies).
    Handles: YoY%, CAGR, simple fractions, common financial formulas.
    """
    patterns = [
        r"(?:YoY|QoQ|CAGR)\s*[=:]\s*[-+]?\d+\.?\d*%",  # YoY = 15.3%
        r"[-+]?\d+\.?\d*\s*[×x/÷]\s*[-+]?\d+\.?\d*",  # 3.5 × 1.2
        r"∑|∫|√|∏|∞|≤|≥|≠|±|∈|∉|⊂|⊃|∪|∩",  # math symbols
    ]
    spans = []
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if any(re.search(p, line) for p in patterns):
            spans.append(FormulaSpan(i, i, [line]))
    return spans


def is_formula_line(line: str) -> bool:
    line = normalize_math_alphanumerics(line)
    if not line.strip():
        return False

    # Hard rejects
    if re.search(r"\[Table_[A-Za-z0-9_]+\]", line):
        return False
    if re.search(r"Tel:|Email:|证书:", line, re.IGNORECASE):
        return False

    pua_count = sum(1 for c in line if "\ue000" <= c <= "\uf8ff")
    pua_density = pua_count / len(line) if len(line) > 0 else 0
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", line))

    if cjk_count > 40 and pua_density < 0.02 and not re.search(r"ES|VaR|∑|\\sum|[≤≥=+\-]", line):
        return False

    score = 0

    # 1. PUA density
    if pua_count > 0:
        score += pua_count * 3

    # 2. Contains ES/VaR/CVaR with operators (including PUA as operators)
    if re.search(r"(ES|VaR|CVaR)", line):
        if re.search(r"[=+\-*/<>\(\)\[\]]", line) or pua_count > 0:
            score += 5

    # 3. Trailing equation number pattern
    if re.search(r"。\s*\(\d+\)$", line) or re.search(r"\(\d+\)\s*$", line):
        score += 5

    # 4. Short lines heavy in operators + Latin/Greek math letters
    # Strip normal hyphens between letters to avoid treating hyphenated words as math
    clean_line = re.sub(r"(?<=[a-zA-Z])-(?=[a-zA-Z])", "", line)
    operators_count = len(re.findall(r"[=+\-*/<>\(\)\[\]_^{|}~\\\\−±×÷≤≥∈∉⊆⊂∪∩≈≡⟨⟩∥]", clean_line))
    latin_count = len(re.findall(r"[a-zA-Zα-ωΑ-Ω]", clean_line))
    if len(clean_line) < 100 and (operators_count > 0 or pua_count > 0) and latin_count > 0:
        score += min(5, operators_count + pua_count)

    # 4.5. A pure Latin/Greek equation such as ``Rt= μ+ Bft+ εt`` has few
    # operators but is unambiguously math. CJK lines are handled elsewhere.
    greek_count = len(re.findall(r"[α-ωΑ-Ω\u0370-\u03ff]", clean_line))
    if cjk_count == 0 and greek_count > 0 and re.search(r"[=+\-]", clean_line):
        score += 4

    # 5. Reject long pure Chinese prose paragraphs without operators/PUA
    if len(line) > 30 and cjk_count > len(line) * 0.5 and operators_count == 0 and pua_count == 0:
        score -= 10

    # 5.5 Penalize English prose heavily (so text lines with inline math don't become block formulas)
    prose_pattern = (
        r"\b(the|and|for|that|this|with|from|have|has|are|was|were|all|any|each|every|such|let|then|when|where|"
        r"which|while|proof|theorem|lemma|corollary|proposition|definition|remark|example|section|figure|table|"
        r"equation|find|show|shows|shown|given|gives|follows|note|also|thus|hence|therefore|since|because|implies|"
        r"we|is|in|it|an|or|of|to|be|by|on|at|as|if|so|set|unit|vector|vectors|matrix|matrices|space|function|value|"
        r"values|number|numbers|sequence|sequences)\b"
    )
    prose_words = len(re.findall(prose_pattern, line, re.IGNORECASE))
    if prose_words >= 2:
        score -= prose_words * 5

    # 5.8 Penalize English-like lines (high letters, low operators)
    latex_cmds = len(re.findall(r"\\[a-zA-Z]+", line))
    num_count = sum(1 for c in line if c.isdigit())
    if cjk_count == 0 and latin_count > operators_count * 3 and latex_cmds == 0:
        score -= 5

    # 6. Academic math symbols / calculus / sets
    math_symbols = sum(1 for c in line if c in "π√∫∑∴∂∇∞∝∠≈≡≤≥∈∉⊆⊂∪∩×÷±°")
    if math_symbols > 0:
        score += math_symbols * 3

    # 7. Common math keywords
    if re.search(r"\b(?:cos|sin|tan|log|lim|max|min|exp)\b", line, re.I):
        score += 3

    # 7.5. LaTeX math commands
    if latex_cmds > 0:
        score += latex_cmds * 2

    # 8. High density of non-alphanumeric math-like characters in sparse lines
    if len(line) < 120 and cjk_count == 0:
        # English/math line. If a significant chunk is operators and numbers
        math_chars = num_count + operators_count + latex_cmds * 3
        if operators_count >= 2 and math_chars > len(line) * 0.3:
            score += 3
        if operators_count >= 2 and math_chars > len(line) * 0.5:
            score += 5

    return score >= 5


def find_formula_lines(text: str) -> list[FormulaSpan]:
    lines = text.split("\n")
    spans = []

    # Pre-pass: Detect "vertical scatter" formulas
    # PyMuPDF sometimes extracts complex formulas with super/subscripts as single characters per line.
    scatter_flags = [False] * len(lines)
    i = 0
    while i < len(lines):
        if len(lines[i].strip()) > 10:
            i += 1
            continue

        # Look for a run of short lines
        j = i
        while j < len(lines) and len(lines[j].strip()) <= 15:
            j += 1

        run_len = j - i
        if run_len >= 4:
            run_text = "".join(lines[i:j])
            cjk_count = len(re.findall(r"[\u4e00-\u9fff]", run_text))
            operators_count = len(re.findall(r"[=+\-*/<>\(\)\[\]_^{|}~\\\\−±×÷≤≥∈∉⊆⊂∪∩≈≡⟨⟩∥]", run_text))
            latin_count = len(re.findall(r"[a-zA-Zα-ωΑ-Ω]", run_text))
            num_count = sum(1 for c in run_text if c.isdigit())

            # If it's mostly math characters and has at least some operators or letters, it's a scattered formula
            if cjk_count == 0 and (operators_count > 0 or latin_count > 0):
                math_chars = operators_count + latin_count + num_count
                # Allow some whitespace or other chars
                if math_chars >= len(run_text.replace(" ", "")) * 0.4:
                    for k in range(i, j):
                        scatter_flags[k] = True
        i = j if j > i else i + 1

    in_formula = False
    start_idx = -1
    formula_lines = []

    for i, line in enumerate(lines):
        if is_formula_line(line) or scatter_flags[i]:
            if not in_formula:
                in_formula = True
                start_idx = i
            formula_lines.append(line)
        else:
            if in_formula:
                spans.append(FormulaSpan(start_idx, i - 1, formula_lines))
                in_formula = False
                formula_lines = []

    if in_formula:
        spans.append(FormulaSpan(start_idx, len(lines) - 1, formula_lines))

    # Add L0 regex formulas
    l0_spans = l0_regex_formulas(text)
    for l0 in l0_spans:
        # Avoid duplicating spans
        is_dup = any(s.start_idx <= l0.start_idx and s.end_idx >= l0.end_idx for s in spans)
        if not is_dup:
            spans.append(l0)

    spans.sort(key=lambda s: s.start_idx)

    # Merge nearby spans (e.g. separated by a single non-formula line like 'P' or brackets)
    if len(spans) > 1:
        merged = []
        curr = spans[0]
        for next_span in spans[1:]:
            gap = next_span.start_idx - curr.end_idx - 1
            if gap <= 2:
                # Check if the gap lines are short and not heavy prose
                gap_lines = lines[curr.end_idx + 1 : next_span.start_idx]
                gap_ok = True
                for gl in gap_lines:
                    if len(gl.strip()) > 30 or len(gl.split()) >= 4:
                        gap_ok = False
                        break
                if gap_ok:
                    new_lines = lines[curr.start_idx : next_span.end_idx + 1]
                    curr = FormulaSpan(curr.start_idx, next_span.end_idx, new_lines)
                else:
                    merged.append(curr)
                    curr = next_span
            else:
                merged.append(curr)
                curr = next_span
        merged.append(curr)
        spans = merged

    return spans
