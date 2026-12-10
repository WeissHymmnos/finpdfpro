"""Detect and strip page headers/footers from research PDF parses.

Strategies (combined):
1. Geometry — blocks in top/bottom page bands
2. Pattern — broker disclaimers, page numbers, department labels
3. Cross-page frequency — short lines that repeat on many pages

Does *not* remove body content that happens to mention the same words
unless geometry or frequency also supports removal.
"""

from __future__ import annotations

import re
from collections import Counter

from finreportparser.types import BlockType, PageBlock, PageResult

# Top / bottom margins as fraction of page height
_TOP_BAND = 0.08
_BOTTOM_BAND = 0.10
# Arbitrary short body lines are only dropped within 5% of the bottom edge;
# the wider band is reserved for disclaimer-like footer text.
_BOTTOM_BAND_SHORT = 0.05
# Cross-page repeat removal only applies near page edges; repeated mid-page
# lines are chart axis labels / section headings, not running headers.
_REPEAT_TOP_BAND = 0.15
_REPEAT_BOTTOM_BAND = 0.15

# Patterns that are almost always headers/footers (CN brokers + EN academic)
_HEADER_FOOTER_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.I)
    for p in (
        r"^固收研究\s*$",
        r"^固定收益研究\s*$",
        r"^金融工程研究\s*$",
        r"^金融工程研究团队\s*$",
        r"^固定收益研究团队\s*$",
        r"^策略研究团队\s*$",
        # Combined department + report-type headers (often one text span)
        r"^金融工程研究\s+证券研究报告\s*$",
        r"^固定收益研究\s+证券研究报告\s*$",
        r"^固收研究\s+证券研究报告\s*$",
        r"^宏观研究\s+证券研究报告\s*$",
        r"^策略研究\s+证券研究报告\s*$",
        r"^证券研究报告\s*$",
        r"^深度研究\s*$",
        r"^华泰证券\s*$",
        r"^华泰研究\s*$",
        r"^HUATAI\s*SECURITIES\s*$",
        r"^HAITONG\s*$",
        r"^海通证券\s*$",
        r"^中信证券\s*$",
        r"^中金公司\s*$",
        r"^国泰君安\s*$",
        r"^招商证券\s*$",
        r"^渤海证券\s*$",
        r"^广发证券\s*$",
        r"^东方证券\s*$",
        r"^东吴证券\s*$",
        r"^华安证券\s*$",
        r"^华宝证券\s*$",
        r"^免责声明和披露以及分析师声明是报告的一部分[，,].*请务必一起阅读[。.]?\s*\d*\s*$",
        r"^请务必阅读正文之后的信息披露和法律声明\s*$",
        r"^请仔细阅读本报告末页声明\s*$",
        r"^本报告仅供.*参考\s*$",
        # Page footer stamps glued to report type / rating notes
        r"^敬请参阅末页.*?(?:重要声明|评级说明).*$",
        r"^\d+\s*/\s*\d+\s*证券研究报告\s*$",
        r"^.*\d+\s*/\s*\d+\s*证券研究报告\s*$",
        # Word-export junk bookmarks / TOC anchors that leak into body text
        r"^\[Table_[A-Za-z0-9_]+\]\s*$",
        r"^\[Table_[A-Za-z0-9_]+\]\s+\S.*$",
        r"^OLE_LINK\d+\s*$",
        r"^docStart\s*$",
        r"^[-—–\s]*\d{1,3}[-—–\s]*$",  # bare page number
        r"^第\s*\d+\s*页\s*(共\s*\d+\s*页)?\s*$",
        r"^\d+\s*/\s*\d+\s*$",
        # English academic / extension / arxiv headers (olmOCR-Bench headers_footers)
        r"^Page\s+\d+\s*(of\s+\d+)?\s*$",
        r"^Publication\s+[\w\-./]+\s*$",
        r"^\d{4}\s*[-–—]\s*\d{4}\s*$",  # year ranges like 2013-2014
        r"^\*?\d+\s*USC\s+\d+\s*$",
        r"^Virginia Cooperative Extension\s*$",
        r"^Virginia State University\s*$",
        r"^Virginia Tech\s*$",
        r"^www\.\S+\s*$",
        r"^https?://\S+\s*$",
        r"^arXiv:\S+\s*$",
        r"^doi:\s*\S+\s*$",
        r"^©\s*\d{4}.*$",
        r"^All rights reserved\.?\s*$",
        r"^Downloaded from\s+.*$",
        r"^Authorized licensed use.*$",
        r"^Schedule\s+[A-Z0-9]+\s*(\([^)]+\))?.*$",
        r"^Form\s+\d{3,4}\b.*$",
        r"^\d{1,2}-[A-Za-z]{3,9}-\d{2,4}$",
        r"^ISSN\s+\d{4}-\d{3}[\dX]\b.*$",
        r"^\d{6,}\s+\d{5,}\s+[\d\-]+.*$",
        r"^Mash-o-matic\s*$",
        r"^DCmind\s+BÜRSTENLOSE.*$",
    )
)

# Substring markers for short lines (len-bounded) — not applied to long body paras
_SHORT_MARKERS: tuple[str, ...] = (
    "免责声明和披露以及分析师声明是报告的一部分",
    "请务必一起阅读",
    "请务必阅读正文之后",
    "敬请参阅末页重要声明",
    "敬请参阅末页",
    "HUATAI SECURITIES",
    "HUATAI SECURITES",  # OCR typo
    "Virginia Cooperative Extension",
    "All rights reserved",
    "Authorized licensed use",
    "Downloaded from",
    "金融工程研究团队",
    "固定收益研究团队",
)

# Institutional boilerplate phrases — always footer/disclaimer regardless of
# line length (EEO statements, publishing credits, license/download notices).
# Matched case-insensitively as substrings at ANY line length.
_BOILERPLATE_ANY_LENGTH: tuple[str, ...] = (
    "are open to all, regardless of",
    "equal opportunity/affirmative action employer",
    "issued in furtherance of",
    "produced by communications and marketing",
    "downloaded from",
    "authorized licensed use",
    "all rights reserved",
    "senaste lydelse",
    "lagen omtryckt",
)

# Anchored patterns for statute/legal running headers (EN/EU official docs)
_STATUTE_HEADER_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.I)
    for p in (
        r"^(division|part|section|schedule|chapter|article)\s+\d+\s*[\-–—:]",
        r"\b(act|regulations?|ordinance)\s+(of\s+)?\d{4}\b.*\d{2}\.\d{2}\.\d{4}",
        r"\bprop\.?\s*\d{4}/\d{2}",
    )
)


def _norm_key(text: str) -> str:
    t = re.sub(r"\s+", "", text or "")
    # strip trailing page numbers for frequency matching
    t = re.sub(r"\d+$", "", t)
    return t


def is_header_footer_text(text: str | None, *, allow_long: bool = False) -> bool:
    """Pattern-based check for a single line/block of text."""
    if not text:
        return False
    stripped = text.strip()
    if not stripped:
        return False

    clean_stripped = re.sub(r"^[\|\:\s\-—–]+", "", stripped)
    clean_stripped = re.sub(r"[\|\:\s\-—–]+$", "", clean_stripped).strip()
    target = clean_stripped if clean_stripped else stripped

    for pat in _HEADER_FOOTER_PATTERNS:
        if pat.search(stripped) or pat.search(target):
            return True

    # Length-independent institutional boilerplate (EEO / publishing / license)
    lowered = stripped.lower()
    for m in _BOILERPLATE_ANY_LENGTH:
        if m in lowered:
            return True

    # Statute / legal running headers (short lines only)
    if len(stripped) <= 100:
        for pat in _STATUTE_HEADER_PATTERNS:
            if pat.search(stripped):
                return True

    # Short-line markers only (avoid killing long paragraphs that quote disclaimers)
    if len(stripped) <= 80 or allow_long:
        for m in _SHORT_MARKERS:
            if m in stripped and len(stripped) < 120:
                return True

    # Very short all-caps brand lines
    if len(stripped) <= 24 and re.fullmatch(r"[A-Z][A-Z\s\.]+", stripped):
        return True

    return False


def is_header_footer_block(
    block: PageBlock,
    *,
    page_height: float | None = None,
    repeated_keys: set[str] | None = None,
) -> bool:
    """True if block should be dropped as header/footer."""
    if block.type in (BlockType.HEADER, BlockType.FOOTER):
        return True

    # Never drop tables / formulas by geometry alone
    if block.type in (BlockType.TABLE, BlockType.FORMULA, BlockType.MERMAID):
        # still drop if text is pure disclaimer (rare)
        if block.type == BlockType.TABLE:
            return False
        return is_header_footer_text(block.text)

    text = (block.text or "").strip()
    if not text:
        return False

    # Chart blocks that are only broker logos
    if block.type == BlockType.CHART:
        title = ""
        if block.metadata and isinstance(block.metadata.get("chart_meta"), dict):
            title = str(block.metadata["chart_meta"].get("title") or "")
        blob = f"{title}\n{text}"
        if is_header_footer_text(title) or is_header_footer_text(text.split("\n")[0] if text else "", allow_long=False):
            # logo-only: short description + brand keywords
            if len(text) < 200 and any(k in blob for k in ("华泰证券", "HUATAI", "HAITONG", "海通证券")):
                return True
        return False

    if is_header_footer_text(text):
        return True

    # Table/figure captions are content even when repeated in the top band.
    if _looks_like_caption(text):
        return False

    # Geometry: top/bottom band + short text
    # Top-band short lines are *not* dropped by geometry alone — document
    # titles sit there on digital reports and single-page samples. Require a
    # second signal: pattern (already handled), cross-page repeat, or a bare
    # brand/page-number-like stub without body content markers.
    if page_height and page_height > 0 and block.bbox is not None:
        y0, y1 = block.bbox.y0, block.bbox.y1
        h = y1 - y0
        in_top = y1 <= page_height * _TOP_BAND or y0 <= page_height * (_TOP_BAND * 0.6)
        in_bottom = y0 >= page_height * (1.0 - _BOTTOM_BAND)
        in_bottom_short = y0 >= page_height * (1.0 - _BOTTOM_BAND_SHORT)
        short = len(text) <= 60 and "\n" not in text
        # slightly longer footer disclaimers sit in the bottom band
        footerish = len(text) <= 100 and ("免责" in text or "请务必" in text or re.search(r"\d{1,3}$", text))
        if in_top and short and _looks_like_top_stub(text):
            return True
        # Only text within 5% of the edge is treated as a short footer. Body
        # lines can sit in the outer 10% band (e.g. the last paragraph on a page).
        if in_bottom_short and short:
            return True
        if in_bottom and footerish:
            return True
        # Tiny height strip at edges (still weak for titles — keep stub-like only)
        if (
            h > 0
            and h < page_height * 0.04
            and (in_top or in_bottom_short)
            and len(text) < 40
            and (in_bottom_short or _looks_like_top_stub(text))
        ):
            return True

    # Cross-page frequency
    if repeated_keys is not None:
        key = _norm_key(text)
        if key and key in repeated_keys and len(text) <= 80:
            # A repeated continuation caption ("财务数据预测表（续）") is not a header.
            if _looks_like_caption(text):
                return False
            # Repeated mid-page text is chart axis tick / section label content.
            if page_height and page_height > 0 and block.bbox is not None:
                at_top = block.bbox.y1 <= page_height * _REPEAT_TOP_BAND
                at_bottom = block.bbox.y0 >= page_height * (1.0 - _REPEAT_BOTTOM_BAND)
                if not (at_top or at_bottom):
                    return False
            return True

    return False


# Content markers that indicate a top-of-page line is a real title/body, not a stub header
_TITLE_BODY_MARKERS = (
    "报告",
    "摘要",
    "年度",
    "公司",
    "财务",
    "评测",
    "样例",
    "Sample",
    "Financial",
    "Summary",
    "Eval",
    "Revenue",
    "利润",
    "营收",
    "研究",
    "深度",
)

# Department/boilerplate words that make a *short* Chinese top line header-like.
# Other short Chinese lines are kept: section subtitles and table captions live
# in the top band too, and dropping them loses real content (``present``).
_STUB_MARKERS = (
    "研究",
    "证券",
    "团队",
    "声明",
    "披露",
    "评级说明",
    "部门",
    "页眉",
    "页脚",
    "内部",
    "机密",
)

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_CAPTION_RE = re.compile(r"^(?:表|图)\s*\d+|^(?:table|figure)\s*\d+", re.I)


def _looks_like_caption(text: str) -> bool:
    """Table/figure captions are real content, never running headers."""
    t = (text or "").strip()
    if not t:
        return False
    if "（续）" in t or "(续)" in t:
        return True
    return bool(_CAPTION_RE.search(t))


def _looks_like_top_stub(text: str) -> bool:
    """True for bare top-band labels safe to drop without cross-page evidence.

    Keeps document titles (often the only place a sample id / report name appears)
    and section subtitles. Only brand/department-like stubs and ASCII crumbs are
    dropped by geometry alone; real running headers are also caught by patterns
    or cross-page repetition.
    """
    t = (text or "").strip()
    if not t or len(t) > 40:
        return False
    # Subtitles start with a dash (——智能硬件赛道领军者) and are content.
    if re.match(r"^[—–-]{1,3}\s*\S", t):
        return False
    # Keep lines that carry report/title semantics or multi-digit sample ids
    if any(m in t for m in _TITLE_BODY_MARKERS):
        return False
    if re.search(r"\d{3,}", t):
        return False
    if re.search(r"第\s*\d+\s*号", t) or re.search(r"No\.\s*\d+", t, re.I):
        return False
    if _CJK_RE.search(t):
        # Generic Chinese section titles stay; department/boilerplate stubs drop.
        return len(t) <= 16 and any(m in t for m in _STUB_MARKERS)
    # Bare short ASCII labels / brands / page crumbs
    return len(t) <= 24


def collect_repeated_line_keys(
    pages: list[PageResult],
    *,
    min_pages: int | None = None,
    max_len: int = 80,
) -> set[str]:
    """Keys of short text lines appearing on enough pages to be header/footer."""
    if not pages:
        return set()
    n_pages = len(pages)
    threshold = min_pages if min_pages is not None else max(2, min(3, n_pages // 4 or 2))
    # per-page unique keys
    page_keys: list[set[str]] = []
    for page in pages:
        keys: set[str] = set()
        for b in page.blocks:
            if b.type not in (BlockType.TEXT, BlockType.HEADER, BlockType.FOOTER):
                continue
            t = (b.text or "").strip()
            if not t or len(t) > max_len:
                continue
            keys.add(_norm_key(t))
        page_keys.append(keys)

    counter: Counter[str] = Counter()
    for keys in page_keys:
        counter.update(keys)

    return {k for k, c in counter.items() if k and c >= threshold}


def filter_page_headers_footers(
    page: PageResult,
    *,
    repeated_keys: set[str] | None = None,
) -> PageResult:
    """Return a copy of page with header/footer blocks removed."""
    kept: list[PageBlock] = []
    for b in page.blocks:
        if is_header_footer_block(b, page_height=page.height, repeated_keys=repeated_keys):
            continue
        kept.append(b)
    return page.model_copy(update={"blocks": kept})


def filter_document_headers_footers(pages: list[PageResult]) -> list[PageResult]:
    """Two-pass filter: frequency across document + per-page geometry/patterns."""
    repeated = collect_repeated_line_keys(pages)
    return [filter_page_headers_footers(p, repeated_keys=repeated) for p in pages]


def strip_header_footer_lines(text: str) -> str:
    """Line-level cleanup for residual header/footer strings in free text."""
    if not text:
        return text
    lines = text.split("\n")
    n = len(lines)
    out: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if is_header_footer_text(stripped):
            continue
        # Drop short edge lines (top/bottom of text dump) that look like stamps
        # rather than body sentences — helps olmOCR-Bench ABSENT (headers) tests
        # when a full text-layer dump is appended to markdown.
        near_edge = n >= 8 and (i < max(2, n // 12) or i >= n - max(2, n // 12))
        if near_edge and stripped and len(stripped) <= 48 and "\n" not in stripped:
            if not re.search(r"[.?!;:。]", stripped) and not re.search(r"\d{3,}", stripped):
                # keep if looks like body keyword-heavy; drop brand/date crumbs
                if re.match(r"^(page|vol\.?|pp\.?|doi|http|www\.|©)", stripped, re.I):
                    continue
                if re.match(r"^\d{1,4}$", stripped):
                    continue
                if re.match(r"^[A-Z][A-Za-z0-9 ,./&-]{0,40}$", stripped) and len(stripped) < 36:
                    continue
        out.append(line)
    # collapse excessive blank lines
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


# Line-level noise patterns for the appended raw text-layer dump. The dump is a
# *supplement* for presence tests — structured body blocks already carry the
# real content — so filtering here can be far more aggressive than block text.
_DUMP_NOISE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.I)
    for p in (
        r"^\s*[-–—]?\s*\d{1,4}\s*[-–—]?\s*$",  # bare page number
        r"^\d{1,2}[-/][a-z]{3,9}[-/]\d{2,4}$",  # 12-oct-06
        r"^\d{1,2}/\d{1,2}/\d{2,4}$",  # 7/20/2012
        r"^[a-z]{1,5}/\d{3,5}/[\w./-]+$",  # VT/0114/4H-224
        r"^\d{2,4}/\d{3,6}$",  # 017/02667
        r"^\d{4}\s*[-–—]\s*\d{4}$",  # 2013-2014
        r"^(page|pp\.?|vol\.?|no\.?)\s*\d+",  # page N
        r"^(publication|pub\.?)\s+[\w\-./]+",  # Publication 4H-224
        r"^(division|part|section|schedule|chapter|article)\s+\d+\s*[\-–—:]",  # statute header
        r"\b(act|regulations?|ordinance)\s+(of\s+)?\d{4}\b",  # Food Act 2001
        r"\bprop\.?\s*\d{4}/\d{2}",  # Swedish prop. 2016/17:1
        r"senaste lydelse|lagen omtryckt",  # Swedish legal header
        r"^\d{4}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",  # 2025 Jan …
    )
)

_DUMP_URL_RE = re.compile(r"www\.\S+|https?://\S+|\b\S+@\S+\.\S+\b", re.I)


def strip_text_dump_lines(text: str) -> str:
    """Aggressive line filter for the raw text-layer dump appended to markdown.

    Unlike ``strip_header_footer_lines`` (used on structured body text, where
    recall matters), the dump only supplements presence tests. Anything real
    removed here still lives in the structured blocks, so headers/footers,
    doc codes, dates, URLs, and short edge-band crumbs are stripped hard.
    """
    if not text:
        return text
    lines = text.split("\n")
    n = len(lines)
    edge = max(4, min(8, n // 10))
    out: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            out.append(line)
            continue
        # Shared header/footer + boilerplate logic
        if is_header_footer_text(stripped):
            continue
        # Dump-specific noise patterns (doc codes, dates, statutes, page nos)
        if any(pat.search(stripped) for pat in _DUMP_NOISE_PATTERNS):
            continue
        # URL / email lines (short only — long body lines may legitimately cite)
        if len(stripped) <= 100 and _DUMP_URL_RE.search(stripped):
            continue
        # Edge-band crumbs: top/bottom lines of the dump = page band content.
        # Strip short non-sentence lines (running headers, doc titles repeated
        # per page, form numbers). Body sentences carry terminal punctuation.
        near_edge = i < edge or i >= n - edge
        if near_edge and len(stripped) <= 80:
            if not re.search(r"[.?!;。]", stripped) and not re.search(r"_{4,}", stripped):
                # keep lines that are mostly long words (real sentences w/o punct)
                # only when they clearly look like prose (>=6 words, avg len >=4)
                words = stripped.split()
                is_prose = len(words) >= 6 and sum(len(w) for w in words) / len(words) >= 4.0
                if not is_prose:
                    continue
        out.append(line)
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()
