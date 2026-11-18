"""Financial fact extraction from structured table records.

Extracts candidate FinancialFact records with full provenance tracing back
to source documents, pages, tables, and rows.
"""

import re
from typing import List, Optional

from src.financial.schema import DocumentRecord, FinancialFact, TableRecord
from src.financial.semantics import (
    CASH_FLOW_ANCHOR_CODES,
    infer_statement_type,
    is_per_share_label,
    parse_unit_scale,
    statement_type_from_heading,
    statement_type_from_label,
)
from src.ingestion.loader import TABLE_BLOCK_REGEX
from src.ingestion.table_parser import (
    LINE_CODE_PATTERN,
    inspect_table_structure,
    parse_vietnamese_number,
)

UNIT_REGEX = re.compile(
    r"(?:\b[đd][ơo]n\s*v[ịi](?:\s*t[íi]nh)?|\b[đd]vt|\bcurrency\s+unit|\bunit|\bcurrency)"
    r"\s*:\s*([^\n<,;]+)",
    re.IGNORECASE,
)
SCALED_UNIT_REGEX = re.compile(
    r"(tỷ|ngàn|nghìn|nghin|triệu|triêu|trieu)\s*(?:vn[dđ]|đồng|dong)", re.IGNORECASE
)
THOUSAND_SUFFIX_REGEX = re.compile(r"vn[dđ]\s*(?:['’]|&#x27;|&#39;|&#x2019;)\s*000", re.IGNORECASE)
BASE_UNIT_REGEX = re.compile(r"(?<![^\W\d_])(?:vn[dđ]|đồng|dong)", re.IGNORECASE)
STANDALONE_UNIT_REGEX = re.compile(
    r"^\W*(?:(?:tỷ|ngàn|nghìn|nghin|triệu|triêu|trieu)\s+)?(?:vn[dđ]|đồng việt nam|đồng)\W*$",
    re.IGNORECASE | re.MULTILINE,
)
SCALE_NAMES = {
    "tỷ": "tỷ VND",
    "ngàn": "nghìn VND",
    "nghìn": "nghìn VND",
    "nghin": "nghìn VND",
    "triệu": "triệu VND",
    "triêu": "triệu VND",
    "trieu": "triệu VND",
}
CURRENCY_REGEX = re.compile(r"\b(VND|USD|đồng|dong)\b", re.IGNORECASE)
YEAR_REGEX = re.compile(r"\b(19\d\d|20\d\d)\b")
SECTION_MARKER_MAX_LENGTH = 3
AFTER_RESTATEMENT_REGEX = re.compile(r"(?:sau|đã)\s*điều\s*chỉnh", re.IGNORECASE)
NOTE_CELL_REGEX = re.compile(r"^\d{1,2}(?:\.\d{1,2})?[a-z]?$", re.IGNORECASE)
MIN_AMOUNT_DIGITS = 7
RESTATEMENT_COLUMN_REGEX = re.compile(r"(?<!sau )(?<!đã )điều\s*chỉnh", re.IGNORECASE)
PRIOR_PERIOD_REGEX = re.compile(
    r"\b(năm\s*trước|số\s*đầu\s*năm|đầu\s*kỳ|trước)\b", re.IGNORECASE
)
LABEL_DONG_REGEX = re.compile(r"\(\s*(?:vn[dđ]|đồng)", re.IGNORECASE)
_GROUPED_AMOUNT = r"[0-9]{1,3}(?:\.[0-9]{3})+"
_GROUPED_TOKEN = rf"(?:{_GROUPED_AMOUNT}|\({_GROUPED_AMOUNT}\))"
GLUED_AMOUNT_REGEX = re.compile(rf"[-–—]?{_GROUPED_TOKEN}(?:\s*{_GROUPED_TOKEN})+[-–—]?")
MIXED_GROUPING_REGEX = re.compile(r"[0-9]{1,3}(?:\.[0-9]{3}){2,},[0-9]{3}")
BEFORE_PRESENTATION_REGEX = re.compile(r"\bđã\s*(?:được\s*)?trình\s*bày\b(?!\s*lại)", re.IGNORECASE)
RESTATED_PRESENTATION_REGEX = re.compile(r"\b(?:trình\s*bày|điều\s*chỉnh)\s*lại\b", re.IGNORECASE)
RESTATEMENT_DELTA_REGEX = re.compile(
    r"(?:thay\s*đổi|chênh\s*lệch)(?:\s+(?:vn[dđ]|đồng))?", re.IGNORECASE
)


def _scaled_unit(text: str) -> Optional[str]:
    """Return the canonical unit when the text states a scale above one dong."""
    if THOUSAND_SUFFIX_REGEX.search(text):
        return "nghìn VND"
    match = SCALED_UNIT_REGEX.search(text)
    return SCALE_NAMES[match.group(1).lower()] if match else None


def _detect_unit(context_text: str, header_text: str) -> Optional[str]:
    """Read the unit from the table header, a unit label, or a line of its own."""
    header_scaled = _scaled_unit(header_text)
    if header_scaled:
        return header_scaled

    extracted: Optional[str] = None
    unit_match = UNIT_REGEX.search(f"{header_text}\n{context_text}")
    if unit_match:
        # Clean up punctuation/parentheses
        extracted = unit_match.group(1).strip().strip("()[]:.- ") or None
    if extracted:
        if _scaled_unit(extracted):
            return _scaled_unit(extracted)
        if BASE_UNIT_REGEX.search(extracted):
            return "VND"

    prose = "\n".join(line for line in context_text.splitlines() if "<table" not in line)
    standalone = STANDALONE_UNIT_REGEX.search(prose)
    if standalone:
        return _scaled_unit(standalone.group(0)) or "VND"
    if BASE_UNIT_REGEX.search(header_text):
        return "VND"
    return extracted


def detect_unit_and_currency(
    context_text: str,
    header_text: str = "",
) -> tuple[Optional[str], Optional[str]]:
    """Detect reporting unit and currency code from surrounding text or header."""
    currency: Optional[str] = "VND"

    if not context_text and not header_text:
        return None, currency

    unit = _detect_unit(context_text, header_text)

    curr_match = CURRENCY_REGEX.search(context_text)
    if curr_match:
        matched_curr = curr_match.group(1).upper()
        if matched_curr in {"VND", "ĐỒNG", "DONG"}:
            currency = "VND"
        elif matched_curr == "USD":
            currency = "USD"

    return unit, currency


def _per_share_unit(label: str, table_unit: Optional[str]) -> tuple[float, str, str]:
    """Return (scale, status, unit) for a row stating an amount per share (K26).

    Per-share amounts are printed in đồng even in tables stated in thousands or
    millions of đồng, so the table's scale does not apply. A scale stated in the
    label itself is kept. Đồng is 'declared' when the label or the table states
    it, and 'inferred' when it is assumed.
    """
    stated = _scaled_unit(label)
    if stated:
        scale, _, name = parse_unit_scale(stated)
        return scale, "declared", name
    table_scale, table_status, _ = parse_unit_scale(table_unit)
    declared = bool(LABEL_DONG_REGEX.search(label)) or (table_status == "declared" and table_scale == 1.0)
    return 1.0, "declared" if declared else "inferred", "VND"


def apply_document_unit_fallback(facts: List[FinancialFact]) -> List[FinancialFact]:
    """Give unit-less facts the unit of their report when it declares exactly one.

    A statement continued on the next page often omits the unit line. The result
    is marked 'inferred' so it stays distinguishable from a declared unit.
    Per-share rows carry their own unit, so they neither count as a document unit
    nor receive one.
    """
    declared = {
        fact.unit
        for fact in facts
        if fact.unit_status == "declared" and not is_per_share_label(fact.original_label)
    }
    if len(declared) != 1:
        return facts

    unit = declared.pop()
    scale, _, _ = parse_unit_scale(unit)
    return [
        fact.model_copy(update={"unit": unit, "unit_scale": scale, "unit_status": "inferred"})
        if fact.unit_status == "unknown" and not is_per_share_label(fact.original_label)
        else fact
        for fact in facts
    ]


def _align_row(
    row: List[str], line_code_col: int, label_col: int, header_width: int
) -> tuple[int, str, int]:
    """Locate the code, label, and value offset of a row wider than its header.

    OCR can add a leading cell or split a section letter from its label. Rows no
    wider than the header are read by their header positions.
    """
    code_col = line_code_col
    value_offset = 0
    if len(row) > header_width:
        if not LINE_CODE_PATTERN.match(row[line_code_col].strip()):
            for candidate in (line_code_col + 1, line_code_col + 2):
                if candidate < len(row) and LINE_CODE_PATTERN.match(row[candidate].strip()):
                    code_col = candidate
                    value_offset = candidate - line_code_col
                    break
        elif len(row[label_col].strip()) <= SECTION_MARKER_MAX_LENGTH:
            value_offset = len(row) - header_width

    label = row[label_col + (code_col - line_code_col)].strip()
    if len(label) <= SECTION_MARKER_MAX_LENGTH:
        text_cells = [
            cell.strip()
            for idx, cell in enumerate(row)
            if idx != code_col and any(ch.isalpha() for ch in cell)
        ]
        label = max(text_cells, key=len, default=label)
    return code_col, label, value_offset


def _note_cell_offset(row: List[str], first_value_col: int, header_width: int) -> int:
    """Return 1 when a note number sits where the first amount should be."""
    if first_value_col + 1 >= len(row):
        return 0
    cell = row[first_value_col].strip()
    if len(re.sub(r"\D", "", row[first_value_col + 1])) < MIN_AMOUNT_DIGITS:
        return 0
    if NOTE_CELL_REGEX.match(cell):
        return 1
    # A blank note cell shifts the row only when the row is wider than its header.
    return 1 if not cell and len(row) > header_width else 0


def _restatement_note_columns(headers: List[str], subheader: List[str]) -> set[int]:
    """Identify restatement-note columns using their companion headers."""
    restated = {i for i, header in enumerate(headers) if RESTATED_PRESENTATION_REGEX.search(header)}
    delta = {i for i, header in enumerate(headers) if RESTATEMENT_DELTA_REGEX.fullmatch(header)}
    original = {
        i for i, header in enumerate(headers)
        if BEFORE_PRESENTATION_REGEX.search(header) or header.lower().startswith("số liệu trên báo cáo")
    }
    if restated and delta:
        # An explicit prior period can still identify the restated amount, as on a face statement.
        undated = {i for i in restated if not YEAR_REGEX.search(headers[i]) and not PRIOR_PERIOD_REGEX.search(headers[i])}
        return original | delta | undated
    if (
        original
        and any(UNIT_REGEX.match(header) for header in headers)
        and len(subheader) >= 2
        and subheader[0].lower() == "trình bày lại"
        and RESTATED_PRESENTATION_REGEX.search(subheader[1])
    ):
        # OCR put unit metadata in a column header and displaced the actual captions.
        return set(range(len(headers)))
    return set()


def _displaced_cash_flow_cells(
    rows: List[List[str]], header_idx: int, code_col: int, label_col: int, amount_cols: List[int]
) -> set[tuple[int, int]]:
    """Flag shifts only in period columns with evidence of a merged cell."""
    headers = rows[header_idx]
    if [headers[i].lower() for i in amount_cols] != ["năm nay", "năm trước"]:
        return set()

    displaced = set()
    for i in range(header_idx + 1, len(rows) - 3):
        block = rows[i:i + 4]
        if not all(len(row) == len(headers) for row in block):
            continue
        if [row[code_col] for row in block] != ["02", "03", "05", "06"]:
            continue
        labels = [row[label_col].lower() for row in block]
        if not ("hao mòn" in labels[0] and "dự phòng" in labels[1] and "đầu tư" in labels[2] and "vay" in labels[3]):
            continue
        for col in amount_cols:
            if GLUED_AMOUNT_REGEX.fullmatch(block[0][col]) and block[1][col] and block[2][col] and not block[3][col]:
                displaced.update(((i + 1, col), (i + 2, col)))
    return displaced


def _column_quality_flag(
    header_idx: int, index_cols: List[int], period_label: Optional[str], is_prior_period: bool,
    restatement_cols: set[int],
) -> Optional[str]:
    """Mark cells that are not the reported amount of their period."""
    if header_idx in index_cols:
        return "section_index"
    if header_idx in restatement_cols:
        return "restatement_column"
    if period_label and RESTATEMENT_COLUMN_REGEX.search(period_label):
        return "restatement_column"
    # Restatement tables often omit the year, which then defaults to the report year.
    if period_label and AFTER_RESTATEMENT_REGEX.search(period_label) and not is_prior_period:
        return "restatement_column"
    if period_label and period_label.strip() == "%":
        return "percentage_column"
    return None


def _numeric_cell_quality_flag(cell_text: str, whole_dong: bool) -> Optional[str]:
    # Keep the positional fact for provenance, but never use merged or malformed amounts.
    if GLUED_AMOUNT_REGEX.fullmatch(cell_text):
        return "glued_numeric_cell"
    if whole_dong and MIXED_GROUPING_REGEX.fullmatch(cell_text.strip("()-")):
        return "ambiguous_numeric_cell"
    return None


def _table_statement_type(
    table: TableRecord, page_text: str, header_idx: int, code_col: int, label_col: int,
) -> Optional[str]:
    """Use corroborating rows when the heading is missing or conflicts with the table."""
    previous_end = 0
    prose = page_text
    for index, block in enumerate(TABLE_BLOCK_REGEX.finditer(page_text)):
        if index == table.table_index:
            prose = page_text[previous_end:block.start()]
            break
        previous_end = block.end()

    heading = statement_type_from_heading(prose)
    if heading == "notes":
        return None
    cash_codes = set()
    income_codes = set()
    for row in table.rows[header_idx + 1:]:
        if len(row) <= max(code_col, label_col):
            continue
        code = row[code_col]
        statement = statement_type_from_label(code, row[label_col])
        if statement == "cash_flow" and code in CASH_FLOW_ANCHOR_CODES:
            cash_codes.add(code)
        elif statement == "income_statement":
            income_codes.add(code)
    has_cash_layout = len(cash_codes) >= 2
    has_income_layout = len(income_codes) >= 2
    if has_cash_layout and has_income_layout:
        return None
    if has_cash_layout:
        return "cash_flow"
    if has_income_layout:
        return "income_statement"
    return heading


def extract_facts_from_table(
    table_record: TableRecord,
    doc_record: DocumentRecord,
    page_text: Optional[str] = None,
) -> List[FinancialFact]:
    """Extract candidate FinancialFact records from a structured table.

    Only extracts facts from rows clearly bearing accounting line codes and
    valid financial line labels. Non-fact rows remain in TableRecord.
    """
    rows = table_record.rows
    if not rows:
        return []

    struct_info = inspect_table_structure(rows)
    if not struct_info["has_line_code"]:
        # Table lacks explicit line-code structure; do not fabricate facts
        return []

    line_code_col = struct_info["line_code_col"]
    label_col = struct_info["label_col"]
    value_cols = struct_info["value_cols"]
    index_cols = struct_info["index_cols"]
    note_cols = struct_info["note_cols"]
    header_row_idx = struct_info["header_row_idx"]
    headers = struct_info["headers"]

    # Detect unit/currency from table header or surrounding page text
    header_str = " ".join(headers)
    # Some tables state the unit in a sub-header row under the column titles.
    next_row = rows[header_row_idx + 1] if header_row_idx + 1 < len(rows) else []
    has_code = len(next_row) > line_code_col and LINE_CODE_PATTERN.match(next_row[line_code_col].strip())
    if not has_code:
        header_str = " ".join([header_str, *next_row])
    unit, currency = detect_unit_and_currency(page_text or "", header_text=header_str)
    amount_cols = [col for col in value_cols if col not in index_cols]
    restatement_cols = _restatement_note_columns(headers, next_row if not has_code else [])
    displaced_cells = _displaced_cash_flow_cells(rows, header_row_idx, line_code_col, label_col, amount_cols)
    table_statement_type = _table_statement_type(table_record, page_text or "", header_row_idx, line_code_col, label_col)

    facts: List[FinancialFact] = []

    for r_idx in range(header_row_idx + 1, len(rows)):
        row = rows[r_idx]
        if len(row) <= max(line_code_col, label_col):
            continue

        code_col, original_label, value_offset = _align_row(
            row, line_code_col, label_col, len(headers)
        )
        raw_code = row[code_col].strip()
        # A row that lost its note cell has its amounts one column to the left.
        if len(row) < len(headers) and note_cols:
            note_cell = re.sub(r"\D", "", row[note_cols[0]]) if note_cols[0] < len(row) else ""
            if len(note_cell) >= MIN_AMOUNT_DIGITS:
                value_offset = len(row) - len(headers)

        if amount_cols:
            value_offset += _note_cell_offset(row, amount_cols[0] + value_offset, len(headers))

        # Verify that raw_code is a valid accounting line code
        if not LINE_CODE_PATTERN.match(raw_code):
            continue

        # Label must not be empty or purely numerical
        if not original_label or original_label.isdigit():
            continue

        row_id = f"{table_record.table_id}_r{r_idx}"
        stmt_type = infer_statement_type(raw_code, original_label, table_statement_type=table_statement_type)

        for header_idx in value_cols:
            c_idx = header_idx + value_offset
            if c_idx >= len(row):
                continue

            cell_val_str = row[c_idx].strip()
            if not cell_val_str:
                continue

            num_val = parse_vietnamese_number(cell_val_str)
            if num_val is None:
                continue

            # Identify period label from column header if available
            period_label = headers[header_idx]

            # Determine fiscal year for this specific column observation
            observation_year = doc_record.year
            if period_label:
                year_match = YEAR_REGEX.search(period_label)
                if year_match:
                    parsed_col_year = int(year_match.group(1))
                    if 1990 <= parsed_col_year <= 2100:
                        observation_year = parsed_col_year
                elif PRIOR_PERIOD_REGEX.search(period_label):
                    observation_year = doc_record.year - 1

            fact_id = f"{table_record.table_id}_r{r_idx}_c{c_idx}"

            if is_per_share_label(original_label):
                fact_unit_scale, fact_unit_status, final_unit = _per_share_unit(original_label, unit)
            else:
                fact_unit_scale, fact_unit_status, clean_unit = parse_unit_scale(unit)
                final_unit = clean_unit if clean_unit else unit
            is_comp = (observation_year != doc_record.year)
            column_flag = _column_quality_flag(header_idx, index_cols, period_label, is_comp, restatement_cols)
            whole_dong = currency == "VND" and fact_unit_status == "declared" and fact_unit_scale == 1.0
            cell_flag = _numeric_cell_quality_flag(cell_val_str, whole_dong)
            row_flag = "displaced_numeric_cell" if (r_idx, c_idx) in displaced_cells else None

            fact = FinancialFact(
                fact_id=fact_id,
                document_id=doc_record.document_id,
                ticker=doc_record.ticker,
                year=observation_year,
                statement_scope=doc_record.statement_scope,
                page=table_record.page,
                table_id=table_record.table_id,
                row_id=row_id,
                line_code=raw_code,
                original_label=original_label,
                canonical_metric=None,
                value=num_val,
                unit=final_unit,
                currency=currency,
                source_path=doc_record.source_path,
                period_label=period_label,
                statement_type=stmt_type,
                unit_scale=fact_unit_scale,
                unit_status=fact_unit_status,
                report_year=doc_record.year,
                is_comparative=is_comp,
                quality_flag=column_flag or cell_flag or row_flag,
            )
            facts.append(fact)

    return facts
