"""Synthetic reports and labels for the P5 holdout tools (no sealed data, no real report).

The report pages imitate the OCR text files: pages split by "===== PAGE N =====", tables
as inline HTML. Labels follow docs/holdout_v1_labels.md.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

TICKER = "AAA"
YEAR = 2024
DOCUMENT = f"{TICKER}_financial_statements_{YEAR}_consolidated"
SOURCE_PATH = f"data/external/ViFinQA/financial_statements/{TICKER}/{YEAR}/{DOCUMENT}/{DOCUMENT}_extracted.txt"

BALANCE_SHEET_PAGE = """BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT
Tại ngày 31 tháng 12 năm 2024
Đơn vị tính: VND
<table>
<tr><td>TÀI SẢN</td><td>Mã số</td><td>Thuyết minh</td><td>31/12/2024</td><td>01/01/2024</td></tr>
<tr><td>TỔNG CỘNG TÀI SẢN</td><td>270</td><td></td><td>2.998.867.342.581</td><td>2.325.314.422.750</td></tr>
<tr><td>VỐN CHỦ SỞ HỮU</td><td>400</td><td>20</td><td>1.200.000.000.000</td><td>1.000.000.000.000</td></tr>
<tr><td>Tiền</td><td>111</td><td></td><td>963.717.122.052237.314.356.418</td><td></td></tr>
</table>
"""

INCOME_PAGE = """BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT
Đơn vị tính: triệu đồng
<table>
<tr><td>CHỈ TIÊU</td><td>Mã số</td><td>Năm nay</td><td>Năm trước</td></tr>
<tr><td>Doanh thu thuần về bán hàng và cung cấp dịch vụ</td><td>10</td><td>500.000</td><td>400.000</td></tr>
<tr><td>Lợi nhuận sau thuế thu nhập doanh nghiệp</td><td>60</td><td>150.000</td><td>(20.000)</td></tr>
<tr><td>Lãi cơ bản trên cổ phiếu (VND)</td><td>70</td><td>1.234</td><td>(567)</td></tr>
<tr><td>Tỷ suất lợi nhuận gộp (%)</td><td></td><td>17,08</td><td>15,50</td></tr>
</table>
"""

# name -> (page, row, column_index, statement, line_code, column header, fiscal_year, printed value, unit, kind)
CELLS = {
    "assets_2024": (2, 1, 3, "balance_sheet", "270", "31/12/2024", 2024, "2.998.867.342.581", "VND", "amount"),
    "equity_close": (2, 2, 3, "balance_sheet", "400", "31/12/2024", 2024, "1.200.000.000.000", "VND", "amount"),
    "equity_open": (2, 2, 4, "balance_sheet", "400", "01/01/2024", 2023, "1.000.000.000.000", "VND", "amount"),
    "cash_glued": (2, 3, 3, "balance_sheet", "111", "31/12/2024", 2024, "963.717.122.052237.314.356.418", "VND", "amount"),
    "revenue_2024": (3, 1, 2, "income_statement", "10", "Năm nay", 2024, "500.000", "triệu đồng", "amount"),
    "revenue_2023": (3, 1, 3, "income_statement", "10", "Năm trước", 2023, "400.000", "triệu đồng", "amount"),
    "profit_2024": (3, 2, 2, "income_statement", "60", "Năm nay", 2024, "150.000", "triệu đồng", "amount"),
    "profit_2023": (3, 2, 3, "income_statement", "60", "Năm trước", 2023, "(20.000)", "triệu đồng", "amount"),
    "eps_2024": (3, 3, 2, "income_statement", "70", "Năm nay", 2024, "1.234", "VND", "per_share"),
    "margin_2024": (3, 4, 2, "income_statement", None, "Năm nay", 2024, "17,08", "%", "percent"),
    "margin_2023": (3, 4, 3, "income_statement", None, "Năm trước", 2023, "15,50", "%", "percent"),
}
ROWS = {
    (2, 1): ["TỔNG CỘNG TÀI SẢN", "270", "", "2.998.867.342.581", "2.325.314.422.750"],
    (2, 2): ["VỐN CHỦ SỞ HỮU", "400", "20", "1.200.000.000.000", "1.000.000.000.000"],
    (2, 3): ["Tiền", "111", "", "963.717.122.052237.314.356.418", ""],
    (3, 1): ["Doanh thu thuần về bán hàng và cung cấp dịch vụ", "10", "500.000", "400.000"],
    (3, 2): ["Lợi nhuận sau thuế thu nhập doanh nghiệp", "60", "150.000", "(20.000)"],
    (3, 3): ["Lãi cơ bản trên cổ phiếu (VND)", "70", "1.234", "(567)"],
    (3, 4): ["Tỷ suất lợi nhuận gộp (%)", "", "17,08", "15,50"],
}


def write_report(root: Path) -> Path:
    """Write the synthetic AAA 2024 consolidated OCR file under root; return its path."""
    path = root / SOURCE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "===== PAGE 1 =====\nCÔNG TY CỔ PHẦN AAA\n===== PAGE 2 =====\n" + BALANCE_SHEET_PAGE
    text += "===== PAGE 3 =====\n" + INCOME_PAGE
    path.write_text(text, encoding="utf-8")
    return path


def operand(name: str, **overrides: Any) -> Dict[str, Any]:
    page, row, column_index, statement, line_code, column, fiscal_year, printed, unit, kind = CELLS[name]
    item = {
        "name": name,
        "kind": kind,
        "ticker": TICKER,
        "report_year": YEAR,
        "fiscal_year": fiscal_year,
        "scope": "consolidated",
        "statement": statement,
        "source_path": SOURCE_PATH,
        "page": page,
        "table": 0,
        "row": row,
        "column_index": column_index,
        "row_cells": list(ROWS[(page, row)]),
        "column": column,
        "line_code": line_code,
        "printed_value": printed,
        "printed_unit": unit,
        "unit_evidence": f"trang {page}: Đơn vị tính",
    }
    item.update(overrides)
    return item


def constant(name: str, value: str) -> Dict[str, Any]:
    return {"name": name, "kind": "constant", "value": value, "source": "question"}


def value_label(
    qid: int,
    operands: List[Dict[str, Any]],
    program: List[Dict[str, Any]],
    gold_unit: str,
    question: Optional[str] = None,
    **overrides: Any,
) -> Dict[str, Any]:
    label = {
        "case_id": f"HV1_{qid:04d}",
        "source_question_id": qid,
        "question": question or f"Câu hỏi tổng hợp số {qid} của AAA năm 2024 là bao nhiêu?",
        "split": "holdout_v1",
        "labeler": "test-labeller",
        "labelled_on": "2026-11-27",
        "label_origin": "pre-run",
        "review_status": "agent_labelled_not_human_verified",
        "tickers": [TICKER],
        "ground_truth_status": "ANSWERABLE",
        "expected_system_behavior": "RESOLVE_AND_CALCULATE",
        "label_confidence": "certain",
        "evidence_confidence": "HAI_NGUON",
        "cross_check": "test fixture: the same cell is used everywhere",
        "operands": operands,
        "program": program,
        "gold_unit": gold_unit,
    }
    label.update(overrides)
    return label


def refusal_label(qid: int, status: str, expected: str, question: Optional[str] = None, **overrides: Any) -> Dict[str, Any]:
    label = {
        "case_id": f"HV1_{qid:04d}",
        "source_question_id": qid,
        "question": question or f"Câu hỏi tổng hợp số {qid} không trả lời được?",
        "split": "holdout_v1",
        "labeler": "test-labeller",
        "labelled_on": "2026-11-27",
        "label_origin": "pre-run",
        "review_status": "agent_labelled_not_human_verified",
        "tickers": [TICKER],
        "ground_truth_status": status,
        "expected_system_behavior": expected,
        "label_confidence": "certain",
        "refusal_reason": "test fixture",
    }
    label.update(overrides)
    return label


def identity_label(qid: int, name: str = "assets_2024", gold_unit: str = "tỷ đồng", **overrides: Any) -> Dict[str, Any]:
    return value_label(qid, [operand(name)], [{"id": "answer", "op": "identity", "args": [name]}], gold_unit, **overrides)


def write_labels(path: Path, labels: List[Dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(label, ensure_ascii=False) + "\n" for label in labels), encoding="utf-8")
    return path
