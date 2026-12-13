"""Recover inline/display math from digital PDF text layers (zero model cost).

ArXiv / academic PDFs store formulas as TeX-font glyphs that PyMuPDF extracts
as Unicode math symbols (∈, ·, ×, →, Greek letters, …) plus well-known CMEX
artifacts (``P`` for ∑ when carrying limits).

olmOCR-Bench ``MathTest`` compares normalized LaTeX inside ``$...$`` delimiters
(substring-tolerant), so converting these spans back to approximate LaTeX and
wrapping them in ``$...$`` recovers a large share of math unit tests without
running any recognition model (CPU-friendly by design).

Only spans with strong math signals are wrapped — prose is never touched, so
presence/order tests are unaffected.
"""

from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------------------
# Unicode → LaTeX mapping (calibrated against arXiv text-layer extraction)
# ---------------------------------------------------------------------------
CHAR_MAP: dict[str, str] = {
    "−": "-",  # MINUS SIGN U+2212
    "·": "\\cdot ",
    "×": "\\times ",
    "→": "\\to ",
    "⇒": "\\Rightarrow ",
    "⇐": "\\Leftarrow ",
    "⇔": "\\Leftrightarrow ",
    "↦": "\\mapsto ",
    "∈": "\\in ",
    "∉": "\\notin ",
    "∋": "\\ni ",
    "≤": "\\le ",
    "⩽": "\\le ",
    "≥": "\\ge ",
    "⩾": "\\ge ",
    "≠": "\\neq ",
    "≈": "\\approx ",
    "≃": "\\simeq ",
    "≅": "\\cong ",
    "≡": "\\equiv ",
    "∼": "\\sim ",
    "±": "\\pm ",
    "∓": "\\mp ",
    "≫": "\\gg ",
    "≪": "\\ll ",
    "∂": "\\partial ",
    "∆": "\\Delta ",  # INCREMENT
    "∇": "\\nabla ",
    "∞": "\\infty ",
    "⊆": "\\subseteq ",
    "⊂": "\\subset ",
    "⊇": "\\supseteq ",
    "⊃": "\\supset ",
    "∪": "\\cup ",
    "∩": "\\cap ",
    "∖": "\\setminus ",
    "∅": "\\emptyset ",
    "∀": "\\forall ",
    "∃": "\\exists ",
    "¬": "\\neg ",
    "⟨": "\\langle ",
    "⟩": "\\rangle ",
    "∧": "\\wedge ",
    "∨": "\\vee ",
    "⊕": "\\oplus ",
    "⊗": "\\otimes ",
    "⊙": "\\odot ",
    "∘": "\\circ ",
    "∥": "\\|",
    "∝": "\\propto ",
    "⌊": "\\lfloor ",
    "⌋": "\\rfloor ",
    "⌈": "\\lceil ",
    "⌉": "\\rceil ",
    "⟨": "\\langle ",
    "⟩": "\\rangle ",
    "′": "'",
    "″": "''",
    "√": "\\sqrt",
    "∑": "\\sum ",
    "∏": "\\prod ",
    "∫": "\\int ",
    "∮": "\\oint ",
    "⋯": "\\cdots ",
    "…": "\\ldots ",
    "ℓ": "\\ell ",
    "ℵ": "\\aleph ",
    "ℜ": "\\Re ",
    "ℑ": "\\Im ",
    # Greek lowercase
    "α": "\\alpha ",
    "β": "\\beta ",
    "γ": "\\gamma ",
    "δ": "\\delta ",
    "ε": "\\varepsilon ",
    "ϵ": "\\epsilon ",
    "ζ": "\\zeta ",
    "η": "\\eta ",
    "θ": "\\theta ",
    "ϑ": "\\vartheta ",
    "ι": "\\iota ",
    "κ": "\\kappa ",
    "λ": "\\lambda ",
    "μ": "\\mu ",
    "ν": "\\nu ",
    "ξ": "\\xi ",
    "π": "\\pi ",
    "ρ": "\\rho ",
    "σ": "\\sigma ",
    "τ": "\\tau ",
    "υ": "\\upsilon ",
    "φ": "\\phi ",
    "ϕ": "\\phi ",
    "χ": "\\chi ",
    "ψ": "\\psi ",
    "ω": "\\omega ",
    # Greek uppercase
    "Γ": "\\Gamma ",
    "Δ": "\\Delta ",
    "Θ": "\\Theta ",
    "Λ": "\\Lambda ",
    "Ξ": "\\Xi ",
    "Π": "\\Pi ",
    "Σ": "\\Sigma ",
    "Φ": "\\Phi ",
    "Ψ": "\\Psi ",
    "Ω": "\\Omega ",
    # Blackboard bold
    "ℚ": "\\mathbb{Q}",
    "ℤ": "\\mathbb{Z}",
    "ℝ": "\\mathbb{R}",
    "ℂ": "\\mathbb{C}",
    "ℕ": "\\mathbb{N}",
    # Ligatures (text normalization, not math commands)
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬀ": "ff",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
}

_EQ_NUMBER_RE = re.compile(r"^\s*[（(]\s*(\d+(?:\.\d+)*)\s*[)）]\s*$")
_EQ_NUMBER_INLINE_RE = re.compile(r"\s*[（(]\s*(\d+(?:\.\d+)*)\s*[)）]\s*$")


def latex_equation_number(latex: str) -> tuple[str, str | None]:
    """Split a trailing ``(1.20)`` / ``（1.20）`` equation number off a formula.

    Equation numbers are typeset separately in the PDF and often land inside the
    formula block; they become ``\\tag{1.20}`` instead of part of the math.
    """
    if not latex:
        return latex, None
    lines = latex.rstrip().split("\n")
    if lines:
        match = _EQ_NUMBER_RE.match(lines[-1])
        if match:
            return "\n".join(lines[:-1]).rstrip(), match.group(1)
        inline = _EQ_NUMBER_INLINE_RE.search(lines[-1])
        if inline and inline.start() > 0:
            lines[-1] = lines[-1][: inline.start()].rstrip()
            return "\n".join(lines).rstrip(), inline.group(1)
    return latex, None


_MATH_ALNUM_RANGES = (
    (0x1D400, 0x1D7CB),  # bold/italic/script/fraktur/double-struck/sans/mono
    (0x1D7CE, 0x1D7FF),  # math digits
    (0x210E, 0x210E),  # PLANCK CONSTANT (italic h)
)


def normalize_math_alphanumerics(text: str) -> str:
    """Map Unicode math alphanumerics (𝑅, 𝑖, 𝜎, 𝟏) back to ASCII letters.

    LaTeX-produced PDFs store variables in the Mathematical Alphanumeric
    Symbols block. NFKC folds them to plain ASCII, which is what downstream
    LaTeX wrapping and substring tests expect. Only that block is normalized so
    unrelated compatibility characters in prose are untouched.
    """
    if not text:
        return text
    if not any(0x1D400 <= ord(ch) <= 0x1D7FF or ord(ch) == 0x210E for ch in text):
        return text
    out: list[str] = []
    for ch in text:
        cp = ord(ch)
        if any(lo <= cp <= hi for lo, hi in _MATH_ALNUM_RANGES):
            out.append(unicodedata.normalize("NFKC", ch))
        else:
            out.append(ch)
    return "".join(out)


_GREEK_CMDS = {v.strip() for v in CHAR_MAP.values() if v.strip().startswith("\\") and "a" <= v.strip()[1:2] <= "z"}

# Strong math signals — presence of any of these marks a span as formula
_STRONG_SIGNALS = set("∈∉∋·×→↦≤≥⩽⩾≠≈≃≅≡∼±∓≫≪∂∆∇∞⊆⊂⊇⊃∪∩∖∅∀∃¬∧∨⊕⊗⊙∘∥∝⌊⌋⌈⌉⟨⟩√∑∏∫∮⋯•−ℚℤℝℂℕ")
_GREEK = set("αβγδεϵζηθϑικλμνξπρστυφϕχψωΓΔΘΛΞΠΣΦΨΩ")

# Words that stay whole as subscripts (Γglobal → \Gamma_{global})
_KNOWN_SUB_WORDS = {
    "global",
    "tors",
    "tor",
    "max",
    "min",
    "sup",
    "inf",
    "ker",
    "coker",
    "rank",
    "red",
    "new",
    "free",
    "triv",
    "even",
    "odd",
    "reg",
    "sing",
    "crit",
    "alg",
    "Hom",
    "End",
    "Aut",
    "Gal",
    "Ext",
    "Spec",
    "eff",
    "loc",
    "vir",
    "top",
}

# base+run combos that are NOT subscripts (differentials etc.)
_NO_SUBSCRIPT = {"dx", "dy", "dt", "du", "dv", "dw", "dz", "dr", "ds", "dA", "dV"}

# Two-letter English words that must not be treated as variables
_STOP2 = {
    "in",
    "is",
    "it",
    "we",
    "an",
    "or",
    "of",
    "to",
    "be",
    "by",
    "on",
    "at",
    "as",
    "if",
    "so",
    "no",
    "do",
    "up",
    "us",
    "he",
    "am",
    "me",
    "my",
    "go",
    "In",
    "Is",
}

_MATH_TOKEN_RE = re.compile(
    r"^[\(\)\[\]\{\}0-9,;:!?.'+*/=_<>|\\^−-]*$"  # pure punctuation/digits
    r"|[A-Za-z][A-Za-z0-9]*[_{(\[\\|=+*/<>^-]"  # identifier with math tail
    r"|[_{(\[\\|=+*/<>-][A-Za-z0-9]*"  # math lead then identifier
    r"|[A-Za-z]{1,2}[0-9]{0,2}[\)\]\}]"  # short identifier closed by paren: x) Dv)
    r"|[PQR][a-z0-9]{1,2}\b"  # CMEX big-operator artifact token: Pk Qj
)

_PROSE_WORD_RE = re.compile(r"^[A-Za-z]{2,}$")
_COMMON_PROSE = {
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "from",
    "have",
    "has",
    "are",
    "was",
    "were",
    "all",
    "any",
    "each",
    "every",
    "such",
    "let",
    "then",
    "when",
    "where",
    "which",
    "while",
    "proof",
    "theorem",
    "lemma",
    "corollary",
    "proposition",
    "definition",
    "remark",
    "example",
    "section",
    "figure",
    "table",
    "equation",
    "find",
    "show",
    "shows",
    "shown",
    "given",
    "gives",
    "follows",
    "note",
    "also",
    "thus",
    "hence",
    "therefore",
    "since",
    "because",
    "implies",
    "we",
    "is",
    "in",
    "it",
    "an",
    "or",
    "of",
    "to",
    "be",
    "by",
    "on",
    "at",
    "as",
    "if",
    "so",
}


def _is_math_token(tok: str) -> bool:
    t = tok.strip()
    if not t:
        return False
    if _MIXED_CASE_ACRONYM_RE.fullmatch(t):
        return True
    if any(c in _STRONG_SIGNALS or c in _GREEK for c in t):
        return True
    if _MATH_TOKEN_RE.search(t):
        return True
    # single-letter variable (optionally with trailing punctuation/close paren)
    core = t.strip(".,;:!?)]}")
    if len(core) == 1 and core.isalpha() and core not in _STOP2:
        return True
    # word containing digits (X1, n0, L2, …)
    if any(ch.isdigit() for ch in t) and any(ch.isalpha() for ch in t):
        return True
    return False


def _is_prose_token(tok: str) -> bool:
    t = tok.strip(".,;:!?()[]\"'")
    if not t:
        return False
    if _MIXED_CASE_ACRONYM_RE.fullmatch(t):
        return False
    if t in _STOP2 or t.lower() in _COMMON_PROSE:
        return True
    if not _PROSE_WORD_RE.match(t):
        return False
    return len(t) >= 4 and t.isalpha()


def _take_run(seg: str, i: int) -> tuple[str, int]:
    """Maximal alnum run starting at i (letters+digits mixed)."""
    j = i
    n = len(seg)
    while j < n and seg[j].isalnum() and seg[j] not in _GREEK:
        j += 1
    return seg[i:j], j


def _emit_subscript(out: list[str], run: str) -> None:
    """Render a subscript run: single char, letter+digit chains, known words."""
    if not run:
        return
    if run in _KNOWN_SUB_WORDS:
        out.append("_{" + run + "}")
        return
    if len(run) == 1:
        out.append("_" + run)
        return
    if len(run) >= 2 and run[0].isalpha():
        # letter + single alnum → {x_1} / {n_k}; extra letters appended raw
        out.append("_{" + run[0] + "_" + run[1] + "}")
        if len(run) > 2:
            out.append(run[2:])
        return
    out.append("_" + run)


_MIXED_CASE_ACRONYM_RE = re.compile(r"(?<![A-Za-z])(?:VaR|CVaR|CoVaR|YoY|QoQ|MoM)(?![A-Za-z])")


def _convert_segment(seg: str) -> str:
    """Core logic to convert a math-identified segment of Unicode into LaTeX."""
    if not seg.strip():
        return ""
    seg = normalize_math_alphanumerics(seg)
    out: list[str] = []
    i = 0
    n = len(seg)
    brace_depth = 0
    # Protect mixed-case finance acronyms (VaR, YoY, …) from subscript mangling.
    acronyms = {m.start(): m.group(0) for m in _MIXED_CASE_ACRONYM_RE.finditer(seg)}
    while i < n:
        if i in acronyms:
            token = acronyms[i]
            out.append(token)
            i += len(token)
            continue
        c = seg[i]
        prev_raw = seg[i - 1] if i > 0 else " "

        # combining solidus (≠-style): prefix previous token with \not
        if c == "̸":
            if out:
                out[-1] = "\\not" + out[-1]
            i += 1
            continue

        if c == "∂":
            run, j = _take_run(seg, i + 1)
            if run and len(run) == 1 and run in "xyzt0123456789":
                out.append("\\partial_" + run + " ")
                i = j
                continue

        mapped = CHAR_MAP.get(c)
        if mapped is not None:
            out.append(mapped)
            is_greek_cmd = mapped.strip() in _GREEK_CMDS and mapped.strip()[1:] in {
                "alpha",
                "beta",
                "gamma",
                "delta",
                "varepsilon",
                "epsilon",
                "zeta",
                "eta",
                "theta",
                "vartheta",
                "iota",
                "kappa",
                "lambda",
                "mu",
                "nu",
                "xi",
                "pi",
                "rho",
                "sigma",
                "tau",
                "upsilon",
                "phi",
                "chi",
                "psi",
                "omega",
                "Gamma",
                "Delta",
                "Theta",
                "Lambda",
                "Xi",
                "Pi",
                "Sigma",
                "Phi",
                "Psi",
                "Omega",
            }
            if is_greek_cmd:
                # Greek-letter subscript: adjacent alnum run (αn1 → \alpha_{n_1})
                run, j = _take_run(seg, i + 1)
                if run and (len(run) <= 2 or run in _KNOWN_SUB_WORDS or run[0].islower()):
                    after = seg[j] if j < n else " "
                    if after in " ,=+*/()[]<>|≤≥·×→∈':;." or j >= n:
                        _emit_subscript(out, run)
                        i = j
                        continue
            i += 1
            continue

        # bullet used as superscript marker in math (C•(E) → C^\bullet(E))
        if c == "•":
            if prev_raw.isalnum():
                out.append("^\\bullet ")
            else:
                out.append("\\bullet ")
            i += 1
            continue

        # CMEX artifact: P = ∑ when followed by a subscript char (Pk, P j)
        if c == "P" and not prev_raw.isalnum():
            nxt = seg[i + 1] if i + 1 < n else ""
            if nxt and (nxt.islower() or nxt.isdigit() or nxt in _GREEK):
                run, j = _take_run(seg, i + 1)
                after = seg[j] if j < n else " "
                if after in " ,=+*/()[]<>|≤≥·×→∈':;." or j >= n:
                    out.append("\\sum_")
                    if run[0] in _GREEK:
                        out.append(CHAR_MAP[run[0]].strip())
                        if len(run) > 1:
                            out.append("{" + run[1:] + "}")
                    elif len(run) >= 2:
                        out.append("{" + run[0] + "_" + run[1] + "}")
                        if len(run) > 2:
                            out.append(run[2:])
                    else:
                        out.append(run)
                    out.append(" ")
                    i = j
                    continue
            # ``P j`` with one space (limits extracted on adjacent line, re-joined)
            if nxt == " " and i + 2 < n and (seg[i + 2].islower() or seg[i + 2].isdigit()):
                run, j = _take_run(seg, i + 2)
                after = seg[j] if j < n else " "
                if len(run) <= 2 and (after in " ,=+*/()[]<>|≤≥·×→∈':;." or j >= n):
                    out.append("\\sum_")
                    if len(run) == 2:
                        out.append("{" + run[0] + "_" + run[1] + "}")
                    else:
                        out.append(run)
                    out.append(" ")
                    i = j
                    continue

        # Preserve structural braces (after ^, _, \, or TeX commands); only escape set notation
        if c == "{":
            is_structural = prev_raw in "^_\\" or (
                out and (out[-1].endswith("_") or out[-1].endswith("^") or out[-1].startswith("\\"))
            )
            if not is_structural:
                out.append("\\{ ")
            else:
                out.append("{")
                brace_depth += 1
            i += 1
            continue

        if c == "}":
            if brace_depth > 0:
                out.append("}")
                brace_depth -= 1
            else:
                out.append("\\} ")
            i += 1
            continue

        # Latin single-letter subscript: boundary + letter + subscript-looking
        # run (X1, a_nl, N_G). Single lowercase runs are products (gh) — skip.
        if c.isalpha() and (prev_raw in " (=+*/<>|,;:-" or prev_raw in _STRONG_SIGNALS):
            run, j = _take_run(seg, i + 1)
            after = seg[j] if j < n else " "
            # Parenthesised / standalone all-caps acronyms (TTM, ROE, ETF, PE)
            # are labels, not subscripts. Matrix-style (AB) math is rare here.
            acronym = (
                len(c + run) >= 2
                and len(c + run) <= 5
                and (c + run).isupper()
                and not any(ch.isdigit() for ch in c + run)
                and (prev_raw in " (" or j >= n)
                and (after in " (=:,;)" or j >= n)
            )
            if run and (c + run) not in _NO_SUBSCRIPT and prev_raw not in ")]" and not acronym:
                subscriptable = (
                    any(ch.isdigit() for ch in run)
                    or len(run) >= 2
                    or (len(run) == 1 and run.isupper())
                    or run in _KNOWN_SUB_WORDS
                )
                if subscriptable and (len(run) <= 2 or run in _KNOWN_SUB_WORDS):
                    after = seg[j] if j < n else " "
                    if after in " ,=+*/()[]<>|≤≥·×→∈':;." or j >= n:
                        out.append(c)
                        _emit_subscript(out, run)
                        i = j
                        continue

        out.append(c)
        i += 1

    s = "".join(out)
    # Convert fractions inside floor/ceil brackets: \lfloor p/3 \rfloor -> \lfloor \frac{p}{3} \rfloor
    s = re.sub(r"\\lfloor\s*([a-zA-Z0-9_+-]+)/([a-zA-Z0-9_+-]+)\s*\\rfloor", r"\\lfloor \\frac{\1}{\2} \\rfloor", s)
    s = re.sub(r"\\lceil\s*([a-zA-Z0-9_+-]+)/([a-zA-Z0-9_+-]+)\s*\\rceil", r"\\lceil \\frac{\1}{\2} \\rceil", s)
    # collapse triple middle dots into \cdots (refs prefer it over \cdot\cdot)
    s = re.sub(r"(\\cdot\s+){3}", "\\\\cdots ", s)
    s = re.sub(r"[ \t]+", " ", s).strip()
    s = s.strip(".,;: ")
    return s


def _wrap_math_segment(seg: str) -> str | None:
    """Convert *seg* to ``$...$`` while keeping trailing punctuation outside."""
    core = seg.rstrip(".,;:")
    tail = seg[len(core) :]
    if not core:
        return None
    latex = _convert_segment(core)
    if not latex:
        return None
    return f"${latex}${tail}"


def _wrap_line_math(line: str) -> str:
    """Detect math spans in one text line and wrap them in ``$...$``."""
    if not line.strip():
        return line
    # Numeric-only table cells (3% + 0.8 × 7% = 8.6%) are not display math;
    # a compact arithmetic equation like 1+1=2 still is.
    if (
        not re.search(r"[A-Za-z\u0370-\u03ff]", line)
        and ("%" in line or "×" in line)
        and len(re.findall(r"\d", line)) >= 3
    ):
        return line
    # CJK prose labels (市盈率=12.3x) are not LaTeX; converting them turns
    # Chinese characters into bogus subscripts. Leave such lines untouched.
    if re.search(r"[\u3400-\u9fff\uf900-\ufaff]", line):
        return line
    has_unicode_math = any(c in _STRONG_SIGNALS or c in _GREEK for c in line)
    if not has_unicode_math and "=" not in line:
        return line

    tokens = line.split(" ")
    n = len(tokens)
    math_flags = [_is_math_token(t) for t in tokens]
    prose_flags = [_is_prose_token(t) for t in tokens]

    # Whole-line equation: no prose tokens, at least two math tokens, and an
    # equals sign. Avoids half-wrapped results like ``$f(x) =$ ax + b``.
    if "=" in line and sum(math_flags) >= 2 and not any(prose_flags):
        wrapped = _wrap_math_segment(line)
        if wrapped:
            return wrapped

    spans: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if math_flags[i] and not prose_flags[i]:
            j = i
            has_strong = any(c in _STRONG_SIGNALS or c in _GREEK for c in tokens[i])
            while j < n:
                tok = tokens[j]
                if math_flags[j] and not prose_flags[j]:
                    if any(c in _STRONG_SIGNALS or c in _GREEK for c in tok):
                        has_strong = True
                    j += 1
                    continue
                if tok.strip(".,;:") in ("=", "+", "-", "/", "|", "(", ")", "[", "]", ","):
                    j += 1
                    continue
                break
            seg_tokens = tokens[i:j]
            seg = " ".join(seg_tokens).strip()
            if seg and (has_strong or "=" in seg) and len(seg) >= 2:
                spans.append((i, i + len(seg_tokens)))
                i += len(seg_tokens)
                continue
            i = j + 1
            continue
        i += 1

    if not spans:
        return line

    out: list[str] = []
    cursor = 0
    for a, b in spans:
        out.extend(tokens[cursor:a])
        wrapped = _wrap_math_segment(" ".join(tokens[a:b]))
        if wrapped:
            out.append(wrapped)
        else:
            out.extend(tokens[a:b])
        cursor = b
    out.extend(tokens[cursor:])
    return " ".join(out)


def wrap_math_spans(text: str) -> str:
    """Wrap text-layer math spans in ``$...$`` for MathTest visibility.

    Skips GFM table rows, existing display-math fences, HTML comments, and
    frontmatter so structured content is never disturbed.
    """
    if not text:
        return text
    # Fold Mathematical Alphanumeric Symbols (𝑅, 𝑖, 𝜎, 𝟏) to ASCII first: the
    # rest of the pipeline and the emitted LaTeX both expect plain characters.
    text = normalize_math_alphanumerics(text)
    text = text.replace(r"\geqslant", r"\ge").replace(r"\leqslant", r"\le")
    text = text.replace(". . .", r"\ldots").replace(". . .", r"\ldots")
    # Fast path: need at least one math signal or an equals sign
    if not any(c in _STRONG_SIGNALS or c in _GREEK for c in text) and "=" not in text:
        return text

    out_lines: list[str] = []
    in_display = False
    # Pre-join lines ending with an operator/connector so multi-line formulas
    # (``d(X1, X2) +`` / ``d(X2, X1) = 1``) form one span.
    raw_lines = text.split("\n")
    joined: list[str] = []
    buf = ""
    for ln in raw_lines:
        st = ln.strip()
        if st.startswith("|") or st.startswith("<!--") or st in ("$$", "---"):
            if buf:
                joined.append(buf)
                buf = ""
            joined.append(ln)
            continue
        buf = (buf + " " + st) if buf else st
        has_cjk = bool(re.search(r"[\u3400-\u9fff\uf900-\ufaff]", buf))
        looks_math = (
            any(c in _STRONG_SIGNALS or c in _GREEK for c in buf)
            or "=" in buf
            # Variable/equation lines (d(X1, X2) +) have digits but no strong
            # Unicode signal; join them only when no CJK prose is involved.
            or (not has_cjk and any(ch.isdigit() for ch in buf) and any(ch.isalpha() for ch in buf))
        )
        if looks_math and (re.search(r"[=+*/<>≤≥⩽⩾·×→-]$", buf) or re.search(r"[(\[]\s*[PQR]?$", buf)):
            continue
        joined.append(buf)
        buf = ""
    if buf:
        joined.append(buf)

    for line in joined:
        st = line.strip()
        if st == "$$":
            in_display = not in_display
            out_lines.append(line)
            continue
        if st.startswith("|") or st.startswith("<!--") or st.startswith("---"):
            out_lines.append(line)
            continue
        if in_display:
            out_lines.append(_convert_segment(line) if st else line)
            continue
        out_lines.append(_wrap_line_math(line))
    return "\n".join(out_lines)
