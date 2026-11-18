"""Financial semantics: unit scaling, statement types, and period semantics for FinRAG.

Preserves provenance and strict separation between declared source metadata and inferred normalization.
"""

import re
import unicodedata
from typing import Optional, Tuple

OPENING_DATE_REGEX = re.compile(r"\b0?1[/.-]0?1\b", re.IGNORECASE)
OPENING_KEYWORD_REGEX = re.compile(r"\b(đầu\s*năm|đầu\s*kỳ|ngày\s*đầu\s*năm)\b", re.IGNORECASE)

UNIT_BILLION_REGEX = re.compile(r"\b(tỷ|ty)\b", re.IGNORECASE)
UNIT_MILLION_REGEX = re.compile(r"\b(triệu|trieu|triêu)\b", re.IGNORECASE)
UNIT_THOUSAND_REGEX = re.compile(r"\b(nghìn|ngàn|ngân)\b", re.IGNORECASE)
UNIT_VND_REGEX = re.compile(r"\b(vnd|đồng|dong|đống|đông)\b", re.IGNORECASE)

# Rows that state an amount per share (K26). OCR variants seen in the corpus:
# "cơ bán", "suv giảm", "cố phiếu", "có phiếu".
_SHARE = r"c[ổốóoô]\s*phi[ếêe]u"
PER_SHARE_LABEL_REGEX = re.compile(
    r"(?:c[ơo]\s*b[ảáàa]n|su[yv]\s*gi[ảáàa]m|pha\s*lo[ãa]ng|l[ãa]i|l[ỗo]\)?|c[ổo]\s*t[ứu]c)\s*"
    rf"tr[êe]n\s*(?:m[ỗo]i\s*)?(?:m[ộo]t\s*)?{_SHARE}"
    rf"|(?:vn[dđ]|đồng)\s*/\s*(?:1\s*)?{_SHARE}"
    r"|\bper\s+share\b",
    re.IGNORECASE,
)
# "Lợi nhuận để tính lãi cơ bản trên cổ phiếu" is an amount used to compute EPS.
PER_SHARE_EXCLUDE_REGEX = re.compile(r"để\s*tính|used\s+to\s+calculate", re.IGNORECASE)

# Standard Circular 200 / 133 Line Codes
BALANCE_SHEET_CODES = {
    "100", "110", "111", "112", "120", "121", "122", "123", "130", "131", "132", "136", "137",
    "140", "141", "149", "150", "151", "152", "153", "154", "155",
    "200", "210", "211", "212", "213", "214", "215", "216", "220", "221", "222", "223", "227", "228", "229",
    "240", "241", "242", "250", "251", "252", "253", "254", "255", "260", "261", "262", "268",
    "270",  # Total Assets
    "300",  # Total Liabilities
    "310", "311", "312", "313", "314", "315", "316", "317", "318", "319", "320", "321", "322",
    "330", "331", "332", "333", "334", "335", "336", "337", "338", "339", "340", "341", "342",
    "400",  # Total Equity
    "410", "411", "412", "413", "414", "415", "416", "417", "418", "419", "420", "421", "422",
    "429", "430", "439", "440",
}

INCOME_STATEMENT_CODES = {
    "01", "02", "10", "11", "20", "21", "22", "23", "25", "26", "30", "31", "32", "40", "50", "51", "52", "70", "71",
}

CASH_FLOW_ANCHOR_CODES = {"20", "30", "40", "50", "60", "70"}
CASH_FLOW_LABEL_REGEX = re.compile(
    r"^(?:(?:\d+[a-z]?|[ivx]+)\s+)?(?:lu\s*u\s*chuyen\s*tien|tien\s*thuan\s*tu|lctt|"
    r"tien\s*(?:va\s*)?(?:cac\s*khoan\s*)?tuong\s*duong\s*tien\s*(?:dau|cuoi)\s*(?:ky|nam)|"
    r"cash\s*flows?|net\s*cash|cash\s*and\s*cash\s*equivalents)\b"
)
_DISTINCT_INCOME_LABELS = {
    "10": r"doanh thu thuan|net revenue",
    "11": r"gia von hang ban|cost of (?:goods sold|sales)",
    "20": r"loi nhuan gop|gross profit",
    "21": r"doanh thu (?:hoat dong )?tai chinh|finance income",
    "22": r"chi phi tai chinh|finance costs?",
    "30": r"(?:loi nhuan|lo) thuan tu hoat dong kinh doanh|operating (?:profit|loss)",
    "40": r"loi nhuan khac|other profit",
    "50": r"loi nhuan (?:ke toan )?truoc thue|profit before tax",
    "60": r"loi nhuan sau thue|profit after tax",
}
STATEMENT_HEADINGS = (
    ("cash_flow", re.compile(r"^(?:bao cao luu chuyen tien te|cash flow statement|statements? of cash flows?|(?:mau (?:so )?)?b\s*03\s*dn)\b")),
    ("income_statement", re.compile(r"^(?:bao cao ket qua (?:hoat dong )?kinh doanh|income statement|(?:mau (?:so )?)?b\s*02\s*dn)\b")),
    ("balance_sheet", re.compile(r"^(?:bang can doi ke toan|balance sheet|(?:mau (?:so )?)?b\s*01\s*dn)\b")),
    ("notes", re.compile(r"^(?:thuyet minh bao cao tai chinh|notes to (?:the )?|(?:mau (?:so )?)?b\s*09\s*dn)\b")),
)


def _statement_text(text: str) -> str:
    """Fold diacritics and OCR punctuation for matching only."""
    folded = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in folded if not unicodedata.combining(c))).strip()


def statement_type_from_heading(prose: str) -> Optional[str]:
    """Read the nearest statement heading or form identifier before a table."""
    for line in reversed(prose.splitlines()):
        text = _statement_text(line)
        for statement, pattern in STATEMENT_HEADINGS:
            if pattern.match(text):
                return statement
    return None


def statement_type_from_label(line_code: str, label: str) -> Optional[str]:
    """Identify rows with wording that distinguishes cash flow from income."""
    if not re.fullmatch(r"\d{2}[a-z]?", line_code, re.IGNORECASE):
        return None
    text = _statement_text(label)
    if CASH_FLOW_LABEL_REGEX.match(text):
        return "cash_flow"
    income_label = _DISTINCT_INCOME_LABELS.get(line_code)
    if (income_label and re.search(income_label, text)) or (line_code in {"70", "71"} and is_per_share_label(label)):
        return "income_statement"
    return None


def parse_unit_scale(unit_str: Optional[str]) -> Tuple[float, str, Optional[str]]:
    """Parse reporting unit string into numeric scale multiplier and status.

    Returns:
        (scale_multiplier, unit_status, normalized_unit_name)
        scale_multiplier: float (1.0 for VND, 1e3 for nghìn, 1e6 for triệu, 1e9 for tỷ)
        unit_status: 'declared' if explicitly identified from header/label, 'unknown' if missing
        normalized_unit_name: cleaned unit string (e.g. 'VND', 'triệu VND')
    """
    if not unit_str or not str(unit_str).strip():
        return (1.0, "unknown", None)

    cleaned = str(unit_str).strip()
    u_lower = cleaned.lower()

    # Check from highest to lowest multiplier
    if UNIT_BILLION_REGEX.search(u_lower):
        return (1_000_000_000.0, "declared", "tỷ VND")
    if UNIT_MILLION_REGEX.search(u_lower):
        return (1_000_000.0, "declared", "triệu VND")
    if UNIT_THOUSAND_REGEX.search(u_lower):
        return (1_000.0, "declared", "nghìn VND")
    if UNIT_VND_REGEX.search(u_lower):
        return (1.0, "declared", "VND")

    return (1.0, "unknown", cleaned)


def is_per_share_label(label: Optional[str]) -> bool:
    """Return True when a row states an amount per share (EPS, dividend per share).

    Reports print these in đồng per share even inside tables stated in thousands
    or millions of đồng, so the table's scale must not be applied to them (K26).
    """
    if not label:
        return False
    return bool(PER_SHARE_LABEL_REGEX.search(label)) and not PER_SHARE_EXCLUDE_REGEX.search(label)


def is_opening_period_label(period_label: Optional[str]) -> bool:
    """Determine whether a period column header represents an opening balance.

    Matches:
    - 'Số đầu năm', 'Đầu kỳ', 'Ngày đầu năm'
    - '01/01/YYYY', '1/1/YYYY', '01-01-YYYY'
    """
    if not period_label or not str(period_label).strip():
        return False

    p_lower = str(period_label).strip().lower()

    if OPENING_KEYWORD_REGEX.search(p_lower):
        return True

    if OPENING_DATE_REGEX.search(p_lower):
        return True

    return False


def infer_statement_type(
    line_code: Optional[str],
    original_label: Optional[str] = None,
    period_label: Optional[str] = None,
    table_statement_type: Optional[str] = None,
) -> Optional[str]:
    """Infer the financial statement type from line code and label semantics.

    Returns:
        'balance_sheet', 'income_statement', 'cash_flow', or None
    """
    code_clean = str(line_code).strip() if line_code else ""
    lbl_clean = str(original_label).strip().lower() if original_label else ""

    row_statement = statement_type_from_label(code_clean, lbl_clean)
    if row_statement:
        return row_statement
    if table_statement_type == "cash_flow" and re.fullmatch(r"\d{2}[a-z]?", code_clean, re.IGNORECASE):
        return "cash_flow"

    # Special handling for overloaded Line Code 60 (K5)
    if code_clean == "60":
        if any(kw in lbl_clean for kw in ["tiền", "tương đương tiền", "lưu chuyển"]):
            return "cash_flow"
        if any(kw in lbl_clean for kw in ["lợi nhuận", "sau thuế", "tndn", "thu nhập"]):
            return "income_statement"
        # If label is ambiguous, inspect balance vs flow keywords
        return "income_statement"

    # Line code based classification
    if code_clean in BALANCE_SHEET_CODES:
        return "balance_sheet"

    if code_clean in INCOME_STATEMENT_CODES:
        return "income_statement"

    # Label fallback
    if any(kw in lbl_clean for kw in ["lưu chuyển tiền", "tiền thuần từ", "lctt"]):
        return "cash_flow"
    if any(kw in lbl_clean for kw in ["bảng cân đối", "tổng cộng tài sản", "nguồn vốn", "nợ phải trả", "vốn chủ sở hữu"]):
        return "balance_sheet"
    if any(kw in lbl_clean for kw in ["kết quả kinh doanh", "doanh thu thuần", "lợi nhuận gộp"]):
        return "income_statement"

    return None
