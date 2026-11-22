"""Face statements of credit institutions (Thông tư 49/2014/TT-NHNN forms B02/B03 TCTD).

Banks and finance companies report on credit-institution forms that have no
Circular 200 line codes: rows carry a Roman or Arabic section code, or none,
and one label can name two rows ("Cho vay khách hàng" is both the net section
and its gross sub-row). This module reads the face balance sheet and income
statement of such reports into ``FinancialFact`` records kept apart from the
Circular 200 facts:

- ``schema_family`` is ``credit_institution``; the existing answer paths do not
  see these facts (``src.retrieval.engine.answerable_facts``).
- ``line_code`` stays empty; the printed section code goes to ``printed_code``.
- ``bank_item`` is set only for rows whose label is in the explicit allowlist
  ``BANK_ITEMS`` and, where a label is shared, only when the row's position (and
  for loans the identity net = gross - provision) settles which row it is.
  Other rows keep no key. ``original_label`` is never changed.
- ``value`` is the cell read as printed (parentheses are negative) and
  ``raw_value_str`` the cell text. ``signed_value`` holds, for keyed rows only,
  the sign the row contributes to its total; ``sign_convention`` records how the
  income statement prints expenses. A printed value is never flipped in place.

Cells and documents that must not answer get a ``quality_flag``; suspicious
rows are flagged, not dropped. Restated comparatives are kept as their own
facts with their own report; this module picks no winner between reports.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from src.financial.schema import (
    SCHEMA_FAMILY_CREDIT_INSTITUTION,
    DocumentRecord,
    FinancialFact,
    TableRecord,
)
from src.financial.semantics import is_per_share_label, parse_unit_scale
from src.ingestion.fact_extractor import (
    GLUED_AMOUNT_REGEX,
    MIXED_GROUPING_REGEX,
    _per_share_unit,
    apply_document_unit_fallback,
    detect_unit_and_currency,
)
from src.ingestion.loader import TABLE_BLOCK_REGEX
from src.ingestion.table_parser import (
    TAG_CLEAN_REGEX,
    TR_REGEX,
    normalize_whitespace,
    parse_vietnamese_number,
)

# The 21 commercial banks and the finance company EVF in ViFinQA (owner decision
# 2026-11-19). Insurers and securities firms keep the Circular 200 path.
CREDIT_INSTITUTION_TICKERS = frozenset({
    "ABB", "ACB", "BAB", "BID", "CTG", "EIB", "EVF", "HDB", "KLB", "MBB", "MSB",
    "NAB", "NVB", "OCB", "SGB", "SHB", "SSB", "STB", "VAB", "VCB", "VIB", "VPB",
})

BALANCE_SHEET = "balance_sheet"
INCOME_STATEMENT = "income_statement"
CASH_FLOW = "cash_flow"
NOTES = "notes"
OFF_BALANCE_SHEET = "off_balance_sheet"
FACE_STATEMENTS = (BALANCE_SHEET, INCOME_STATEMENT)

# Quality flags set here. A flagged fact never answers; only one flag is stored,
# the first of FLAG_PRECEDENCE that applies.
INTERIM_REPORT = "interim_report"                  # quarterly or year-to-date report (K6)
DUPLICATE_DOCUMENT = "duplicate_document"          # second copy of an annual report already read
SCOPE_CONFLICT = "scope_conflict"                  # the pages print another scope than the file name
UNIT_CONFLICT = "unit_conflict"                    # the table's unit disagrees with the report's other tables
CARRIED_FORWARD_ROW = "carried_forward_row"        # a total repeated from the previous page
GLUED_NUMERIC_CELL = "glued_numeric_cell"          # several amounts in one OCR cell (K27); value NaN
AMBIGUOUS_NUMERIC_CELL = "ambiguous_numeric_cell"  # mixed separators in a full-đồng table
MALFORMED_NUMERIC_CELL = "malformed_numeric_cell"  # digit groups that are not thousands groups; value NaN
MISALIGNED_ROW = "misaligned_row"                  # an amount sits where the note number should be
FLAG_PRECEDENCE = (
    INTERIM_REPORT, DUPLICATE_DOCUMENT, SCOPE_CONFLICT, UNIT_CONFLICT, CARRIED_FORWARD_ROW,
    GLUED_NUMERIC_CELL, AMBIGUOUS_NUMERIC_CELL, MALFORMED_NUMERIC_CELL, MISALIGNED_ROW,
)

# How an income statement prints expenses.
EXPENSES_IN_PARENTHESES = "expenses_in_parentheses"
EXPENSES_POSITIVE = "expenses_positive"


def is_credit_institution(ticker: Optional[str]) -> bool:
    return bool(ticker) and ticker.upper() in CREDIT_INSTITUTION_TICKERS


def _fold(text: str) -> str:
    """Lower-case ASCII text for heading and header matching only (never stored)."""
    folded = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", folded).strip()


# ---------------------------------------------------------------------------
# Table grid: the OCR HTML with colspan and rowspan resolved.
# ---------------------------------------------------------------------------

_CELL_WITH_ATTRS = re.compile(r"<t[dh]([^>]*)>(.*?)</t[dh]>", re.DOTALL | re.IGNORECASE)
_SPAN = re.compile(r"\b(col|row)span\s*=\s*[\"']?(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class GridCell:
    text: str
    index: int      # position of the cell in TableRecord.rows[r], used in fact IDs
    anchor: bool    # True only in the cell's own row and first column


def table_grid(raw_html: str) -> Tuple[List[List[str]], List[List[Optional[GridCell]]]]:
    """Return the table's rows (same rule as ``TableRecord.rows``) and their span-resolved grid.

    Spans are resolved over every ``<tr>``, as a browser does; rows whose own
    cells are all empty are then dropped, exactly as ``parse_html_table`` drops
    them, so row and cell indexes match fact IDs.
    """
    all_rows: List[List[Tuple[str, int, int]]] = []
    for tr in TR_REGEX.findall(raw_html):
        cells = []
        for attrs, inner in _CELL_WITH_ATTRS.findall(tr):
            colspan = rowspan = 1
            for kind, number in _SPAN.findall(attrs):
                if kind.lower() == "col":
                    colspan = max(1, int(number))
                else:
                    rowspan = max(1, int(number))
            cells.append((normalize_whitespace(TAG_CLEAN_REGEX.sub("", inner)), colspan, rowspan))
        all_rows.append(cells)

    occupied: Dict[Tuple[int, int], GridCell] = {}
    for r, cells in enumerate(all_rows):
        col = 0
        for index, (text, colspan, rowspan) in enumerate(cells):
            while (r, col) in occupied:
                col += 1
            for dr in range(rowspan):
                for dc in range(colspan):
                    occupied[(r + dr, col + dc)] = GridCell(text, index, dr == 0 and dc == 0)
            col += colspan
    kept_rows, grid = [], []
    for r, cells in enumerate(all_rows):
        if not cells or not any(text for text, _, _ in cells):
            continue
        width = max((c for (row, c) in occupied if row == r), default=-1) + 1
        kept_rows.append([text for text, _, _ in cells])
        grid.append([occupied.get((r, c)) for c in range(width)])
    return kept_rows, grid


# ---------------------------------------------------------------------------
# Statement headings.
# ---------------------------------------------------------------------------

# B02/TCTD is the balance sheet, B03 the income statement, B04 the cash flow and
# B05 the notes; "-HN" marks the consolidated form. (Circular 200 numbers them differently.)
_FORM_CODE = re.compile(r"\bb\s?0?([2-5])\s?a?\s?tctd(?:\s?(hn))?\b")
_FORM_STATEMENT = {"2": BALANCE_SHEET, "3": INCOME_STATEMENT, "4": CASH_FLOW, "5": NOTES}
_TITLES = (
    (BALANCE_SHEET, re.compile(r"^(?:bang can doi ke toan|bao cao tinh hinh tai chinh)\b")),
    (INCOME_STATEMENT, re.compile(r"^bao cao ket qua (?:hoat dong|kinh doanh)\b")),
    (CASH_FLOW, re.compile(r"^bao cao lu ?u chuyen tien\b")),
    (NOTES, re.compile(r"^thuyet minh bao cao tai chinh\b")),
)
_OFF_BALANCE = re.compile(r"\bngoai (?:bang can doi|bao cao tinh hinh tai chinh)\b")


@dataclass(frozen=True)
class StatementSignal:
    statement: str
    from_title: bool
    scope: Optional[str] = None


def _title_scope(folded_title: str) -> Optional[str]:
    if re.search(r"\bhop nhat\b", folded_title):
        return "consolidated"
    if re.search(r"\brieng\b", folded_title):
        return "separate"
    return None


def line_signals(line: str) -> List[StatementSignal]:
    """Statement titles and form codes on one line of prose."""
    text = _fold(line)
    if not text:
        return []
    if _OFF_BALANCE.search(text):
        return [StatementSignal(OFF_BALANCE_SHEET, True)]
    signals = [
        StatementSignal(_FORM_STATEMENT[m.group(1)], False, "consolidated" if m.group(2) else None)
        for m in _FORM_CODE.finditer(text)
    ]
    for statement, pattern in _TITLES:
        if pattern.match(text):
            signals.append(StatementSignal(statement, True, _title_scope(text)))
            break
    return signals


def _table_signals(rows: List[List[str]]) -> List[StatementSignal]:
    """Headings that OCR put inside a table without amounts (STB 2016 separate p13)."""
    signals = []
    for row in rows:
        for text in row:
            found = line_signals(text)
            if not any(s.from_title for s in found):
                folded = _fold(text)
                for statement, pattern in _TITLES:
                    if re.search(pattern.pattern.lstrip("^"), folded):
                        found.append(StatementSignal(statement, True, _title_scope(folded)))
                        break
            signals.extend(found)
    return signals


def heading_statement(signals: Sequence[StatementSignal]) -> Optional[str]:
    """The statement a table belongs to: the last title before it, else the last form code.

    OCR misreads form digits more often than title words (MBB 2024 consolidated
    p14 prints a cash-flow title above "B03/TCTD-HN"), so a title wins.
    """
    titles = [s for s in signals if s.from_title]
    chosen = titles or list(signals)
    return chosen[-1].statement if chosen else None


def content_scopes(signals: Iterable[StatementSignal]) -> Set[str]:
    """Scopes printed on the face statements: "hợp nhất" or "-HN" is consolidated, "riêng" separate.

    An empty set means the pages name no scope; two scopes mean they contradict each other.
    """
    return {s.scope for s in signals if s.scope}


# ---------------------------------------------------------------------------
# Header rows, column roles and periods.
# ---------------------------------------------------------------------------

_YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)")
_AMOUNT = re.compile(r"^\(?[-–]?\s?\d{1,3}(?:[.,\s]\d{3})+(?:,\d+)?\s?\)?[-–]?$")
_PERIOD_WORDS = re.compile(
    r"\b(so cuoi|so dau|cuoi nam|dau nam|cuoi ky|dau ky|nam nay|nam truoc|ky nay|ky truoc|luy ke)"
)
_QUARTER = re.compile(r"\bqu[ýí]\b")  # "quý"; folding would confuse it with "quỹ" (fund)
_HEADER_WORDS = re.compile(
    r"\b(thuyet ?minh|thuyet|minh|tm|chi tieu|stt|tai ngay|ngay|trieu|vnd|dong|ma so|khoan muc|"
    r"noi dung|trinh bay lai|cho nam|nam|so du|notes?)\b"
)
_NOTE_HEADER = re.compile(r"\bthuyet ?(?:minh)?\b|^tm$|\bnotes?\b")
_LABEL_HEADER = re.compile(r"\b(?:chi tieu|khoan muc|noi dung)\b")
_CODE_HEADER = re.compile(r"^(?:stt|ma so)$")
_CODE_CELL = re.compile(r"^(?:[IVXL]{1,6}|\d{1,2}|[A-Ha-h])(?:\.\d{1,2})?\.?$")
_OPENING_DATE = re.compile(r"(?<!\d)0?1\s?[/.\-]\s?0?1\s?[/.\-]\s?((?:19|20)\d\d)(?!\d)")
_PRIOR_PERIOD = re.compile(r"\b(?:nam truoc|ky truoc)")
_CURRENT_PERIOD = re.compile(r"\b(?:nam nay|ky nay)")
_CLOSING_DATE = re.compile(r"(?<!\d)31\s?[/.\-]\s?12\s?[/.\-]\s?((?:19|20)\d\d)(?!\d)")
# The same dates written out, on folded text: "ngày 31 tháng 12năm 2023" -> "ngay 31 thang 12nam 2023".
_CLOSING_DATE_WORDS = re.compile(r"(?<!\d)31\s*thang\s*12\s*nam\s*((?:19|20)\d\d)(?!\d)")
_OPENING_DATE_WORDS = re.compile(r"(?<!\d)0?1\s*thang\s*0?1\s*nam\s*((?:19|20)\d\d)(?!\d)")
_OPENING_WORDS = re.compile(r"\b(?:so dau|dau nam|dau ky|so du dau)")
_CLOSING_WORDS = re.compile(r"\b(?:so cuoi|cuoi nam|cuoi ky|so du cuoi)")


def _has_period(text: str) -> bool:
    return bool(_YEAR.search(text) or _PERIOD_WORDS.search(_fold(text)) or _QUARTER.search(text.lower()))


def is_header_row(texts: Sequence[str]) -> bool:
    """A row of column titles: no amount, and either a period title or only header words."""
    cells = [t for t in texts if t]
    if not cells or any(_AMOUNT.match(t) and not _YEAR.search(t) for t in cells):
        return False
    periods = sum(1 for t in cells if _has_period(t))
    words = sum(1 for t in cells if _YEAR.search(t) or _HEADER_WORDS.search(_fold(t)))
    return periods >= 1 or words == len(cells)


@dataclass(frozen=True)
class StatementLayout:
    width: int
    code_col: Optional[int]
    label_col: int
    note_col: Optional[int]
    value_cols: Tuple[int, ...]
    headers: Tuple[str, ...]
    header_rows: int


def _long_text(cell: Optional[GridCell]) -> bool:
    return bool(cell and cell.anchor and len(cell.text) >= 8 and re.search(r"[^\W\d_]{3}", cell.text))


def count_header_rows(grid: List[List[Optional[GridCell]]]) -> int:
    count = 0
    for row in grid[:3]:
        if not is_header_row([cell.text if cell else "" for cell in row]):
            break
        count += 1
    return count


def header_texts(grid: List[List[Optional[GridCell]]], header_rows: int) -> Tuple[str, ...]:
    """Column titles, joining the text of every header row above a column."""
    width = max(len(row) for row in grid[:header_rows])
    titles = []
    for col in range(width):
        parts: List[str] = []
        for row in grid[:header_rows]:
            cell = row[col] if col < len(row) else None
            if cell and cell.text and cell.text not in parts:
                parts.append(cell.text)
        titles.append(" ".join(parts))
    return tuple(titles)


def detect_layout(
    grid: List[List[Optional[GridCell]]], inherited: Optional[Tuple[str, ...]] = None,
) -> Optional[StatementLayout]:
    """Find the code, label, note and period columns of a face table.

    The column titles come from the table's own header rows or, for a page that
    continues a statement without repeating them, from ``inherited``. Titles
    narrower than the data rows are aligned to the right-hand columns, where the
    amounts are (MSB 2016 consolidated p8, KLB 2018 consolidated p8).
    """
    header_rows = count_header_rows(grid)
    if header_rows:
        titles = header_texts(grid, header_rows)
    elif inherited:
        titles = inherited
    else:
        return None
    data_rows = grid[header_rows:]
    if not data_rows:
        return None
    width = Counter(len(row) for row in data_rows).most_common(1)[0][0]
    shift = max(0, width - len(titles))
    width = max(width, len(titles))
    headers = tuple([""] * shift + list(titles))
    folded = [_fold(h) for h in headers]
    note_col = next(
        (i for i, f in enumerate(folded) if _NOTE_HEADER.search(f) and not _YEAR.search(headers[i])), None
    )
    value_cols = tuple(
        i for i, h in enumerate(headers)
        if i != note_col and _has_period(h) and not _LABEL_HEADER.search(folded[i])
    )
    if not value_cols:
        return None
    data = [row for row in data_rows if len(row) == width]
    counts = {col: sum(1 for row in data if _long_text(row[col])) for col in range(value_cols[0])}
    titled = [i for i in range(value_cols[0]) if _LABEL_HEADER.search(folded[i]) and counts.get(i)]
    if titled:
        label_col = titled[0]
    elif counts and max(counts.values()) > 0:
        label_col = max(counts, key=lambda col: (counts[col], -col))
    else:
        return None
    if label_col == note_col:
        note_col = None  # the note title sits above the labels (MSB 2016 separate p8)
    code_col = next((i for i in range(label_col) if _CODE_HEADER.match(folded[i])), None)
    if code_col is None and label_col > 0:
        candidate = label_col - 1
        codes = [row[candidate].text for row in data
                 if row[candidate] and row[candidate].anchor and row[candidate].text]
        if codes and sum(1 for text in codes if _CODE_CELL.match(text)) * 2 >= len(codes):
            code_col = candidate
    return StatementLayout(width, code_col, label_col, note_col, value_cols, headers, header_rows)


@dataclass(frozen=True)
class ColumnPeriod:
    year: Optional[int]
    kind: str  # closing, opening, annual, quarter, year_to_date, unknown


def column_period(header: str, statement: str, report_year: int) -> ColumnPeriod:
    """Fiscal year and kind of one value column.

    A balance at "01/01/2024", "Số đầu năm 2024" or "Số đầu năm" (in the 2024
    report) is the closing balance of the previous year, so its year is the
    earlier one; the column title is kept in ``period_label``.
    """
    folded = _fold(header)
    years = [int(y) for y in _YEAR.findall(header)]
    kind = "quarter" if _QUARTER.search(header.lower()) else ("year_to_date" if "luy ke" in folded else None)
    if kind:
        if years:
            return ColumnPeriod(years[-1], kind)
        return ColumnPeriod(report_year - 1 if _PRIOR_PERIOD.search(folded) else report_year, kind)
    if statement == BALANCE_SHEET:
        return _balance_period(header, folded, years, report_year)
    if years:
        return ColumnPeriod(years[-1], "annual")
    if _PRIOR_PERIOD.search(folded):
        return ColumnPeriod(report_year - 1, "annual")
    if _CURRENT_PERIOD.search(folded):
        return ColumnPeriod(report_year, "annual")
    return ColumnPeriod(None, "unknown")


def _balance_period(header: str, folded: str, years: List[int], report_year: int) -> ColumnPeriod:
    """Fiscal year of a balance-sheet column; no period when its title contradicts itself.

    A title naming both an opening and a closing balance has no period. An explicit
    date sets the year (31/12/Y is fiscal year Y, 01/01/Y is Y-1); a year printed
    with opening wording and no date ("Số đầu năm 2024") is the year before it.
    When the dates, or a date and the wording's year, give different fiscal years,
    the column has no period.
    """
    opening_words = bool(_OPENING_WORDS.search(folded))
    closing_words = bool(_CLOSING_WORDS.search(folded))
    if opening_words and closing_words:
        return ColumnPeriod(None, "unknown")
    dated: List[Tuple[int, str]] = []  # (fiscal year, kind) of each explicit date
    for pattern, text, shift, kind in (
        (_OPENING_DATE, header, 1, "opening"), (_OPENING_DATE_WORDS, folded, 1, "opening"),
        (_CLOSING_DATE, header, 0, "closing"), (_CLOSING_DATE_WORDS, folded, 0, "closing"),
    ):
        dated.extend((int(m.group(1)) - shift, kind) for m in pattern.finditer(text))
    bare = list(years)
    for fiscal_year, kind in dated:
        printed = fiscal_year + (1 if kind == "opening" else 0)
        if printed in bare:
            bare.remove(printed)
    fiscal_years = {fiscal_year for fiscal_year, _ in dated}
    if bare:
        fiscal_years.add(bare[-1] - 1 if opening_words else bare[-1])
    if len(fiscal_years) > 1:
        return ColumnPeriod(None, "unknown")
    if opening_words or closing_words:
        kind = "opening" if opening_words else "closing"
        fiscal_year = fiscal_years.pop() if fiscal_years else (report_year - 1 if opening_words else report_year)
        return ColumnPeriod(fiscal_year, kind)
    if fiscal_years:
        kinds = {kind for _, kind in dated}
        return ColumnPeriod(fiscal_years.pop(), "opening" if kinds == {"opening"} else "closing")
    return ColumnPeriod(None, "unknown")


# ---------------------------------------------------------------------------
# Units.
# ---------------------------------------------------------------------------

_ENGLISH_SCALE = re.compile(
    r"(?<![^\W\d_])vn[dđ]\s*'?\s*(million|billion)\b|\b(million|billion)\s*vn[dđ]\b", re.IGNORECASE
)


def table_unit(prose: str, header_text: str) -> Optional[str]:
    """The unit a face table states in its column titles or in the prose above it.

    English titles ("31/12/2018VND million", VIB 2018 consolidated p8) put the
    scale after the currency, which the Circular 200 detector reads as plain
    đồng. A detected text that names no currency is not used (K36 guard).
    """
    english = _ENGLISH_SCALE.search(header_text)
    if english:
        return "triệu VND" if (english.group(1) or english.group(2)).lower() == "million" else "tỷ VND"
    unit, _ = detect_unit_and_currency(prose, header_text=header_text)
    if unit and re.search(r"\b(?:dong|vnd)\b", _fold(unit)):
        return unit
    return None


# ---------------------------------------------------------------------------
# Labels and the bank item allowlist.
# ---------------------------------------------------------------------------

_LABEL_CODE_PREFIX = re.compile(
    r"^\s*((?:[IVXL]{1,6}|[A-D]|\d{1,2}|[a-h])(?:\s?\.\s?\d{1,2}|\s\d{1,2}(?=\s))?)(?:\s*[.)]\s*|\s+)(?=\S)"
)
_BULLET_PREFIX = re.compile(r"^\s*[-–•▪■+*]\s*")


def split_label_code(label: str) -> Tuple[Optional[str], str]:
    """Return (printed code, rest) for a label that starts with its section code ("X.1 Chi phí ...")."""
    match = _LABEL_CODE_PREFIX.match(label)
    if not match:
        return None, label
    return match.group(1), label[match.end():]


def bank_label_key(label: str) -> str:
    """Normalise a label for the allowlist: entities, case, spacing and a leading code only."""
    text = unicodedata.normalize("NFC", html.unescape(label))
    text = _BULLET_PREFIX.sub("", text)
    _, text = split_label_code(text)
    text = re.sub(r"\s+", " ", text.casefold())
    return text.strip(" .:;*-")


@dataclass(frozen=True)
class BankItem:
    key: str
    statement: str
    labels: Tuple[str, ...]
    fallback_labels: Tuple[str, ...] = ()  # used only when no row in the statement has a primary label
    kind: str = "amount"                    # amount | expense | contra_asset


CUSTOMER_LOANS = "customer_loans"  # one label for two rows; split by _loans_split
CUSTOMER_LOANS_NET = "customer_loans_net"
CUSTOMER_LOANS_GROSS = "customer_loans_gross"

# Every label below was read in the ViFinQA bank reports. OCR misspellings are
# listed one by one and nothing is matched by similarity; look-alikes such as
# "Tiền gửi của các TCTD khác" (a liability) are absent on purpose.
BANK_ITEMS: Tuple[BankItem, ...] = (
    BankItem("deposits_at_other_credit_institutions", BALANCE_SHEET, (
        "Tiền gửi tại các tổ chức tín dụng khác", "Tiền gửi tại các TCTD khác", "Tiền gửi tại TCTD khác",
        "Tiền gửi tại các tổ chức tin dụng khác", 'Tiền gửi tại các tổ chức tín dụng ("TCTD") khác',
        "Tiền gửi tại các tổ chức tín dụng (“TCTD”) khác", 'Tiền gửi tại các tổ chức tin dụng ("TCTD") khác',
        'Tiền gửi tại các tổ chức tín dụng ("TCTD")khác',
    )),
    BankItem(CUSTOMER_LOANS, BALANCE_SHEET, ("Cho vay khách hàng",)),
    BankItem("customer_loan_loss_provision", BALANCE_SHEET, (
        "Dự phòng rủi ro cho vay khách hàng", "Dư phòng rủi ro cho vay khách hàng",
        "Dự phòng rủi ro cho vay khách hàng (*)", "Dư phòng rút 10 cho vay khách hàng",
        "Dự phòng rủi ro cho khách hàng",
    ), kind="contra_asset"),
    BankItem("fixed_assets", BALANCE_SHEET, (
        "Tài sản cố định", "Tài sân cố định", "Tải sản cố định", "Tài sán cố định",
        "Tài sản cố định (“TSCĐ”)", 'Tài sản cố định ("TSCĐ")', 'Tài sản cố định ("TSCD")',
    )),
    BankItem("intangible_fixed_assets", BALANCE_SHEET, (
        "Tài sản cố định vô hình", "Tải sản cố định vô hình", "Tài sân cố định vô hình", "Tài sán cố định vô hình",
    )),
    BankItem("total_assets", BALANCE_SHEET, (
        "TỔNG TÀI SẢN", "TỔNG TÀI SẢN CÓ", "TỔNG TẢI SẢN CÓ", "TỔNG TÀI SẢN CỐ", "TỔNG TẢI SẢN CỔ",
        "TỔNG TÀI SẢN CỔ", "TỔNG TẢI SẢN CỐ", "TỔNG TẢI SẢN", "TỔNG 1ÀI SẢN", "TỔNG TÀL SẢN",
    )),
    BankItem("customer_deposits", BALANCE_SHEET, ("Tiền gửi của khách hàng", "Tiên gửi của khách hàng")),
    BankItem("total_liabilities", BALANCE_SHEET, (
        "TỔNG NỢ PHẢI TRẢ", "TỔNG NỘ PHẢI TRẢ", "TỔNG NỘ PHẢI TRÀ", "TỔNG NỘ PHẢI TRÁ", "TÔNG NỘ PHÁI TRÀ",
        "TỔNG NỘ PHÁI TRẢ", "TỔNG NỘ' PHẢI TRẢ",
    )),
    BankItem("total_equity", BALANCE_SHEET, (
        "TỔNG VỐN CHỦ SỞ HỮU", "TỔNG VỐN CHỦ SỐ HỮU", "TỔNG VỐN CHỦ SỞ HỮ'U", "TÔNG VON CHU SÔ HÜU",
    ), fallback_labels=(
        "VỐN CHỦ SỞ HỮU", "VÔN CHỦ SỞ HỮU", "VỐN CHỦ SỐ HỮU", "VỐN CHỦ SO HỮU", "Vốn và các quỹ",
    )),
    BankItem("total_liabilities_and_equity", BALANCE_SHEET, (
        "TỔNG NỢ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", "TỔNG NỘ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU",
        "TỔNG NỘ PHẢI TRẢ VÀ VỐN CHỦ SỐ HỮU", "TỔNG NỘ PHẢI TRÀ VÀ VỐN CHỦ SỞ HỮU",
        "TỔNG NỘ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮ'U", "TỔNG NỘ PHẢI TRÁ VÀ VỐN CHỦ SỞ HỮU",
        "TÔNG NỘ PHÁI TRÀ VÀ VON CHU SÔ HÜU", "TỔNG NỘ PHẢI TRÀ VÀ VỐN CHỦ SỐ HỮU",
        "TỔNG NỘ PHÁI TRẢ VÀ VỐN CHỦ SỞ HỮU", "TỔNG NỘ PHẢI TRẢ VÀ VỐNCHỦ SỞ HỮU",
        "TỔNG NỘ PHẢI TRẢ VÀ VÒN CHỦ SỞ HỮU", "TỔNG NỘ PHẢI TRÀ, VỐN CHỦ SỞ HỮU",
        "TỔNG NỘ PHẢI TRẢ, VỐN CHỦ SỞ HỮU VÀ LỢI ÍCH CỔ ĐÔNG KHÔNG KIỂM SOÁT",
        "TỔNG NỘ PHẢI TRẢ, VỐN CHỦ SỞ HỮU VÀ LỢI ÍCH CỦA CỔ ĐÔNG KHÔNG KIỂM SOÁT",
        "TỔNG NỘ PHẢI TRẢ, VỐN CHỦ SỞ HỮU VÀ LỢI ICH CỦA CỔ ĐÔNG KHÔNG KIỂM SOÁT",
        "TỔNG NỘ' PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮ&", "TỔNG NỘ' PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮ'U",
        "TỔNG NỘ' PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", "TỔNG NỘ PHẢI TRẢ VÀ VÔN CHỦ SỐ HỮU",
        "TỔNG NỘ PHẢI TRÁ VÀ VÔN CHỦ SỞ HỮU",
    )),
    BankItem("interest_income", INCOME_STATEMENT, (
        "Thu nhập lãi và các khoản thu nhập tương tự", "Thu nhập lãi và các khoản thu nhập tương tư",
        "Thu nhập lài và các khoan thu nhập tương tự", "Thu nhập làu và các khoản thu nhập tương tự",
    )),
    BankItem("interest_expense", INCOME_STATEMENT, (
        "Chi phí lãi và các chi phí tương tự", "Chi phí lãi và các khoản chi phí tương tự",
        "Chỉ phí lãi và các chỉ phí tương tự", "Chỉ phí lãi và các chi phí tương tự",
        "Chi phí lãi và các chi phí tương tư", "Chụ phí lài và các chỉ phí tương tự",
        "Chỉ phí làu và các chỉ phí tương tự",
    ), kind="expense"),
    BankItem("net_interest_income", INCOME_STATEMENT, (
        "Thu nhập lãi thuần", "Thu nhập lài thuần", "Thu nhập lãi thuần (1-2)",
        "Thu nhập lãi và các khoản thu nhập tương tự thuần",
    )),
    BankItem("profit_before_provision", INCOME_STATEMENT, (
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chỉ phí dự phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tin dụng",
        "Lãi thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanhtrước chi phí dự phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chỉ phí dự phòng rủi ro tin dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước, chi phí dự phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanhtrước chỉ phí dự phòng rủi ro",
        "Lợi nhuận thuần từ hoạt động kinh doanhtrước chi phí dự phòng rủi ro",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chỉ phí dự phòng rủi ro",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chỉ phí dư phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng(I+II+III+IV+V+VI+VII - VIII)",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rãi ro tín dụng",
        "Lãi thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tin dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trướcchi phí dự phòng rủi ro tín dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trướcchi phí dự phòng rủi ro tin dụng",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước dự phòng rủi ro tín dụng",
    )),
    BankItem("credit_provision_expense", INCOME_STATEMENT, (
        "Chi phí dự phòng rủi ro tín dụng", "Chỉ phí dự phòng rủi ro tín dụng", "Chi phí dự phòng rủi ro",
        "Chi phí dự phòng rủi ro tin dụng", "Chỉ phí dự phòng rủi ro tin dụng", "Chỉ phí du phòng rủi ro tín dụng",
        "Chi phí dự phòng rãi ro tín dụng",
    ), fallback_labels=("Chi phí dự phòng cho vay khách hàng",), kind="expense"),
    BankItem("profit_before_tax", INCOME_STATEMENT, (
        "TỔNG LỢI NHUẬN TRƯỚC THUẾ", "Tổng lợi nhuận trước thuế (mang sang trang sau)",
        "Tổng lợi nhuận trước thuế(mang sang trang sau)", "Tổng lợi nhuận trước thuế (mang sang trang sau )",
        "Tổng lợi nhuận kế toán trước thuế (mang sang trang sau)",
        "Tổng lợi nhuận kế toán trước thuế (mang sang trang sau )",
        "Tổng lợi nhuận kế toán trước thuế(mang sang trang sau)",
        "TỔNG LỢI NHUẬN TRƯỚC THUÊ", "TỔNG LỢI NHUẠN TRƯỚC THUẾ", "Tổng (lỗ)/lợi nhuận trước thuế",
        "Tổng lợi nhuận trước thuế (IX-X)",
    )),
    BankItem("income_tax_expense", INCOME_STATEMENT, (
        "Tổng chi phí thuế thu nhập doanh nghiệp", "Tổng chi phí thuế TNDN", "Tổng chí phí thuế TNDN",
        "Tổng chỉ phí thuế TNDN",
    ), fallback_labels=(
        "Chi phí thuế thu nhập doanh nghiệp", "Chi phí thuế TNDN", "Chỉ phí thuế thu nhập doanh nghiệp",
        "Chỉ phí thuế TNDN", "Chi phí thuế thu nhập doanh nghiệp (“TNDN”)",
        'Chi phí thuế thu nhập doanh nghiệp ("TNDN")', "Chi phí thuế thu nhập doanh nghiệp (7+8)",
    ), kind="expense"),
    BankItem("profit_after_tax", INCOME_STATEMENT, (
        "LỢI NHUẬN SAU THUẾ", "Lợi nhuận sau thuế thu nhập doanh nghiệp", "Lợi nhuận sau thuế TNDN",
        "LỢI NHUẬN SAU THUÊ", "LỢI NHUẠN SAU THUẾ", "Lợi, nhuận sau thuế",
        "Lợi nhuận sau thuế thu nhập doanh nghiệp (XI-XII)", "LỢI NHUACIÓN SAU THUÊ",
    )),
)
BANK_ITEMS_BY_KEY = {item.key: item for item in BANK_ITEMS}
# Items the owner chose to make answerable in phase 2 (decision 2026-11-19); the
# other keys are read only so identity checks can run.
ANSWERABLE_BANK_ITEMS = frozenset({
    "customer_loan_loss_provision", "total_assets", CUSTOMER_LOANS_GROSS, "profit_after_tax",
    "profit_before_tax", "credit_provision_expense", "total_liabilities",
    "deposits_at_other_credit_institutions", "intangible_fixed_assets", "fixed_assets",
})
_LABEL_INDEX = {
    (item.statement, bank_label_key(label)): (item.key, rank)
    for item in BANK_ITEMS
    for rank, labels in ((0, item.labels), (1, item.fallback_labels))
    for label in labels
}
# A section and its first sub-row can print the same label; the sub-row is the item.
_SECTION_AND_SUBROW_ITEMS = frozenset({"deposits_at_other_credit_institutions"})
# A total brought forward from the previous page repeats the computed row.
_BROUGHT_FORWARD = re.compile(r"\(mang (?:s[aảạ]ng )?từ trang trước(?: sang)?\)")
_OPERATING_EXPENSE_LABELS = frozenset({"chi phí hoạt động", "tổng chi phí hoạt động", "chỉ phí hoạt động"})
_CASH_FLOW_ROW = re.compile(r"\b(?:nhan duoc|da tra|luu chuyen tien)\b")
_ROMAN_CODE = re.compile(r"^[IVXL]{1,6}$")


# ---------------------------------------------------------------------------
# Rows of a face table.
# ---------------------------------------------------------------------------

_NOTE_CELL = re.compile(r"^(?:[IVX]{1,4}\.)?\d{1,2}(?:\.\d{1,2}){0,2}(?:\s?\([a-z]\))?[a-z]?$", re.IGNORECASE)
_SPACE_GROUPED = re.compile(r"^\(?-?\d{1,3}(?: \d{3})+\)?$")
_NUMERIC_LOOKING = re.compile(r"^\(?[-–]?[\d\s.,]*\d[\d\s.,]*\)?$")


@dataclass
class StatementRow:
    table: TableRecord
    row_index: int
    label: str
    label_key: str
    printed_code: Optional[str]
    cells: List[Tuple[int, int, str]]  # (value column position, cell index, cell text)
    misaligned: bool = False
    opens_table: bool = False
    item: Optional[str] = None
    flag: Optional[str] = None


def _read_rows(
    table: TableRecord, grid: List[List[Optional[GridCell]]], layout: StatementLayout, start: int,
    diagnostics: Counter,
) -> List[StatementRow]:
    rows: List[StatementRow] = []
    for r in range(start, len(grid)):
        row = grid[r]
        # A row narrower or wider than the header lost or gained a cell on the left
        # (a code or note cell); its amounts stay right-aligned under the period columns.
        offset = layout.width - len(row)

        def at(col: Optional[int]) -> Optional[GridCell]:
            if col is None:
                return None
            source = col - offset
            cell = row[source] if 0 <= source < len(row) else None
            return cell if cell and cell.anchor else None

        label_cell, code_cell = at(layout.label_col), at(layout.code_col)
        label = label_cell.text if label_cell else ""
        code = code_cell.text if code_cell else ""
        if not label and _long_text(code_cell):
            label, code = code, ""
        cells = []
        for pos, col in enumerate(layout.value_cols):
            cell = at(col)
            if cell is not None and cell.text:
                cells.append((pos, cell.index, cell.text))
        if not label:
            if any(_parse_amount(text) is not None for _, _, text in cells):
                diagnostics["unlabelled_row_with_amounts"] += 1
            continue
        misaligned = False
        if offset:
            note = at(layout.note_col)
            if note is not None and note.text and not _NOTE_CELL.match(note.text):
                misaligned = True
            diagnostics["right_aligned_row"] += 1
        printed_code = None
        if code and _CODE_CELL.match(code):
            printed_code = code.rstrip(".")
        elif not code:
            printed_code, _ = split_label_code(label)
        rows.append(StatementRow(
            table, r, label, bank_label_key(label), printed_code, cells, misaligned,
            opens_table=not rows,
        ))
    return rows


# ---------------------------------------------------------------------------
# Amounts, item keys and signs.
# ---------------------------------------------------------------------------

def _parse_amount(text: str) -> Optional[float]:
    """Read a printed amount; a thousands separator written as a space is accepted."""
    if _SPACE_GROUPED.match(text.strip()):
        text = text.replace(" ", "")
    return parse_vietnamese_number(text)


def _cell_flag(text: str, whole_dong: bool) -> Optional[str]:
    """Flag a cell that holds several amounts, or one whose digit groups are broken."""
    if GLUED_AMOUNT_REGEX.fullmatch(text) or re.search(r"\d\s?\(\d", text):
        return GLUED_NUMERIC_CELL
    if whole_dong and MIXED_GROUPING_REGEX.fullmatch(text.strip("()-")):
        return AMBIGUOUS_NUMERIC_CELL
    bare = text.strip().strip("()-– ")
    if "." in bare and re.fullmatch(r"[\d.,]+", bare) and not re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", bare):
        # Dots must separate groups of three: "14.669.51" lost a digit (SGB 2020 separate p8),
        # "030141223.442" holds no reading at all (ABB 2022 consolidated p11).
        return MALFORMED_NUMERIC_CELL
    if _NUMERIC_LOOKING.match(text.strip()) and _parse_amount(text) is None:
        return MALFORMED_NUMERIC_CELL  # "55.344 259": separators mixed (NVB 2023 separate p9)
    return None


def _amounts(row: StatementRow) -> Dict[int, float]:
    """Readable, unflagged amounts of a row by value column position."""
    values = {}
    for pos, _, text in row.cells:
        if _cell_flag(text, whole_dong=False):
            continue
        value = _parse_amount(text)
        if value is not None:
            values[pos] = value
    return values


def _loans_split(rows: List[StatementRow], diagnostics: Counter) -> None:
    """Key the two "Cho vay khách hàng" rows as net and gross.

    The form prints the net section, then the gross sub-row, then the provision
    (VI, VI.1, VI.2). Both rows are keyed only when that order is printed and
    net = gross - |provision| holds, to one printed unit, in every column where
    the three amounts are readable, with at least one such column. Otherwise
    neither row gets a key.
    """
    for i in range(len(rows) - 2):
        first, second, provision = rows[i], rows[i + 1], rows[i + 2]
        if not (first.item == second.item == CUSTOMER_LOANS and provision.item == "customer_loan_loss_provision"):
            continue
        net, gross, prov = _amounts(first), _amounts(second), _amounts(provision)
        columns = [pos for pos in net if pos in gross and pos in prov]
        if columns and all(abs(net[pos] - (gross[pos] - abs(prov[pos]))) <= 1.0 for pos in columns):
            first.item, second.item = CUSTOMER_LOANS_NET, CUSTOMER_LOANS_GROSS
        else:
            diagnostics["customer_loans_identity_not_confirmed"] += 1
    for row in rows:
        if row.item == CUSTOMER_LOANS:
            row.item = None
            diagnostics["customer_loans_position_not_confirmed"] += 1


def _check_income_order(rows: List[StatementRow], diagnostics: Counter) -> None:
    """Drop the provision and tax keys when they are printed outside their place in the form."""
    position = {row.item: i for i, row in enumerate(rows) if row.item}
    for key, after, before in (
        ("credit_provision_expense", "profit_before_provision", "profit_before_tax"),
        ("income_tax_expense", "profit_before_tax", "profit_after_tax"),
    ):
        if key not in position:
            continue
        i = position[key]
        if (after in position and position[after] > i) or (before in position and position[before] < i):
            rows[i].item = None
            diagnostics[f"out_of_order_item:{key}"] += 1


def _is_section_and_subrow(rows: List[StatementRow], first: StatementRow, second: StatementRow) -> bool:
    """True when ``second`` is printed directly under ``first`` as its sub-row 1."""
    if rows.index(second) != rows.index(first) + 1:
        return False
    if first.printed_code is None and second.printed_code is None:
        return True  # label-first layouts print the section first (ABB 2025 consolidated p8)
    return bool(first.printed_code and _ROMAN_CODE.match(first.printed_code) and second.printed_code == "1")


def _is_repeated_on_next_page(first: StatementRow, second: StatementRow) -> bool:
    """True when ``second`` opens a later page with exactly the amounts of ``first``."""
    if second.table.page <= first.table.page or not second.opens_table:
        return False
    amounts = _amounts(first)
    return bool(amounts) and amounts == _amounts(second)


def assign_bank_items(rows: List[StatementRow], statement: str, diagnostics: Counter) -> None:
    """Set ``row.item`` from the allowlist; a key that two rows could take is given to neither."""
    for row in rows:
        if statement == INCOME_STATEMENT and _BROUGHT_FORWARD.search(row.label_key):
            row.flag = CARRIED_FORWARD_ROW
    candidates: Dict[str, List[Tuple[int, StatementRow]]] = {}
    for row in rows:
        if row.flag:
            continue
        hit = _LABEL_INDEX.get((statement, row.label_key))
        if hit:
            candidates.setdefault(hit[0], []).append((hit[1], row))
    for key, hits in candidates.items():
        if key == CUSTOMER_LOANS:
            for _, row in hits:
                row.item = key
            continue
        best = min(rank for rank, _ in hits)
        chosen = [row for rank, row in hits if rank == best]
        if len(chosen) == 2 and key in _SECTION_AND_SUBROW_ITEMS and _is_section_and_subrow(rows, *chosen):
            chosen = chosen[1:]  # EIB 2025: "III Tiền gửi tại các TCTD khác" then "1 Tiền gửi tại các TCTD khác"
        if len(chosen) == 2 and statement == INCOME_STATEMENT and _is_repeated_on_next_page(*chosen):
            chosen[1].flag = CARRIED_FORWARD_ROW  # SHB 2016 separate: the total repeated atop page 10
            chosen = chosen[:1]
        if len(chosen) == 1:
            chosen[0].item = key
        else:
            diagnostics[f"ambiguous_item:{key}"] += 1
    if statement == BALANCE_SHEET:
        _loans_split(rows, diagnostics)
    else:
        _check_income_order(rows, diagnostics)


def expense_sign_convention(rows: List[StatementRow]) -> Optional[str]:
    """How an income statement prints expenses, read from its interest and operating expense rows.

    Both are expenses in every period, so their printed sign shows the
    convention. When the rows disagree or are unreadable the convention is
    unknown (None) and expense rows get no signed value.
    """
    signs = set()
    for row in rows:
        if row.item == "interest_expense" or row.label_key in _OPERATING_EXPENSE_LABELS:
            signs.update(value < 0 for value in _amounts(row).values() if value != 0)
    if signs == {True}:
        return EXPENSES_IN_PARENTHESES
    if signs == {False}:
        return EXPENSES_POSITIVE
    return None


def signed_value(item: Optional[str], value: float, convention: Optional[str]) -> Optional[float]:
    """The amount with the sign it contributes to its total; None when that sign is not known.

    Expenses count negative: as printed when the statement prints them in
    parentheses, negated when it prints them as positive numbers. A loan-loss
    provision is always a deduction from loans. Other keyed rows keep the
    printed sign.
    """
    if item is None or value != value:  # NaN marks an unreadable cell
        return None
    kind = BANK_ITEMS_BY_KEY[item].kind if item in BANK_ITEMS_BY_KEY else "amount"
    if kind == "contra_asset":
        return -abs(value)
    if kind == "expense":
        if convention == EXPENSES_IN_PARENTHESES:
            return value
        if convention == EXPENSES_POSITIVE:
            return -value
        return None
    return value


# ---------------------------------------------------------------------------
# Documents.
# ---------------------------------------------------------------------------

@dataclass
class _Block:
    statement: str
    tables: List[Tuple[TableRecord, StatementLayout, Optional[str], str]] = field(default_factory=list)
    rows: List[StatementRow] = field(default_factory=list)
    closed: bool = False
    # table_id of a table whose unit was inherited -> table_id of the table that declared it
    unit_sources: Dict[str, str] = field(default_factory=dict)


@dataclass
class CreditInstitutionExtraction:
    document: DocumentRecord      # with schema_family set and, when needed, the scope read from the pages
    facts: List[FinancialFact]
    interim: bool
    diagnostics: Dict[str, int]


def _has_amount(rows: List[List[str]]) -> bool:
    return any(_AMOUNT.match(text) and not _YEAR.search(text) for row in rows for text in row)


def _table_blocks(
    pages: Sequence[Tuple[int, str]], tables_by_page: Dict[int, List[TableRecord]],
    report_year: int, diagnostics: Counter,
) -> Tuple[Dict[str, _Block], List[StatementSignal], bool]:
    """Walk the tables in page order and group the face balance sheet and income statement.

    Each table takes the statement named by the nearest heading before it on
    its page (or inside a table that holds only headings), or continues the
    previous table's statement. A statement ends when another one starts; the
    balance sheet also ends at its grand total, after which the off-balance-sheet
    items follow. One block per statement and document.
    """
    blocks = {statement: _Block(statement) for statement in FACE_STATEMENTS}
    signals_seen: List[StatementSignal] = []
    current: Optional[str] = None
    pending_titles: Optional[Tuple[str, ...]] = None
    interim = False

    def switch(statement: Optional[str]) -> None:
        nonlocal current, pending_titles
        if statement is not None and statement != current:
            if current in blocks:
                blocks[current].closed = True
            current = statement
            pending_titles = None

    for page_number, page_text in pages:
        tables = tables_by_page.get(page_number, [])
        previous_end = 0
        for index, match in enumerate(TABLE_BLOCK_REGEX.finditer(page_text)):
            prose = page_text[previous_end:match.start()]
            previous_end = match.end()
            signals = [signal for line in prose.splitlines() for signal in line_signals(line)]
            table = tables[index] if index < len(tables) else None
            if table is not None and not _has_amount(table.rows):
                signals.extend(_table_signals(table.rows))
            signals_seen.extend(s for s in signals if s.statement in FACE_STATEMENTS)
            switch(heading_statement(signals))
            if table is None or current not in blocks or blocks[current].closed:
                continue
            block = blocks[current]
            kept, grid = table_grid(table.raw_html)
            if kept != table.rows:
                diagnostics["grid_mismatch"] += 1
                continue
            header_rows = count_header_rows(grid)
            if grid and header_rows == len(grid):
                pending_titles = header_texts(grid, header_rows)  # titles printed as their own table
                continue
            # Titles taken from the previous table of the statement repeat its unit; they are not
            # a declaration of this table's own (titles printed as their own table are).
            titles_from_previous = not pending_titles and bool(block.tables)
            inherited = pending_titles or (block.tables[-1][1].headers if block.tables else None)
            layout = detect_layout(grid, inherited)
            pending_titles = None
            if layout is None:
                if _has_amount(table.rows):
                    diagnostics["table_without_layout"] += 1
                continue
            if not layout.header_rows:
                diagnostics["continued_table_layout"] += 1
            unit = table_unit(prose, " ".join(layout.headers))
            unit_status = "declared" if unit else "unknown"
            previous_id = block.tables[-1][0].table_id if block.tables else None
            if unit is None and block.tables and block.tables[-1][2]:
                unit, unit_status = block.tables[-1][2], "inferred"
                block.unit_sources[table.table_id] = block.unit_sources.get(previous_id, previous_id)
            elif (unit is not None and not layout.header_rows and titles_from_previous
                  and table_unit(prose, "") is None):
                # The unit was read only from the inherited titles: it votes once, for the table
                # that printed them, and follows that table's unit_conflict flag.
                block.unit_sources[table.table_id] = block.unit_sources.get(previous_id, previous_id)
            rows = _read_rows(table, grid, layout, layout.header_rows, diagnostics)
            if any(_CASH_FLOW_ROW.search(_fold(row.label)) for row in rows):
                diagnostics["cash_flow_table_skipped"] += 1  # its heading was lost (EIB 2020 separate p12)
                switch(CASH_FLOW)
                continue
            if any(column_period(layout.headers[col], current, report_year).kind in ("quarter", "year_to_date")
                   for col in layout.value_cols):
                interim = True
            kept_rows = []
            for row in rows:
                if _OFF_BALANCE.search(_fold(row.label)):
                    block.closed = True
                    break
                kept_rows.append(row)
                hit = _LABEL_INDEX.get((BALANCE_SHEET, row.label_key))
                if current == BALANCE_SHEET and hit and hit[0] == "total_liabilities_and_equity":
                    block.closed = True
                    break
            block.tables.append((table, layout, unit, unit_status))
            block.rows.extend(kept_rows)
    return blocks, signals_seen, interim


def _effective_document(doc: DocumentRecord, printed_scopes: Set[str]) -> Tuple[DocumentRecord, bool]:
    """Set the family, and the scope from the pages when the file name names none.

    Returns the record and whether the scope is in conflict: the pages print two
    scopes, or one that contradicts the file name. A conflict keeps the file
    name's scope (``other`` when it names none); no scope is chosen.
    """
    update = {"schema_family": SCHEMA_FAMILY_CREDIT_INSTITUTION}
    conflict = False
    if len(printed_scopes) > 1:
        conflict = True
    elif printed_scopes:
        printed_scope = next(iter(printed_scopes))
        if doc.statement_scope == "other":
            update.update(statement_scope=printed_scope, scope_source="content")
        elif doc.statement_scope != printed_scope:
            conflict = True
    return doc.model_copy(update=update), conflict


def extract_credit_institution_facts(
    doc: DocumentRecord, pages: Sequence[Tuple[int, str]], tables_by_page: Dict[int, List[TableRecord]],
) -> CreditInstitutionExtraction:
    """Read the face balance sheet and income statement of one credit-institution report."""
    diagnostics: Counter = Counter()
    blocks, signals, interim = _table_blocks(pages, tables_by_page, doc.year, diagnostics)
    document, scope_conflict = _effective_document(doc, content_scopes(signals))
    if scope_conflict:
        diagnostics["scope_conflict"] += 1
    facts: List[FinancialFact] = []
    for statement, block in blocks.items():
        assign_bank_items(block.rows, statement, diagnostics)
        convention = expense_sign_convention(block.rows) if statement == INCOME_STATEMENT else None
        layouts = {id(table): (layout, unit, status) for table, layout, unit, status in block.tables}
        for row in block.rows:
            layout, unit, unit_status = layouts[id(row.table)]
            facts.extend(_row_facts(document, statement, row, layout, unit, unit_status, convention, diagnostics))
    unit_sources = {table: source for block in blocks.values() for table, source in block.unit_sources.items()}
    facts = _flag_unit_conflicts(facts, unit_sources, diagnostics)
    facts = apply_document_unit_fallback(facts)
    if scope_conflict:
        facts = [with_flag(fact, SCOPE_CONFLICT) for fact in facts]
    if interim:
        facts = [with_flag(fact, INTERIM_REPORT) for fact in facts]
    return CreditInstitutionExtraction(document, facts, interim, dict(diagnostics))


def _row_facts(
    doc: DocumentRecord, statement: str, row: StatementRow, layout: StatementLayout,
    unit: Optional[str], unit_status: str, convention: Optional[str], diagnostics: Counter,
) -> List[FinancialFact]:
    facts = []
    if is_per_share_label(row.label):
        scale, status, final_unit = _per_share_unit(row.label, unit)
    else:
        scale, parsed_status, clean = parse_unit_scale(unit)
        status = unit_status if parsed_status == "declared" else "unknown"
        final_unit = clean if clean else unit
    whole_dong = status != "unknown" and scale == 1.0
    for pos, cell_index, text in row.cells:
        header = layout.headers[layout.value_cols[pos]]
        period = column_period(header, statement, doc.year)
        if period.year is None or not (doc.year - 2 <= period.year <= doc.year):
            diagnostics["column_without_period"] += 1
            continue
        flag = _cell_flag(text, whole_dong)
        value = _parse_amount(text)
        if flag in (GLUED_NUMERIC_CELL, MALFORMED_NUMERIC_CELL):
            value = float("nan")  # kept for provenance; the cell has no single reading
        elif value is None:
            continue  # text, not an amount
        flags = {flag, row.flag, MISALIGNED_ROW if row.misaligned else None}
        facts.append(FinancialFact(
            fact_id=f"{row.table.table_id}_r{row.row_index}_c{cell_index}",
            document_id=doc.document_id,
            ticker=doc.ticker,
            year=period.year,
            statement_scope=doc.statement_scope,
            page=row.table.page,
            table_id=row.table.table_id,
            row_id=f"{row.table.table_id}_r{row.row_index}",
            line_code=None,
            original_label=row.label,
            value=value,
            unit=final_unit,
            currency="VND",
            source_path=doc.source_path,
            period_label=header,
            statement_type=statement,
            unit_scale=scale,
            unit_status=status,
            report_year=doc.year,
            is_comparative=period.year != doc.year,
            quality_flag=next((f for f in FLAG_PRECEDENCE if f in flags), None),
            schema_family=SCHEMA_FAMILY_CREDIT_INSTITUTION,
            printed_code=row.printed_code,
            bank_item=row.item,
            sign_convention=convention,
            signed_value=signed_value(row.item, value, convention),
            raw_value_str=text,
        ))
    return facts


def with_flag(fact: FinancialFact, flag: str) -> FinancialFact:
    """Add a quality flag, keeping whichever of the old and new flag comes first in FLAG_PRECEDENCE."""
    current = fact.quality_flag
    if current is not None and (current not in FLAG_PRECEDENCE
                                or FLAG_PRECEDENCE.index(current) <= FLAG_PRECEDENCE.index(flag)):
        return fact
    return fact.model_copy(update={"quality_flag": flag})


def _flag_unit_conflicts(
    facts: List[FinancialFact], unit_sources: Dict[str, str], diagnostics: Counter,
) -> List[FinancialFact]:
    """Flag the tables of a report whose declared unit differs from its other face tables.

    A report prints its face statements in one unit. When one table declares
    another (NVB 2023 consolidated p12 "Đơn vị tính: Trên đồng Việt Nam", an OCR
    misreading of "Triệu"), the tables in the minority unit are flagged; with no
    majority every table in conflict is flagged. A table that printed no unit and
    took it, or the column titles that carry it, from a flagged table
    (``unit_sources``) is flagged too. Only units a table declares itself are
    counted, and amounts are never rescaled.
    """
    units_by_table: Dict[str, Set[str]] = {}
    for fact in facts:
        if (fact.unit_status == "declared" and fact.unit and fact.table_id not in unit_sources
                and not is_per_share_label(fact.original_label)):
            units_by_table.setdefault(fact.table_id, set()).add(fact.unit)
    count = Counter(unit for units in units_by_table.values() for unit in units)
    if len(count) <= 1:
        return facts
    ranked = count.most_common()
    majority = ranked[0][0] if ranked[0][1] > ranked[1][1] else None
    conflicting = {table for table, units in units_by_table.items() if units != {majority}}
    diagnostics["unit_conflict_table"] += len(conflicting)
    inherited = {table for table, source in unit_sources.items() if source in conflicting}
    if inherited:
        diagnostics["unit_conflict_inherited_table"] += len(inherited)
        conflicting |= inherited
    return [with_flag(fact, UNIT_CONFLICT) if fact.table_id in conflicting else fact for fact in facts]


def mark_duplicate_documents(extractions: Sequence[CreditInstitutionExtraction]) -> List[FinancialFact]:
    """Flag every copy after the first of an annual report read twice (``_1``/``_2`` files).

    Copies are reports of the same ticker, year and scope, interim reports
    excluded; the first by document_id is kept as it is. Values and provenance
    of the copies are not changed, so a value cannot be counted twice.
    """
    first_copy: Dict[Tuple[str, int, str], str] = {}
    duplicates: Set[str] = set()
    for extraction in sorted(extractions, key=lambda e: e.document.document_id):
        if extraction.interim:
            continue
        doc = extraction.document
        key = (doc.ticker, doc.year, doc.statement_scope)
        if key in first_copy:
            duplicates.add(doc.document_id)
        else:
            first_copy[key] = doc.document_id
    return [
        with_flag(fact, DUPLICATE_DOCUMENT) if extraction.document.document_id in duplicates else fact
        for extraction in extractions
        for fact in extraction.facts
    ]
