#!/usr/bin/env python3
"""Compute and check the gold answers of the sealed-holdout labels (plan step P5.4).

This is the label side of the one-time P5 measurement, so it must not share a blind
spot with the system under test: it imports nothing from src/ (no FinRAG reasoning,
unit or number-parsing code). For every label it re-reads each cited cell in the raw
OCR text, parses the printed number and unit with its own rules, runs the label's
small program with Decimal arithmetic, converts the result to the label's gold unit,
and fills or checks the computed fields. scripts/evaluate_holdout.py imports this
module to check the frozen labels again before the run; the import never goes the
other way.

Stdout gets counts only, because the labels hold sealed question text. Findings per
label go to a report file (<labels>.check.json) that only the labeller reads. The report,
and the labels file under --write, may only be written inside data/processed/holdout/ on a
path git ignores and does not track, never on top of an input file, and only at a canonical
path (no symbolic link, junction or '..' detour; written at the resolved path). --write also needs
the seal doc to record the code freeze commit and to hold exactly one "Labels file
SHA-256" row reading "not recorded yet". An unexpected error is printed by its type only.
Label format and procedure: docs/holdout_v1_labels.md.

Usage:
    python scripts/compute_holdout_answers.py              # check every label, write the report
    python scripts/compute_holdout_answers.py --write      # also fill the computed fields
    python scripts/compute_holdout_answers.py --labels PATH --report PATH
"""

import argparse
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.sample_holdout import question_shape  # keyword shapes of the seal; imports nothing from src/

HOLDOUT_DIR = REPO_ROOT / "data" / "processed" / "holdout"
LABELS_PATH = HOLDOUT_DIR / "holdout_v1_labels.jsonl"
SEALED_IDS_NAME = "holdout_v1_ids.json"
REPORT_SUFFIX = ".check.json"
SEAL_DOC_PATH = REPO_ROOT / "docs" / "holdout_v1_seal.md"
GIT_CWD = REPO_ROOT
OCR_PREFIX = "data/external/ViFinQA/financial_statements/"
UNRECORDED = "not recorded yet"
REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT: Windows symbolic links and junctions

SPLIT = "holdout_v1"
LABEL_ORIGIN = "pre-run"
REVIEW_STATUS = "agent_labelled_not_human_verified"
QUESTION_TYPES = ("single_fact", "ratio_delta", "filter", "aggregate")
COMPANY_GROUPS = ("bank", "non_bank", "mixed", "none")
# The 21 commercial banks and the finance company EVF of ViFinQA (AGENTS.md section 1).
# Kept here as data so the label side imports nothing from src/; a test checks it against
# src/ingestion/credit_institution.py.
CREDIT_INSTITUTION_TICKERS = frozenset({
    "ABB", "ACB", "BAB", "BID", "CTG", "EIB", "EVF", "HDB", "KLB", "MBB", "MSB",
    "NAB", "NVB", "OCB", "SGB", "SHB", "SSB", "STB", "VAB", "VCB", "VIB", "VPB",
})

RESOLVE = "RESOLVE_AND_CALCULATE"
BEHAVIOURS = (RESOLVE, "REFUSE_UNSUPPORTED", "REFUSE_AMBIGUOUS", "REFUSE_INSUFFICIENT_EVIDENCE")
# ground_truth_status -> (has a gold value, allowed expected_system_behavior)
GROUND_TRUTH = {
    "ANSWERABLE": (True, {RESOLVE, "REFUSE_UNSUPPORTED"}),
    "AMBIGUOUS": (True, {RESOLVE, "REFUSE_UNSUPPORTED"}),
    "NOT_IN_CORPUS": (False, {"REFUSE_INSUFFICIENT_EVIDENCE"}),
    "UNREADABLE": (False, {"REFUSE_INSUFFICIENT_EVIDENCE"}),
    "OUT_OF_SCOPE": (False, {"REFUSE_UNSUPPORTED"}),
    "UNDERSPECIFIED": (False, {"REFUSE_AMBIGUOUS"}),
}
LABEL_CONFIDENCE = ("certain", "uncertain")
EVIDENCE_CONFIDENCE = ("HAI_NGUON", "MOT_NGUON")
SCOPES = ("consolidated", "separate", "aggregated", "unspecified")
STATEMENTS = ("balance_sheet", "income_statement", "cash_flow", "notes", "other")
OPERAND_KINDS = ("amount", "per_share", "count", "percent", "constant")

DEFAULT_TOLERANCE = {"rel_tol": 1e-9, "abs_tol": 1e-9}
MAX_REL_TOL = 1e-6
MAX_ABS_TOL = 1e-6

PRECISION = 50      # Decimal digits for the arithmetic
EXACT_DIGITS = 40   # significant digits kept in gold_value_exact

# Units as printed (after normalize_unit_text) -> (dimension, scale).
PRINTED_UNITS = {
    "vnd": ("money", Decimal(1)),
    "nghìn vnd": ("money", Decimal(10) ** 3),
    "1.000 vnd": ("money", Decimal(10) ** 3),
    "triệu vnd": ("money", Decimal(10) ** 6),
    "1.000.000 vnd": ("money", Decimal(10) ** 6),
    "tỷ vnd": ("money", Decimal(10) ** 9),
    "usd": ("money_usd", Decimal(1)),
    "nghìn usd": ("money_usd", Decimal(10) ** 3),
    "triệu usd": ("money_usd", Decimal(10) ** 6),
    "tỷ usd": ("money_usd", Decimal(10) ** 9),
    "vnd/cổ phiếu": ("money_per_share", Decimal(1)),
    "cổ phiếu": ("shares", Decimal(1)),
    "%": ("percent", Decimal("0.01")),
}
UNIT_WORDS = {"vnđ": "vnd", "đồng": "vnd", "đ": "vnd", "₫": "vnd", "ngàn": "nghìn", "tỉ": "tỷ", "cp": "cổ phiếu"}
KIND_UNITS = {
    "amount": {"money", "money_usd"},
    "per_share": {"money", "money_per_share"},
    "count": {"shares"},
    "percent": {"percent"},
}
KIND_DIMENSION = {"amount": "VND", "per_share": "VND/share", "count": "shares", "percent": "1", "constant": "1"}
DIMENSION_KIND = {"VND": "amount", "USD": "amount_usd", "VND/share": "per_share", "shares": "count"}

# Gold units: the unit the question asks for (default: the natural one).
AMOUNT_UNITS = {
    "VND": Decimal(1),
    "nghìn đồng": Decimal(10) ** 3,
    "triệu đồng": Decimal(10) ** 6,
    "tỷ đồng": Decimal(10) ** 9,
    "trăm tỷ đồng": Decimal(10) ** 11,
    "nghìn tỷ đồng": Decimal(10) ** 12,
}
USD_AMOUNT_UNITS = {
    "USD": Decimal(1),
    "nghìn USD": Decimal(10) ** 3,
    "triệu USD": Decimal(10) ** 6,
    "tỷ USD": Decimal(10) ** 9,
}
GOLD_UNITS_BY_KIND = {
    "amount": set(AMOUNT_UNITS),
    "amount_usd": set(USD_AMOUNT_UNITS),
    "per_share": {"đồng/cổ phiếu"},
    "count": {"cổ phiếu", "count", "unitless"},
    "ratio": {"ratio", "percentage", "count", "unitless"},
    "growth": {"ratio", "percentage"},
    "ratio_difference": {"ratio", "percentage_points"},
}
ANSWER_KINDS = tuple(GOLD_UNITS_BY_KIND)
OPS = ("identity", "abs", "sum", "difference", "ratio", "pct_change", "mean", "median",
       "max", "min", "argmax", "argmin", "cagr")
MULTI_ARG_OPS = ("sum", "mean", "median", "max", "min", "argmax", "argmin")
SELECTION_OPS = ("argmax", "argmin")

# Fields this script computes; --write fills them and the scorer checks them.
COMPUTED_FIELDS = ("question_type", "company_group", "answer_kind", "gold_value", "gold_value_exact",
                   "alternatives", "gold_answer_label", "accepted_answers", "numeric_tolerance")

# Rows of docs/holdout_v1_seal.md that the P5 tools read: name -> hex length.
SEAL_RECORDS = {
    "Code freeze commit": 40,
    "Facts parquet SHA-256": 64,
    "Labels file SHA-256": 64,
}

PAGE_SPLIT = re.compile(r"^===== PAGE (\d+) =====\s*$", re.MULTILINE)
TABLE_BLOCK = re.compile(r"<table.*?</table>", re.DOTALL | re.IGNORECASE)
TABLE_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
TABLE_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.DOTALL | re.IGNORECASE)
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
TICKER = re.compile(r"^[A-Z][A-Z0-9]{2}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
READING = re.compile(r"^-?\d+(?:\.\d+)?$")
DASHES = "-−–—"
_INT_VI = r"(?:\d{1,3}(?:\.\d{3})+|\d+)"
_INT_EN = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
NUMBER_PATTERNS = {
    "vi": re.compile(rf"^(?P<int>{_INT_VI})(?:,(?P<frac>\d+))?$"),  # 1.234.567,89
    "en": re.compile(rf"^(?P<int>{_INT_EN})(?:\.(?P<frac>\d+))?$"),  # 1,234,567.89
}
# A lone decimal mark followed by exactly three digits reads as a thousands group in the other
# convention: "414,721" is 414.721 in Vietnamese notation but 414721 in English (K37).
SINGLE_GROUP = {"vi": re.compile(r"^\d{1,3},\d{3}$"), "en": re.compile(r"^\d{1,3}\.\d{3}$")}


class LabelError(ValueError):
    """A label cannot be computed as written."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Quantity:
    """A value with its dimension ("VND", "VND/share", "shares" or "1") and kind."""

    value: Decimal
    dimension: str
    kind: str
    label: Optional[str] = None


@dataclass
class LabelCheck:
    case_id: str
    errors: List[Tuple[str, str]] = field(default_factory=list)
    warnings: List[Tuple[str, str]] = field(default_factory=list)
    computed: Dict[str, Any] = field(default_factory=dict)
    operand_values: Dict[str, Dict[str, str]] = field(default_factory=dict)
    hand: Dict[str, str] = field(default_factory=dict)

    def error(self, code: str, message: str) -> None:
        self.errors.append((code, message))

    def warn(self, code: str, message: str) -> None:
        self.warnings.append((code, message))

    @property
    def ok(self) -> bool:
        return not self.errors


# --- Numbers and units --------------------------------------------------------------------


def parse_printed_number(text: Any, number_format: str = "vi") -> Tuple[Decimal, List[str]]:
    """Read a printed cell: '2.998.867.342.581', '(1.234)', '-17,08', '17,08%'.

    Vietnamese convention by default: dots group thousands, a comma marks decimals.
    number_format "en" reads the opposite. Returns the value and notes (for example
    "single_separator_three_digits" for "414,721", which English notation would read as
    414721).
    """
    if number_format not in NUMBER_PATTERNS:
        raise LabelError("bad_number_format", f"number_format must be 'vi' or 'en', not {number_format!r}")
    notes: List[str] = []
    s = unicodedata.normalize("NFC", str(text)).replace(" ", " ").strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    elif len(s) > 1 and s[0] in DASHES:
        negative, s = True, s[1:].strip()
    if s.endswith("%"):
        notes.append("percent_sign")
        s = s[:-1].strip()
    if not s or all(ch in DASHES for ch in s):
        raise LabelError("no_number", f"the printed value {text!r} holds no number")
    match = NUMBER_PATTERNS[number_format].match(s)
    if match is None:
        raise LabelError("unreadable_number", f"cannot read {text!r} as a {number_format} number; give 'reading'")
    if SINGLE_GROUP[number_format].match(s):
        notes.append("single_separator_three_digits")
    digits = re.sub(r"\D", "", match.group("int"))
    fraction = match.group("frac")
    value = Decimal(f"{digits}.{fraction}" if fraction else digits)
    return (-value if negative else value), notes


def printed_sign_is_negative(text: Any) -> bool:
    s = unicodedata.normalize("NFC", str(text)).strip()
    return (s.startswith("(") and s.endswith(")")) or (len(s) > 1 and s[0] in DASHES)


def normalize_unit_text(text: Any) -> str:
    """'Triệu VND', 'triệu đồng', 'Ngàn VNĐ', 'VND/cổ phiếu' -> 'triệu vnd', 'nghìn vnd', 'vnd/cổ phiếu'."""
    t = unicodedata.normalize("NFC", str(text)).casefold()
    t = re.sub(r"[()\[\]:]", " ", t)
    sides = []
    for side in t.split("/"):
        words = SPACE.sub(" ", side).strip().split(" ")
        sides.append(" ".join(UNIT_WORDS.get(word, word) for word in words if word))
    return "/".join(sides)


def printed_unit(text: Any) -> Tuple[str, Decimal]:
    key = normalize_unit_text(text)
    if key not in PRINTED_UNITS:
        accepted = "VND, nghìn đồng, triệu đồng, tỷ đồng, USD, nghìn USD, triệu USD, tỷ USD, đồng/cổ phiếu, cổ phiếu, %"
        raise LabelError("unknown_unit", f"unknown printed unit {text!r}; write the bare unit ({accepted})")
    return PRINTED_UNITS[key]


def exact_string(value: Decimal) -> str:
    """At most EXACT_DIGITS significant digits, plain notation, no trailing zeros."""
    with localcontext() as ctx:
        ctx.prec = EXACT_DIGITS
        rounded = +value
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


# --- Raw OCR pages ------------------------------------------------------------------------


def _cells(fragment: str) -> List[str]:
    return [SPACE.sub(" ", html.unescape(TAG.sub("", cell))).strip() for cell in TABLE_CELL.findall(fragment)]


def table_rows(table_html: str) -> List[List[str]]:
    """Rows as the fact IDs count them: a <tr> with at least one non-empty cell."""
    rows = []
    for row_html in TABLE_ROW.findall(table_html):
        cells = _cells(row_html)
        if cells and any(cells):
            rows.append(cells)
    return rows


def page_text(path: Path, page: int) -> str:
    parts = PAGE_SPLIT.split(path.read_text(encoding="utf-8"))
    pages = {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}
    if page not in pages:
        raise LabelError("page_not_found", f"page {page} is not in {path.name}")
    return pages[page]


def _clean(text: Any) -> str:
    return SPACE.sub(" ", unicodedata.normalize("NFC", str(text))).strip()


def _same_text(a: Any, b: Any) -> bool:
    return _clean(a) == _clean(b)


def check_source(operand: Dict[str, Any], source_root: Path, check: LabelCheck) -> None:
    """Re-read the cited cell and compare it with what the label says was printed there."""
    name = operand.get("name")
    path = source_root / operand["source_path"]
    try:
        if not path.is_file():
            check.error("source_missing", f"operand {name}: {operand['source_path']} does not exist")
            return
        body = page_text(path, operand["page"])
    except LabelError as error:
        check.error(error.code, f"operand {name}: {error}")
        return
    except (OSError, UnicodeError) as error:
        # The message names the report (ticker and year), so it goes to the protected report only.
        check.error("source_unreadable", f"operand {name}: {operand['source_path']} cannot be read ({type(error).__name__})")
        return
    printed = operand["printed_value"]
    if operand.get("table") is None:
        prose = SPACE.sub(" ", html.unescape(TAG.sub(" ", body)))
        if str(printed).strip() not in prose:
            check.error("cell_mismatch", f"operand {name}: {printed!r} is not on page {operand['page']}")
        return
    tables = TABLE_BLOCK.findall(body)
    if operand["table"] >= len(tables):
        check.error("table_not_found", f"operand {name}: page {operand['page']} has {len(tables)} tables")
        return
    rows = table_rows(tables[operand["table"]])
    if operand["row"] >= len(rows):
        check.error("row_not_found", f"operand {name}: table {operand['table']} has {len(rows)} rows")
        return
    cells = rows[operand["row"]]
    if operand["column_index"] >= len(cells):
        check.error("column_not_found", f"operand {name}: row {operand['row']} has {len(cells)} cells")
        return
    if not _same_text(cells[operand["column_index"]], printed):
        check.error(
            "cell_mismatch",
            f"operand {name}: the cell reads {cells[operand['column_index']]!r}, the label says {printed!r}",
        )
    if operand.get("row_cells") is not None and [_clean(c) for c in operand["row_cells"]] != [_clean(c) for c in cells]:
        check.error("row_cells_mismatch", f"operand {name}: row_cells differ from the row on the page")
    unit_key = normalize_unit_text(operand["printed_unit"])
    previous = ""
    try:
        previous = page_text(path, operand["page"] - 1)
    except (LabelError, OSError, UnicodeError):
        pass
    nearby = normalize_unit_text(TAG.sub(" ", html.unescape(previous + " " + body)))
    if unit_key.split("/")[0] not in nearby:
        check.warn("unit_not_seen", f"operand {name}: {operand['printed_unit']!r} is not written on the page or the page before")


def _path_parts(source_path: str) -> Optional[Tuple[str, str, str]]:
    """financial_statements/<TICKER>/<YEAR>/<DOC>/<DOC>_extracted.txt -> (ticker, year, doc)."""
    parts = source_path.split("/")
    if not source_path.startswith(OCR_PREFIX) or len(parts) != 8 or parts[7] != f"{parts[6]}_extracted.txt":
        return None
    return parts[4], parts[5], parts[6]


def document_scope(document_id: str) -> str:
    """Scope from the report folder name; a copy number (HDB ..._consolidated_1) is ignored."""
    stem = re.sub(r"_\d+$", "", document_id)
    for scope in ("consolidated", "separate", "aggregated"):
        if stem.endswith(f"_{scope}"):
            return scope
    return "unspecified"


# --- Operands -----------------------------------------------------------------------------


def _need(item: Dict[str, Any], key: str, kinds: Tuple[type, ...], check: LabelCheck, where: str) -> bool:
    value = item.get(key)
    if value is None or isinstance(value, bool) or not isinstance(value, kinds) or (isinstance(value, str) and not value.strip()):
        check.error("missing_field", f"{where}: '{key}' is missing or has the wrong type")
        return False
    return True


def operand_quantity(operand: Dict[str, Any], source_root: Optional[Path], check: LabelCheck) -> Optional[Quantity]:
    """Validate one operand, re-read its source cell and return its value in base units."""
    name = operand.get("name")
    where = f"operand {name}"
    if not (isinstance(name, str) and NAME.match(name)):
        check.error("bad_operand_name", f"operand name {name!r} must match {NAME.pattern}")
        return None
    kind = operand.get("kind")
    if kind not in OPERAND_KINDS:
        check.error("bad_operand_kind", f"{where}: kind must be one of {OPERAND_KINDS}")
        return None
    if kind == "constant":
        if not (_need(operand, "value", (str,), check, where) and _need(operand, "source", (str,), check, where)):
            return None
        try:
            value = Decimal(operand["value"])
        except InvalidOperation:
            check.error("bad_constant", f"{where}: value {operand['value']!r} is not a decimal string")
            return None
        return Quantity(value, "1", "ratio")

    fields_ok = all([
        _need(operand, "ticker", (str,), check, where),
        _need(operand, "report_year", (int,), check, where),
        _need(operand, "fiscal_year", (int,), check, where),
        _need(operand, "scope", (str,), check, where),
        _need(operand, "statement", (str,), check, where),
        _need(operand, "source_path", (str,), check, where),
        _need(operand, "page", (int,), check, where),
        _need(operand, "column", (str,), check, where),
        _need(operand, "printed_value", (str,), check, where),
        _need(operand, "printed_unit", (str,), check, where),
        _need(operand, "unit_evidence", (str,), check, where),
    ])
    if not fields_ok:
        return None
    if operand["scope"] not in SCOPES or operand["statement"] not in STATEMENTS:
        check.error("bad_enum", f"{where}: scope must be one of {SCOPES}, statement one of {STATEMENTS}")
        return None
    if operand.get("table") is not None:
        for key in ("table", "row", "column_index"):
            if not _need(operand, key, (int,), check, where):
                return None
        if not isinstance(operand.get("row_cells"), list):
            check.error("missing_field", f"{where}: 'row_cells' (the full printed row) is required with a table cell")
            return None
    if "line_code" not in operand:
        check.error("missing_field", f"{where}: 'line_code' is required (null when the row has none)")
        return None
    parts = _path_parts(operand["source_path"])
    if parts is None:
        check.error("bad_source_path", f"{where}: source_path must be {OCR_PREFIX}<TICKER>/<YEAR>/<DOC>/<DOC>_extracted.txt")
        return None
    ticker, year, document_id = parts
    if ticker != operand["ticker"] or year != str(operand["report_year"]):
        check.error("source_mismatch", f"{where}: source_path is {ticker} {year}, the operand says {operand['ticker']} {operand['report_year']}")
    if document_scope(document_id) != operand["scope"]:
        check.error("scope_mismatch", f"{where}: the report file is {document_scope(document_id)}, the operand says {operand['scope']}")

    try:
        dimension_class, scale = printed_unit(operand["printed_unit"])
    except LabelError as error:
        check.error(error.code, f"{where}: {error}")
        return None
    if dimension_class not in KIND_UNITS[kind]:
        check.error("unit_kind_mismatch", f"{where}: a {kind} operand cannot be printed in {operand['printed_unit']!r}")
        return None
    if kind == "per_share" and scale != 1:
        check.warn("per_share_scaled", f"{where}: per-share rows are usually printed in đồng; check the row's own unit")
    if operand.get("multiplier") is not None:
        try:
            hand_scale = Decimal(str(operand["multiplier"]))
        except InvalidOperation:
            hand_scale = None
        if hand_scale != scale:
            check.error("multiplier_mismatch", f"{where}: multiplier {operand['multiplier']} differs from the unit's {exact_string(scale)}")

    printed = operand["printed_value"]
    number_format = operand.get("number_format", "vi")
    if number_format not in NUMBER_PATTERNS:
        check.error("bad_number_format", f"{where}: number_format must be 'vi' or 'en'")
        return None
    try:
        parsed, notes = parse_printed_number(printed, number_format)
    except LabelError as error:
        parsed, notes = None, []
        if operand.get("reading") is None:
            check.error(error.code, f"{where}: {error}")
            return None
    for note in notes:
        if note == "single_separator_three_digits":
            check.warn(note, f"{where}: {printed!r} reads differently with Vietnamese and English separators; "
                       f"read as {number_format}, confirm against neighbouring cells")
        elif note == "percent_sign" and kind != "percent":
            check.error("percent_sign", f"{where}: {printed!r} has a % sign but the operand is a {kind}")
            return None
    value = parsed
    if operand.get("reading") is not None:
        value = _manual_reading(operand, parsed, check, where)
        if value is None:
            return None
    if source_root is not None:
        check_source(operand, source_root, check)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        base = value * scale
    dimension = "USD" if dimension_class == "money_usd" else KIND_DIMENSION[kind]
    q_kind = "amount_usd" if dimension_class == "money_usd" else ("ratio" if kind == "percent" else kind)
    check.operand_values[name] = {"normalized_value": exact_string(base), "multiplier": exact_string(scale),
                                  "dimension": dimension}
    return Quantity(base, dimension, q_kind)


def _manual_reading(operand: Dict[str, Any], parsed: Optional[Decimal], check: LabelCheck, where: str) -> Optional[Decimal]:
    """A labeller's reading of a cell the strict rules cannot read (glued cells, odd separators)."""
    reading = operand["reading"]
    if not (isinstance(reading, str) and READING.match(reading)) or not str(operand.get("reading_note", "")).strip():
        check.error("bad_reading", f"{where}: 'reading' must be a plain decimal string with a 'reading_note'")
        return None
    value = Decimal(reading)
    if parsed is not None and value != parsed:
        check.error("reading_disagrees", f"{where}: reading {reading} differs from the printed number {exact_string(parsed)}")
        return None
    printed_digits = re.sub(r"\D", "", str(operand["printed_value"]))
    if re.sub(r"\D", "", reading.lstrip("-").replace(".", "")) not in printed_digits:
        check.error("reading_not_printed", f"{where}: the digits of reading {reading} are not printed in the cell")
        return None
    if (value < 0) != printed_sign_is_negative(operand["printed_value"]):
        check.error("reading_sign", f"{where}: the sign of reading {reading} differs from the printed sign")
        return None
    check.warn("manual_reading", f"{where}: value read by hand ({operand['reading_note']})")
    return value


# --- Programs -----------------------------------------------------------------------------


def _one_dimension(args: Sequence[Quantity], op: str) -> str:
    dimensions = {q.dimension for q in args}
    if len(dimensions) != 1:
        raise LabelError("dimension_mismatch", f"{op} needs operands of one dimension, got {sorted(dimensions)}")
    return dimensions.pop()


def _shared_kind(args: Sequence[Quantity], dimension: str) -> str:
    if dimension != "1":
        return DIMENSION_KIND[dimension]
    kinds = {q.kind for q in args}
    return kinds.pop() if len(kinds) == 1 else "ratio"


def apply_step(step: Dict[str, Any], args: List[Quantity]) -> Quantity:
    op = step["op"]
    if op in ("identity", "abs"):
        if len(args) != 1:
            raise LabelError("arity", f"{op} takes one operand")
        q = args[0]
        return Quantity(abs(q.value) if op == "abs" else q.value, q.dimension, q.kind)
    if op in MULTI_ARG_OPS:
        if len(args) < 2:
            raise LabelError("arity", f"{op} takes two or more operands")
        dimension = _one_dimension(args, op)
        kind = _shared_kind(args, dimension)
        values = [q.value for q in args]
        if op == "sum":
            return Quantity(sum(values, Decimal(0)), dimension, kind)
        if op == "mean":
            return Quantity(sum(values, Decimal(0)) / len(values), dimension, kind)
        if op == "median":
            ordered = sorted(values)
            middle = len(ordered) // 2
            value = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
            return Quantity(value, dimension, kind)
        best = max(values) if op in ("max", "argmax") else min(values)
        if op in ("max", "min"):
            return Quantity(best, dimension, kind)
        labels = step.get("labels")
        if not (isinstance(labels, list) and len(labels) == len(args) and all(isinstance(x, str) and x.strip() for x in labels)
                and len(set(labels)) == len(labels)):
            raise LabelError("bad_labels", f"{op} needs 'labels': one distinct name per operand")
        winners = [labels[i] for i, value in enumerate(values) if value == best]
        if len(winners) != 1:
            raise LabelError("tie", f"{op}: {', '.join(winners)} are equal, so no single winner exists")
        return Quantity(best, dimension, kind, label=winners[0])
    if len(args) != 2:
        raise LabelError("arity", f"{op} takes two operands")
    a, b = args
    if op == "difference":
        dimension = _one_dimension(args, op)
        return Quantity(a.value - b.value, dimension, "ratio_difference" if dimension == "1" else DIMENSION_KIND[dimension])
    if op == "ratio":
        if b.value == 0:
            raise LabelError("zero_division", "ratio: the denominator is zero")
        if a.dimension == b.dimension:
            dimension, kind = "1", "ratio"
        elif (a.dimension, b.dimension) == ("VND", "shares"):
            dimension, kind = "VND/share", "per_share"
        elif b.dimension == "1" and b.kind == "ratio":
            dimension, kind = a.dimension, a.kind
        else:
            raise LabelError("dimension_mismatch", f"ratio of {a.dimension} to {b.dimension} is not allowed")
        return Quantity(a.value / b.value, dimension, kind)
    if op == "pct_change":
        _one_dimension(args, op)
        if b.value == 0:
            raise LabelError("zero_division", "pct_change: the base is zero")
        return Quantity((a.value - b.value) / abs(b.value), "1", "growth")
    if op == "cagr":
        _one_dimension(args, op)
        periods = step.get("periods")
        if not isinstance(periods, int) or isinstance(periods, bool) or periods < 1:
            raise LabelError("bad_periods", "cagr needs 'periods', a whole number of years >= 1")
        if a.value <= 0 or b.value <= 0:
            raise LabelError("cagr_sign", "cagr needs a positive first and last value")
        return Quantity((b.value / a.value) ** (Decimal(1) / Decimal(periods)) - 1, "1", "growth")
    raise LabelError("bad_op", f"unknown operation {op!r}")


def run_program(steps: Any, operands: Dict[str, Quantity], where: str = "program") -> Tuple[Quantity, List[str]]:
    """Run steps in order; each names operands or earlier steps. The last step is the answer."""
    if not isinstance(steps, list) or not steps:
        raise LabelError("bad_program", f"{where}: a non-empty list of steps is required")
    values: Dict[str, Quantity] = dict(operands)
    notes: List[str] = []
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for step in steps:
            if not isinstance(step, dict) or not isinstance(step.get("id"), str) or step.get("op") not in OPS:
                raise LabelError("bad_step", f"{where}: each step needs an 'id' and an 'op' from {OPS}")
            if step["id"] in values:
                raise LabelError("bad_step", f"{where}: step id {step['id']!r} is already used")
            names = step.get("args")
            if not isinstance(names, list) or not all(isinstance(n, str) and n in values for n in names):
                raise LabelError("bad_step", f"{where}: step {step['id']} names an unknown operand or later step")
            args = [values[n] for n in names]
            if step["op"] == "pct_change" and len(args) == 2 and args[1].value < 0:
                notes.append("negative_base")
            values[step["id"]] = apply_step(step, args)
    return values[steps[-1]["id"]], notes


def to_gold_unit(quantity: Quantity, gold_unit: str) -> Decimal:
    allowed = GOLD_UNITS_BY_KIND[quantity.kind]
    if gold_unit not in allowed:
        hint = " (a difference of two ratios is in percentage points, K30)" if gold_unit == "percentage" else ""
        raise LabelError("gold_unit_kind", f"a {quantity.kind} answer cannot be given in {gold_unit!r}; use one of {sorted(allowed)}{hint}")
    with localcontext() as ctx:
        ctx.prec = PRECISION
        if gold_unit in ("percentage", "percentage_points"):
            return quantity.value * 100
        if quantity.kind == "amount":
            return quantity.value / AMOUNT_UNITS[gold_unit]
        if quantity.kind == "amount_usd":
            return quantity.value / USD_AMOUNT_UNITS[gold_unit]
        return quantity.value


# --- Labels -------------------------------------------------------------------------------


def company_group(tickers: Iterable[str]) -> str:
    names = {t.upper() for t in tickers}
    if not names:
        return "none"
    banks = names & CREDIT_INSTITUTION_TICKERS
    return "bank" if banks == names else ("mixed" if banks else "non_bank")


def case_id_for(question_id: int) -> str:
    return f"HV1_{question_id:04d}"


def _tolerance_problem(tolerance: Any) -> Optional[str]:
    if not isinstance(tolerance, dict) or set(tolerance) != {"rel_tol", "abs_tol"}:
        return "numeric_tolerance must be {'rel_tol': x, 'abs_tol': y}"
    rel, absolute = tolerance["rel_tol"], tolerance["abs_tol"]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in (rel, absolute)):
        return "tolerances must be numbers >= 0"
    if rel > MAX_REL_TOL or absolute > MAX_ABS_TOL:
        return f"tolerance above the ceiling (rel_tol <= {MAX_REL_TOL}, abs_tol <= {MAX_ABS_TOL}); list alternatives instead"
    return None


def check_label(label: Dict[str, Any], source_root: Optional[Path] = REPO_ROOT) -> LabelCheck:
    """Validate one label and compute its gold fields. source_root None skips the page re-read.

    Any unexpected failure becomes the error code internal_error, with its detail in the
    message, which only the protected report holds: a traceback would print a sealed label's
    report path or values on the console (review finding 6).
    """
    try:
        return _check_label(label, source_root)
    except Exception as error:  # noqa: BLE001 - see the docstring
        check = LabelCheck(case_id=str(label.get("case_id")) if isinstance(label, dict) else "?")
        check.error("internal_error", f"{type(error).__name__}: {error}")
        return check


def _check_label(label: Dict[str, Any], source_root: Optional[Path]) -> LabelCheck:
    if not isinstance(label, dict):
        check = LabelCheck(case_id="?")
        check.error("bad_label", "a label must be a JSON object")
        return check
    qid = label.get("source_question_id")
    check = LabelCheck(case_id=str(label.get("case_id")))
    if not isinstance(qid, int) or isinstance(qid, bool) or label.get("case_id") != case_id_for(qid if isinstance(qid, int) else 0):
        check.error("bad_case_id", "case_id must be HV1_<source_question_id, 4 digits> and source_question_id an integer")
        return check
    for key, expected in (("split", SPLIT), ("label_origin", LABEL_ORIGIN), ("review_status", REVIEW_STATUS)):
        if label.get(key) != expected:
            check.error("bad_" + key, f"{key} must be {expected!r}")
    for key in ("question", "labeler"):
        _need(label, key, (str,), check, "label")
    if not (isinstance(label.get("labelled_on"), str) and DATE.match(label["labelled_on"])):
        check.error("bad_labelled_on", "labelled_on must be YYYY-MM-DD")
    tickers = label.get("tickers")
    if not (isinstance(tickers, list) and all(isinstance(t, str) and TICKER.match(t) for t in tickers)):
        check.error("bad_tickers", "tickers must be a list of upper-case ticker codes (empty if none is named)")
        tickers = []
    status, expected = label.get("ground_truth_status"), label.get("expected_system_behavior")
    if status not in GROUND_TRUTH or expected not in BEHAVIOURS:
        check.error("bad_status", f"ground_truth_status must be one of {sorted(GROUND_TRUTH)} and "
                    f"expected_system_behavior one of {BEHAVIOURS}")
        return check
    has_value, behaviours = GROUND_TRUTH[status]
    if expected not in behaviours:
        check.error("status_behaviour", f"{status} allows expected_system_behavior {sorted(behaviours)}, not {expected}")
    if expected != RESOLVE and not str(label.get("refusal_reason") or "").strip():
        check.error("missing_field", "a refusal label needs 'refusal_reason'")
    confidence = label.get("label_confidence")
    if confidence not in LABEL_CONFIDENCE:
        check.error("bad_label_confidence", f"label_confidence must be one of {LABEL_CONFIDENCE}")
    elif confidence == "uncertain" and not str(label.get("uncertainty_note") or "").strip():
        check.error("missing_field", "an uncertain label needs 'uncertainty_note'")

    question = label.get("question") if isinstance(label.get("question"), str) else ""
    computed: Dict[str, Any] = {"question_type": question_shape(question), "company_group": company_group(tickers)}
    if not has_value:
        for key in ("gold_value", "gold_value_exact", "program", "operands", "alternatives", "alternative_programs",
                    "accepted_answer_labels", "answer_label_spellings", "accepted_answers", "gold_answer_label"):
            if label.get(key) not in (None, [], {}):
                check.error("value_on_refusal", f"{status} has no gold value, so '{key}' must be absent")
        check.computed = computed
        return check

    _need(label, "cross_check", (str,), check, "label")
    if label.get("evidence_confidence") not in EVIDENCE_CONFIDENCE:
        check.error("bad_evidence_confidence", f"evidence_confidence must be one of {EVIDENCE_CONFIDENCE}")
    tolerance = label.get("numeric_tolerance", DEFAULT_TOLERANCE)
    problem = _tolerance_problem(tolerance)
    if problem:
        check.error("bad_tolerance", problem)
    computed["numeric_tolerance"] = dict(tolerance) if isinstance(tolerance, dict) else tolerance
    gold_unit = label.get("gold_unit")
    if not isinstance(gold_unit, str) or not any(gold_unit in units for units in GOLD_UNITS_BY_KIND.values()):
        check.error("bad_gold_unit", f"gold_unit {gold_unit!r} is not one of the gold units in docs/holdout_v1_labels.md")
        return check

    raw_operands = label.get("operands")
    if not isinstance(raw_operands, list) or not raw_operands:
        check.error("missing_field", "a label with a gold value needs 'operands'")
        return check
    quantities: Dict[str, Quantity] = {}
    names_seen: set = set()
    for operand in raw_operands:
        if not isinstance(operand, dict):
            check.error("bad_operand", "each operand must be an object")
            continue
        if operand.get("name") in names_seen:
            check.error("duplicate_operand", f"operand name {operand.get('name')!r} is used twice")
            continue
        names_seen.add(operand.get("name"))
        quantity = operand_quantity(operand, source_root, check)
        if quantity is not None:
            quantities[operand["name"]] = quantity
    if check.errors:
        return check

    try:
        answer, notes = run_program(label.get("program"), quantities)
        gold = to_gold_unit(answer, gold_unit)
    except LabelError as error:
        check.error(error.code, f"program: {error}")
        return check
    if "negative_base" in notes:
        check.warn("negative_base", "growth over a negative base: (current - base) / |base| was used; "
                   "list the other reading as an alternative or mark the label uncertain")
    computed.update({"answer_kind": answer.kind, "gold_value_exact": exact_string(gold)})
    computed["gold_value"] = float(computed["gold_value_exact"])
    computed["gold_answer_label"] = answer.label
    if label.get("accepted_answer_labels") is not None:
        check.error("renamed_field", "accepted_answer_labels was replaced by answer_label_spellings "
                    "(docs/holdout_v1_labels.md, section 3.3)")

    readings = _alternatives(label, quantities, answer, gold_unit, status, check)
    if readings is None:
        return check
    computed["alternatives"] = {name: value for name, (value, _) in readings.items()}
    pairs = _accepted_answers(label, answer, computed["gold_value_exact"], readings, check)
    if pairs is False:
        return check
    computed["accepted_answers"] = pairs
    used = _names_used(label)
    for name in quantities:
        if name not in used:
            check.warn("unused_operand", f"operand {name} is not used by any program")
    _compare_hand(label, computed, check)
    check.computed = computed
    return check


def _accepted_answers(label, answer: Quantity, gold_exact: str, readings: Dict[str, Tuple[str, Optional[str]]],
                      check: LabelCheck) -> Any:
    """For an argmax/argmin answer, each reading's value with its own winner's spellings.

    Returns None when the answer names no winner, the list of pairs otherwise, and False after
    an error. Keeping value and name together means an AMBIGUOUS label with readings (A, 100)
    and (B, 90) never accepts (A, 90) (review finding 7).
    """
    spellings = label.get("answer_label_spellings")
    winners = [("gold", gold_exact, answer.label)] + [(name, value, winner) for name, (value, winner) in readings.items()]
    if {winner is None for _, _, winner in winners} == {True, False}:
        check.error("selection_mismatch", "every reading must end in argmax/argmin, or none may")
        return False
    if answer.label is None:
        if spellings is not None:
            check.error("labels_without_selection", "answer_label_spellings needs a final argmax/argmin step")
            return False
        return None
    if spellings is None:
        check.error("missing_field", "an argmax/argmin answer needs 'answer_label_spellings' (each winner and its other spellings)")
        return False
    for _, _, winner in winners:
        names = spellings.get(winner) if isinstance(spellings, dict) else None
        if not (isinstance(names, list) and names and all(isinstance(n, str) and n.strip() for n in names) and winner in names):
            check.error("bad_spellings", f"answer_label_spellings must map {winner!r} to a list of its spellings, itself included")
            return False
    return [{"reading": reading, "value_exact": value, "labels": list(spellings[winner])} for reading, value, winner in winners]


def _alternatives(label, quantities, answer: Quantity, gold_unit: str, status: str,
                  check: LabelCheck) -> Optional[Dict[str, Tuple[str, Optional[str]]]]:
    """Each alternative reading's exact value in the gold unit and, after argmax/argmin, its winner."""
    programs = label.get("alternative_programs") or {}
    if not isinstance(programs, dict):
        check.error("bad_alternatives", "alternative_programs must map a name to a list of steps")
        return None
    if status == "AMBIGUOUS" and not programs:
        check.error("missing_field", "an AMBIGUOUS label needs at least one entry in 'alternative_programs'")
        return None
    if status != "AMBIGUOUS" and programs:
        check.error("alternatives_not_ambiguous", "alternative_programs are only scored when ground_truth_status is AMBIGUOUS")
        return None
    values: Dict[str, Tuple[str, Optional[str]]] = {}
    for name, steps in sorted(programs.items()):
        try:
            alternative, _ = run_program(steps, quantities, where=f"alternative {name}")
            if alternative.kind != answer.kind:
                raise LabelError("alternative_kind", f"alternative {name} is a {alternative.kind}, the answer a {answer.kind}")
            values[name] = (exact_string(to_gold_unit(alternative, gold_unit)), alternative.label)
        except LabelError as error:
            check.error(error.code, str(error))
            return None
    return values


def _names_used(label: Dict[str, Any]) -> set:
    names = set()
    programs = [label.get("program") or []] + list((label.get("alternative_programs") or {}).values())
    for steps in programs:
        for step in steps if isinstance(steps, list) else []:
            if isinstance(step, dict):
                names.update(n for n in step.get("args") or [] if isinstance(n, str))
    return names


HAND_ROUNDING = 5e-3  # a hand value within 0.5% of the computed one counts as rounded, not as a mismatch


def hand_state(hand: Any, exact: str, tolerance: Dict[str, float]) -> str:
    """How a value the labeller wrote by hand compares with the computed exact value."""
    if hand is None:
        return "to_fill"
    if str(hand) == exact:
        return "exact"
    try:
        hand_value, computed = float(hand), float(exact)
    except (TypeError, ValueError):
        return "mismatch"
    if math.isclose(hand_value, computed, rel_tol=max(tolerance["rel_tol"], 1e-12), abs_tol=tolerance["abs_tol"]):
        return "within_tolerance"
    if math.isclose(hand_value, computed, rel_tol=HAND_ROUNDING, abs_tol=tolerance["abs_tol"]):
        return "rounded"
    return "mismatch"


def _compare_hand(label: Dict[str, Any], computed: Dict[str, Any], check: LabelCheck) -> None:
    """Compare what the labeller wrote by hand with what was computed; a mismatch is an error."""
    tolerance = computed["numeric_tolerance"] if not _tolerance_problem(computed["numeric_tolerance"]) else DEFAULT_TOLERANCE
    hand = label.get("gold_value_exact")
    state = hand_state(hand if hand is not None else label.get("gold_value"), computed["gold_value_exact"], tolerance)
    check.hand["gold"] = state
    if state == "mismatch":
        check.error("gold_mismatch", f"the hand value {hand if hand is not None else label.get('gold_value')} "
                    f"differs from the computed {computed['gold_value_exact']}")
    elif state == "rounded":
        check.warn("hand_value_rounded", f"the hand value agrees with {computed['gold_value_exact']} only to rounding")
    hand_alternatives = label.get("alternatives")
    if hand_alternatives not in (None, {}):
        if not isinstance(hand_alternatives, dict) or set(hand_alternatives) != set(computed["alternatives"]):
            states = ["mismatch"]
        else:
            states = [hand_state(hand_alternatives[name], value, tolerance) for name, value in computed["alternatives"].items()]
        check.hand["alternatives"] = "mismatch" if "mismatch" in states else ("rounded" if "rounded" in states else "exact")
        if "mismatch" in states:
            check.error("alternatives_mismatch", "the hand alternatives differ from the computed ones")
    if label.get("gold_answer_label") not in (None, computed["gold_answer_label"]):
        check.hand["gold_answer_label"] = "mismatch"
        check.error("answer_label_mismatch", f"gold_answer_label {label['gold_answer_label']!r} differs from the "
                    f"computed winner {computed['gold_answer_label']!r}")
    stored_kind = label.get("answer_kind")
    if stored_kind is not None and stored_kind != computed["answer_kind"]:
        check.error("answer_kind_mismatch", f"answer_kind {stored_kind!r} differs from the program's {computed['answer_kind']!r}")


def check_frozen(label: Dict[str, Any], source_root: Optional[Path] = REPO_ROOT) -> LabelCheck:
    """check_label, then require every computed field to be stored exactly as computed (scorer side)."""
    check = check_label(label, source_root)
    if not check.ok:
        return check
    for key, value in check.computed.items():
        if label.get(key) != value:
            check.error("not_filled", f"'{key}' is not stored as computed; run compute_holdout_answers.py --write")
    if check.computed.get("gold_value_exact") is None:
        for key in ("answer_kind", "gold_value", "gold_value_exact", "gold_answer_label", "accepted_answers",
                    "numeric_tolerance"):
            if label.get(key) is not None:
                check.error("value_on_refusal", f"'{key}' must be absent on a label without a gold value")
    return check


def filled_label(label: Dict[str, Any], check: LabelCheck) -> Dict[str, Any]:
    """The label with computed fields written in; operands get their normalized values."""
    updated = dict(label)
    for key, value in check.computed.items():
        if key in ("gold_answer_label", "accepted_answers") and value is None:
            updated.pop(key, None)
            continue
        updated[key] = value
    operands = []
    for operand in label.get("operands") or []:
        extra = check.operand_values.get(operand.get("name"), {})
        operands.append({**operand, **extra})
    if operands:
        updated["operands"] = operands
    return updated


# --- Files --------------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_labels(path: Path) -> List[Dict[str, Any]]:
    labels = []
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            if line.strip():
                try:
                    labels.append(json.loads(line))
                except ValueError as error:
                    raise LabelError("bad_json", f"line {number} is not JSON: {error.msg}") from None
    return labels


def seal_record_states(doc_text: str) -> Dict[str, Tuple[str, Optional[str]]]:
    """Each P5 row of docs/holdout_v1_seal.md as (state, value).

    state is "recorded" (exactly one row holding a backticked hash of the right length),
    "unrecorded" (exactly one row reading "not recorded yet"), "missing" (no row) or
    "ambiguous" (repeated rows, or a value that is neither).
    """
    states: Dict[str, Tuple[str, Optional[str]]] = {}
    for name, length in SEAL_RECORDS.items():
        rows = re.findall(rf"^\|\s*{re.escape(name)}\s*\|(.*)\|\s*$", doc_text, re.MULTILINE)
        if not rows:
            states[name] = ("missing", None)
            continue
        cell = rows[0].strip()
        recorded = re.fullmatch(rf"`([0-9a-f]{{{length}}})`", cell)
        if len(rows) > 1:
            states[name] = ("ambiguous", None)
        elif recorded:
            states[name] = ("recorded", recorded.group(1))
        elif cell == UNRECORDED:
            states[name] = ("unrecorded", None)
        else:
            states[name] = ("ambiguous", None)
    return states


def seal_records(doc_text: str) -> Dict[str, Optional[str]]:
    """Values of the P5 rows: the hash when recorded exactly once, else None (missing, unfilled, repeated)."""
    return {name: value if state == "recorded" else None for name, (state, value) in seal_record_states(doc_text).items()}


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=GIT_CWD, capture_output=True, text=True, encoding="utf-8")


def is_link(path: Path) -> bool:
    """A symbolic link, or on Windows any reparse point (symbolic link or junction)."""
    try:
        info = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & REPARSE_POINT)


def canonical_problem(path: Path, root: Path) -> Optional[str]:
    """Why `path` is not its own canonical form; None when it is (Codex review round 2).

    Writing through a link or a detour lands somewhere the checks did not look at: a
    tracked symbolic link docs/x.check.json pointing into the holdout folder would be
    replaced by a regular file holding sealed content. So the path as given must equal its
    resolved form (case aside on Windows), and no part of it below `root` may be a symbolic
    link or junction.
    """
    given, resolved = Path(path).absolute(), Path(path).resolve()
    if os.path.normcase(str(given)) != os.path.normcase(str(resolved)):
        return "it is not written in its canonical form: a link, a junction or '..' leads elsewhere"
    top = Path(root).resolve()
    for part in (resolved, *resolved.parents):
        if part == top or top not in part.parents:
            break
        if is_link(part):
            return f"{part.name} is a symbolic link or junction"
    return None


def protected_output_problem(path: Path, inputs: Iterable[Path]) -> Optional[str]:
    """Why sealed per-question content may not be written to `path`; None when it may.

    The path must be canonical (no link, junction or detour), resolve inside
    data/processed/holdout/, not be one of the inputs, not be tracked by git, and be
    ignored by git (index-aware).
    """
    problem = canonical_problem(path, GIT_CWD)
    if problem:
        return problem
    target = path.resolve()
    if HOLDOUT_DIR.resolve() not in target.parents:
        return "it is not inside data/processed/holdout/"
    if any(target == Path(other).resolve() for other in inputs):
        return "it is one of the input files"
    if _git("ls-files", "--error-unmatch", "--", str(target)).returncode == 0:
        return "git tracks it"
    if _git("check-ignore", "-q", "--", str(target)).returncode != 0:
        return "git does not ignore it"
    return None


def write_refusal(seal_doc: Path) -> Optional[str]:
    """Why --write may not change the labels now; None when the labels are not frozen yet."""
    if not seal_doc.is_file():
        return "the seal doc is missing, so nothing shows that the labels are not frozen yet"
    states = seal_record_states(seal_doc.read_text(encoding="utf-8"))
    labels_state = states["Labels file SHA-256"][0]
    if labels_state == "recorded":
        return "the seal doc already records the labels hash, so the labels are frozen"
    if labels_state != "unrecorded":
        return f"the seal doc's 'Labels file SHA-256' row is {labels_state}; it must appear once and read '{UNRECORDED}'"
    if states["Code freeze commit"][0] != "recorded":
        return "the seal doc does not record the code freeze commit yet; labels are written after the freeze"
    return None


def check_file(labels: List[Dict[str, Any]], source_root: Optional[Path]) -> Tuple[List[LabelCheck], Counter]:
    checks: List[LabelCheck] = []
    counts: Counter = Counter()
    seen: Counter = Counter(label.get("case_id") for label in labels)
    for label in labels:
        check = check_label(label, source_root)
        if seen[label.get("case_id")] > 1:
            check.error("duplicate_case", "this case_id appears more than once")
        checks.append(check)
        counts["labels"] += 1
        counts["valid" if check.ok else "with_errors"] += 1
        if check.computed.get("gold_value_exact") is not None:
            counts["value_labels"] += 1
        if label.get("expected_system_behavior") != RESOLVE:
            counts["refusal_labels"] += 1
        if label.get("label_confidence") == "uncertain":
            counts["uncertain"] += 1
        for key, state in check.hand.items():
            counts[f"hand_{key}_{state}"] += 1
        for code, _ in check.errors:
            counts[f"error:{code}"] += 1
        for code, _ in check.warnings:
            counts[f"warning:{code}"] += 1
    return checks, counts


def write_atomic(path: Path, text: str) -> None:
    """Write through a temporary file next to `path`, which must still be canonical at write time."""
    problem = canonical_problem(path, GIT_CWD)
    if problem:
        raise LabelError("unsafe_output", f"refusing to write {path.name}: {problem}")
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--labels", type=Path, default=LABELS_PATH)
    parser.add_argument("--report", type=Path, default=None, help="per-label findings (default: <labels>.check.json)")
    parser.add_argument("--write", action="store_true", help="fill the computed fields into the labels file")
    parser.add_argument("--seal-doc", type=Path, default=SEAL_DOC_PATH)
    parser.add_argument("--source-root", type=Path, default=REPO_ROOT, help="folder that holds data/external/ViFinQA")
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except Exception as error:  # noqa: BLE001 - a traceback could print a sealed report's path or a label value
        print(f"ERROR: stopped on an unexpected {type(error).__name__}; its message is not shown because it could "
              "name a sealed question's report.", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    if not args.labels.is_file():
        print(f"ERROR: labels file not found: {args.labels}", file=sys.stderr)
        return 2
    report_path = args.report or args.labels.with_name(args.labels.stem + REPORT_SUFFIX)
    inputs = [args.labels, args.seal_doc, HOLDOUT_DIR / SEALED_IDS_NAME]
    labels_path = args.labels.resolve()
    # Everything this script writes holds sealed per-question content, so it may only land in
    # the gitignored holdout folder and never on top of an input (review finding, 2026-11-27).
    problem = protected_output_problem(report_path, inputs)
    if problem is None and not report_path.name.endswith(REPORT_SUFFIX):
        problem = f"its name does not end with {REPORT_SUFFIX}"
    if problem:
        print(f"ERROR: the report may not be written to {report_path}: {problem}. Nothing written.", file=sys.stderr)
        return 2
    if args.write:
        problem = protected_output_problem(args.labels, [args.seal_doc, HOLDOUT_DIR / SEALED_IDS_NAME, report_path])
        problem = problem or write_refusal(args.seal_doc)
        if problem:
            print(f"ERROR: --write refused: {problem}. Nothing written.", file=sys.stderr)
            return 2
    try:
        labels = load_labels(args.labels)
    except LabelError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    checks, counts = check_file(labels, args.source_root)
    report = {
        "labels_file": str(args.labels),
        "labels_sha256_before": sha256_file(args.labels),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": dict(sorted(counts.items())),
        "labels": [
            {"case_id": c.case_id, "errors": [m for _, m in c.errors], "warnings": [m for _, m in c.warnings],
             "hand": c.hand, "computed": c.computed, "operands": c.operand_values}
            for c in checks
        ],
    }
    report_path = report_path.resolve()  # the canonical path that was checked
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(report_path, json.dumps(report, ensure_ascii=False, indent=1))

    wrote = False
    if args.write:
        if counts["with_errors"]:
            print("Not written: fix the labels with errors first (see the report).", file=sys.stderr)
        else:
            text = "".join(json.dumps(filled_label(label, check), ensure_ascii=False) + "\n"
                           for label, check in zip(labels, checks))
            write_atomic(labels_path, text)
            wrote = True
    summary = dict(sorted(counts.items()))
    summary["written"] = wrote
    print(json.dumps(summary, ensure_ascii=False))
    print(f"Per-label findings (labeller only, never paste into tracked files): {report_path}")
    return 0 if not counts["with_errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
