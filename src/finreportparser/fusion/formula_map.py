import re

from finreportparser.fusion.math_unicode import CHAR_MAP, normalize_math_alphanumerics

# Mapping from PUA characters to Unicode equivalents
PUA_TO_UNICODE = {
    "\uf0e5": "∑",
    "\uf0a3": "≤",
    "\uf03d": "=",
    "\uf02b": "+",
    "\uf02d": "-",
    "\uf0e6": "",  # Top left paren
    "\uf0e7": "(",  # Middle left paren
    "\uf0e8": "",  # Bottom left paren
    "\uf0f6": "",  # Top right paren
    "\uf0f7": ")",  # Middle right paren
    "\uf0f8": "",  # Bottom right paren
    "\uf028": "(",
    "\uf029": ")",
    "\uf05b": "[",
    "\uf05d": "]",
    "\uf065": "ε",
    "\uf0b9": "≠",
    "\uf04c": "…",  # 
    "\uf04d": "…",  # 
    "\uf04b": "…",  # 
    "\uf04f": "…",  # 
}

# Mapping from PUA characters to LaTeX equivalents
PUA_TO_LATEX = {
    "\uf0e5": "\\sum",
    "\uf0a3": "\\leq",
    "\uf03d": "=",
    "\uf02b": "+",
    "\uf02d": "-",
    "\uf0e6": "",
    "\uf0e7": "(",
    "\uf0e8": "",
    "\uf0f6": "",
    "\uf0f7": ")",
    "\uf0f8": "",
    "\uf028": "(",
    "\uf029": ")",
    "\uf05b": "[",
    "\uf05d": "]",
    "\uf065": "\\varepsilon",
    "\uf0b9": "\\neq",
    "\uf04c": "\\dots",
    "\uf04d": "\\dots",
    "\uf04b": "\\dots",
    "\uf04f": "\\dots",
}


def is_bullet_context(s: str) -> bool:
    """
    Determine if a lambda () is used as a bullet point.
    Heuristic: It's a bullet if it's at the start of the string (ignoring whitespace)
    and followed by Chinese characters or typical prose.
    """
    s = s.strip()
    if not s.startswith("\uf06c"):
        return False

    # Check if there are Chinese characters nearby
    # Chinese character range: \u4e00-\u9fff
    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", s))
    return has_chinese


def normalize_formula_text(s: str) -> str:
    """
    Convert PUA characters to standard Unicode.
    """
    if not s:
        return s

    # Fold Unicode math alphanumerics (𝐸, 𝑅, 𝜆) and common math symbols before
    # the PUA pass so the emitted LaTeX never contains raw math glyphs.
    s = normalize_math_alphanumerics(s)

    # Handle lambda/bullet context
    if "\uf06c" in s:
        if is_bullet_context(s):
            s = s.replace("\uf06c", "•")
        else:
            s = s.replace("\uf06c", "λ")

    # Replace other PUA characters
    res = []
    for char in s:
        if char in PUA_TO_UNICODE:
            res.append(PUA_TO_UNICODE[char])
        else:
            res.append(char)

    return "".join(res)


def to_latex_approx(s: str) -> str:
    """
    Convert PUA characters to approximate LaTeX.
    """
    if not s:
        return s

    # Fold Unicode math alphanumerics (𝐸, 𝑅, 𝜆) and common math symbols before
    # the PUA pass so the emitted LaTeX never contains raw math glyphs.
    s = normalize_math_alphanumerics(s)

    # Handle lambda/bullet context
    if "\uf06c" in s:
        if is_bullet_context(s):
            s = s.replace("\uf06c", "•")
        else:
            s = s.replace("\uf06c", "\\lambda")

    # Replace other PUA characters
    res = []
    for char in s:
        if char in PUA_TO_LATEX:
            res.append(PUA_TO_LATEX[char])
        elif char in CHAR_MAP:
            res.append(CHAR_MAP[char])
        else:
            res.append(char)

    # Basic cleanup for LaTeX
    latex_str = "".join(res)
    # E[Ri] / E[RM] -> E[R_{i}] / E[R_{M}]
    latex_str = re.sub(r"E\[([A-Za-z])([A-Za-z])\]", r"E[\1_{\2}]", latex_str)
    # Rf / Ri, / RM) / Rit / Rt -> R_{f} / R_{i}, / R_{M}) / R_{it}.
    latex_str = re.sub(r"R([a-z]{1,2})(?=[\s,)\]\-=+*/]|$)", r"R_{\1}", latex_str)
    # \varepsilon t -> \varepsilon_{t} (Greek symbol followed by its index).
    latex_str = re.sub(r"(\\[A-Za-z]+)\s+([a-z])(?=[\s,)\]\-=+*/]|$)", r"\1_{\2}", latex_str)
    # Bft -> B f_{t} (factor-loading matrix times the t-th factor).
    latex_str = re.sub(r"([A-Z])f([a-z])(?=[\s,)\]\-=+*/]|$)", r"\1 f_{\2}", latex_str)

    latex_str = re.sub(r"\bESi\b", "ES_i", latex_str)
    latex_str = re.sub(r"\bXi\b", "X_i", latex_str)
    latex_str = re.sub(r"\bwi\b", "w_i", latex_str)

    # Add spaces around operators for better readability if they don't have them
    # This is a very basic heuristic
    latex_str = re.sub(r"(?<!\s)(\\leq|\\sum|\\lambda|\\dots)(?!\s)", r" \1 ", latex_str)
    latex_str = re.sub(r"\s+", " ", latex_str).strip()

    return latex_str


def map_line(s: str) -> tuple[str, str]:
    """
    Return both Unicode and LaTeX approximations for a line.
    """
    return normalize_formula_text(s), to_latex_approx(s)


def is_trivial_formula_latex(latex: str) -> bool:
    if not latex or not latex.strip():
        return True
    stripped = re.sub(r"\s+", "", latex)
    if stripped in {"(", ")", "((", "))", "...", "…", "\\dots"}:
        return True
    if len(stripped) < 4 and not re.search(r"ES|\\sum|∑|\\leq|≤|\\lambda|w_", latex):
        return True
    return False


def is_usable_latex(latex: str) -> bool:
    if not latex or not latex.strip():
        return False
    if len(latex) > 350:
        return False
    if latex.count("\\stackrel") >= 3:
        return False
    if latex.count("\\pi") >= 4 and "ES" not in latex and "VaR" not in latex:
        return False
    stripped = latex.strip()
    if re.fullmatch(r"\\mathbf\{.?\}", stripped):
        return False
    if re.fullmatch(r"\\frac\{1\}\s*\{\s*2\s*\}", stripped):
        return False
    if stripped in {"((", "))", "(", ")", "$$", "$"}:
        return False
    if re.search(r"Failed to extract formula|Formula placeholder", stripped, re.I):
        return False
    if re.search(r"\\newcommand|\\DeclareMathOperator|\\usepackage", stripped):
        return False
    if re.fullmatch(r"\s*\(\s*\d+\s*\)\s*", latex):
        return False
    if "\\begin{array}" in latex and len(latex) < 30:
        return False
    if len(re.findall(r"\{\s*\}", latex)) > 6:
        return False

    # Pix2Text hallucination rejection
    if "\\begin{matrix}" in latex or "\\begin{array}" in latex:
        if latex.count("\\frac{") > 5 and "122" in latex:
            return False

    return True


def worth_l3_recognition(formula_text: str, eq_number: str | None) -> bool:
    if eq_number is not None:
        return True
    if re.search(r"\bES\b|\bVaR\b|\bCVaR\b", formula_text):
        return True
    if formula_text and sum(1 for c in formula_text if 0xE000 <= ord(c) <= 0xF8FF) / max(len(formula_text), 1) > 0.02:
        return True

    # Academic math support
    math_chars = "π√∫∑∴∂∇∞∝∠≈≡≤≥∈∉⊆⊂∪∩×÷±°αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
    if re.search(r"\\[a-zA-Z]+", formula_text) or sum(1 for c in formula_text if c in math_chars) > 0:
        return True

    # Very short dense math lines
    if len(formula_text) < 150:
        ops = len(re.findall(r"[=+\-*/<>\(\)\[\]_^{|}~\\\\−±×÷≤≥∈∉⊆⊂∪∩≈≡⟨⟩∥]", formula_text))
        if ops >= 2:
            return True

    return False


def sanitize_model_latex(latex: str) -> str:
    """Normalize a vision-model formula before it enters the document graph.

    Models often return fenced blocks, surrounding dollar signs, Unicode math
    alphanumerics, or markdown prose. Keep the LaTeX body only; never invent
    content. This is shared by every formula backend so balanced/quality output
    is consistent with the text-layer path.
    """
    if not latex:
        return ""
    text = latex.strip()
    text = re.sub(r"^```(?:latex|math|tex)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    text = text.strip()
    text = re.sub(r"^\$\$+|\$\$+$", "", text).strip()
    text = re.sub(r"^\$+|\$+$", "", text).strip()
    text = normalize_math_alphanumerics(text)
    text = "".join(CHAR_MAP.get(ch, ch) for ch in text)
    text = to_latex_approx(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def needs_model_refinement(latex: str, eq_number: str | None = None) -> bool:
    """Whether a text-layer formula is bad enough to spend model OCR on it.

    Complete, usable text-layer LaTeX already beats a noisy small-model crop;
    only incomplete fragments, raw math glyphs, PUA junk, or unusable shells
    should trigger the Pix2Text path.
    """
    if not latex:
        return True
    core = latex.strip()
    if not core:
        return True
    if eq_number is None and re.search(r"[（(]\s*\d+(?:\.\d+)*\s*[)）]\s*$", core):
        # Keep a trailing number as a tag; it does not imply incomplete math.
        core = re.sub(r"[（(]\s*\d+(?:\.\d+)*\s*[)）]\s*$", "", core).strip()
    if is_trivial_formula_latex(core):
        return True
    if re.search(r"[０-９𝐀-𝐳𝜶-𝝎]", core):
        return True
    if re.search(r"(?:[=+\-*/]|\\sum|\\frac|\\prod)\s*$", core):
        return True
    if re.search(r"\\sum(?!_)|\\prod(?!_)|\\frac\{\s*\}", core):
        return True
    if not is_usable_latex(core):
        return True
    # A lone operator / bare number is not a complete display equation.
    if not re.search(r"[=<>≈≠]", core) and not re.search(r"\\(?:frac|sqrt|sum|prod|int)\b", core):
        return True
    return False
