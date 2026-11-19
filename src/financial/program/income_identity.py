"""How line 22 (financial expense) is read inside net financial profit (21 − 22).

Owner decision 2026-11-18 (P4.5 review, finding 1): reports print line 22 either as a
positive amount or in parentheses, and the parentheses can mean a genuine negative expense
(a provision reversal larger than the other costs). The line-30 identity of the income
statement tells them apart:

    30 = 20 + (21 − 22) + 24 − (25 + 26)

If it holds with line 22 taken by its size, the size is used; if it holds only with the
printed sign, the signed value is used; if neither holds, or line 20, 21 or 30 is missing or
printed twice with two values, the question is refused and no number is shown.

Rows are taken from the table that holds the line-22 fact, in the same column (report,
fiscal year, comparative or not) and scope, without quality flags. Within one table each
line code names one row; labels of cash-flow rows ("lưu chuyển", "tiền") are excluded and
line 24 must name a joint venture or associate. Lines 24, 25 and 26 count as zero when the
table has no such row (a separate statement has no line 24). A row that is printed but
carries a quality flag is not absent: when every row of an identity code is flagged, its
value is unknown, so the identity does not run and the question is refused (P4.5 review). Expenses 25 and 26 are taken by
their size, like every catalog expense; line 24 keeps its sign (a share of a loss is negative).

The table, not the whole report, is used because notes repeat these codes with other values
(a scan of the parquet on 2026-11-18 found fewer missing rows with the table rule than with
the whole report, and no column that fits with report rows and label words but not with the
table rule). The answer's line 21 may come from another
report that repeats the figure (the fact resolver's choice, reconciled by the comparative
check); the identity decides only how line 22 is read.
"""

from typing import Dict, List, NamedTuple, Optional, Sequence

from src.financial.calculator import FinancialCalculationError
from src.financial.program.models import Program
from src.financial.schema import CheckStatus
from src.financial.verification import CheckSeverity, VerificationCheck
from src.retrieval.ranking import RetrievalResult

NET_FINANCIAL_ITEM = "net_financial_profit"
INCOME_ITEM = "financial_income"
EXPENSE_ITEM = "financial_expense"
EXPENSE_LINE_CODE = "22"
REQUIRED_CODES = ("20", "21", "30")
OPTIONAL_CODES = ("24", "25", "26")
IDENTITY_CODES = REQUIRED_CODES + OPTIONAL_CODES
CASH_FLOW_WORDS = ("lưu chuyển", "tiền")
ASSOCIATES_WORDS = ("liên doanh", "liên kết")
# Each printed figure is rounded to half a unit of the table's scale and line 30 is computed
# from unrounded amounts, so seven figures can differ by up to 3.5 units.
ROUNDING_UNITS = 4

SIZE, SIGNED = "magnitude", "signed"

IDENTITY_TEXT = "Mã số 30 = 20 + (21 − 22) + 24 − (25 + 26)"
CHECK_PREFIX = "program_identity_30_"
# Rows of one line code for one company, year and scope, across reports and their notes.
RETRIEVE_TOP_K = 200


class ExpenseReading(NamedTuple):
    """How line 22 is read: SIZE, SIGNED, or None (refuse). ``ran`` is False when a row was missing
    or printed only with a quality flag.

    ``reason`` is the short reason shown on a refusal, with no amounts; ``message`` adds the
    rows that were compared and is kept in the verification check.
    """

    reading: Optional[str]
    ran: bool
    reason: str
    message: str


def identity_expense_steps(program: Program) -> Dict[str, str]:
    """Line-22 lookups that are subtracted from a line-21 lookup of the same company, year and scope.

    The template planner writes net financial profit this way and writes no other difference
    of these two lines; the step IDs map to the line-21 lookup they are subtracted from.
    """
    steps: Dict[str, str] = {}
    for step in program.steps:
        if step.op != "diff" or len(step.operands) != 2:
            continue
        income, expense = (program.step(operand) for operand in step.operands)
        if (
            income.op == "lookup" and expense.op == "lookup"
            and income.item == INCOME_ITEM and expense.item == EXPENSE_ITEM
            and (income.ticker, income.year, income.statement_scope)
            == (expense.ticker, expense.year, expense.statement_scope)
        ):
            steps[expense.step_id] = income.step_id
    return steps


def _same_table(expense: RetrievalResult, facts: Sequence[RetrievalResult]) -> List[RetrievalResult]:
    """Rows of the expense's table and column, flagged or not (cash-flow labels excluded)."""
    return [
        fact
        for fact in facts
        if fact.table_id == expense.table_id
        and fact.document_id == expense.document_id
        and fact.year == expense.year
        and fact.is_comparative == expense.is_comparative
        and fact.statement_scope == expense.statement_scope
        and not any(word in (fact.original_label or "").lower() for word in CASH_FLOW_WORDS)
    ]


def _line(rows: Sequence[RetrievalResult], code: str) -> List[float]:
    values = {
        row.normalized_value
        for row in rows
        if row.line_code == code
        and (code != "24" or any(word in (row.original_label or "").lower() for word in ASSOCIATES_WORDS))
    }
    return sorted(values)


def _amount(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


def read_financial_expense(expense: RetrievalResult, facts: Sequence[RetrievalResult]) -> ExpenseReading:
    """Decide how a line-22 fact is read from line 30 of its own table (see the module note)."""
    where = f"bảng {expense.table_id}, năm {expense.year}"
    printed = _same_table(expense, facts)
    rows = [row for row in printed if not row.quality_flag]
    values: Dict[str, float] = {}
    for code in IDENTITY_CODES:
        found = _line(rows, code)
        if not found and _line(printed, code):
            # Printed but every copy is flagged: its value is unknown, not zero.
            reason = (
                f"Mã số {code} trong {where} bị đánh dấu lỗi dữ liệu, nên không đối chiếu được Chi phí tài chính "
                f"(Mã số 22) với Lợi nhuận thuần từ hoạt động kinh doanh ({IDENTITY_TEXT})."
            )
            return ExpenseReading(None, False, reason, reason)
        if len(found) > 1:
            reason = (
                f"Mã số {code} có nhiều giá trị khác nhau trong {where}, nên không đối chiếu được "
                f"Chi phí tài chính (Mã số 22) với Lợi nhuận thuần từ hoạt động kinh doanh ({IDENTITY_TEXT})."
            )
            return ExpenseReading(None, False, reason, reason)
        if not found:
            if code in REQUIRED_CODES:
                reason = (
                    f"Không đọc được Mã số {code} trong {where}, nên không đối chiếu được Chi phí tài chính "
                    f"(Mã số 22) với Lợi nhuận thuần từ hoạt động kinh doanh ({IDENTITY_TEXT})."
                )
                return ExpenseReading(None, False, reason, reason)
            found = [0.0]
        values[code] = found[0]

    rest = values["20"] + values["21"] + values["24"] - abs(values["25"]) - abs(values["26"])
    tolerance = max(ROUNDING_UNITS * (expense.unit_scale or 1.0), 1.0)
    size_gap = abs(rest - abs(expense.normalized_value) - values["30"])
    signed_gap = abs(rest - expense.normalized_value - values["30"])
    stated = (
        f"Trong {where}: Mã số 20 = {_amount(values['20'])}, 21 = {_amount(values['21'])}, "
        f"22 = {_amount(expense.normalized_value)}, 24 = {_amount(values['24'])}, 25 = {_amount(values['25'])}, "
        f"26 = {_amount(values['26'])}, 30 = {_amount(values['30'])}."
    )
    if size_gap <= tolerance:
        reason = f"{IDENTITY_TEXT} khớp khi Mã số 22 lấy theo độ lớn."
        return ExpenseReading(SIZE, True, reason, f"{reason} {stated}")
    if signed_gap <= tolerance:
        reason = f"{IDENTITY_TEXT} chỉ khớp khi Mã số 22 giữ dấu ghi trên báo cáo."
        return ExpenseReading(SIGNED, True, reason, f"{reason} {stated}")
    reason = f"{IDENTITY_TEXT} của {where} không khớp với Mã số 22 theo độ lớn hay theo dấu ghi trên báo cáo."
    return ExpenseReading(
        None, True, reason,
        f"{reason} Lệch {_amount(size_gap)} theo độ lớn, {_amount(signed_gap)} theo dấu. {stated}",
    )


def working_value(reading: ExpenseReading, expense: RetrievalResult) -> float:
    """The value of line 22 used in 21 − 22 under a reading that ran and fits."""
    return expense.normalized_value if reading.reading == SIGNED else abs(expense.normalized_value)


def signed_reading_note(expense: RetrievalResult) -> str:
    """Shown to the user when line 22 keeps a negative sign."""
    return (
        f"Chi phí tài chính (Mã số 22) của {expense.ticker} năm {expense.year} ghi số âm "
        f"({_amount(expense.normalized_value)}); chỉ cách đọc giữ dấu này khớp với Lợi nhuận thuần từ "
        f"hoạt động kinh doanh (Mã số 30) của cùng bảng, nên số âm được giữ khi tính."
    )


def identity_check(step_id: str, reading: ExpenseReading) -> VerificationCheck:
    """The line-30 check of one line-22 lookup: PASS, FAIL, or NOT_RUN when a row is missing or flagged."""
    if reading.reading is not None:
        status = CheckStatus.PASS
    else:
        status = CheckStatus.FAIL if reading.ran else CheckStatus.NOT_RUN
    return VerificationCheck(
        check_name=f"{CHECK_PREFIX}{step_id}", status=status, severity=CheckSeverity.CRITICAL, message=reading.message
    )


class IdentityRefusal(FinancialCalculationError):
    """Raised by the executor when line 30 decides no reading of line 22; no number is shown."""

    def __init__(self, check: VerificationCheck, reason: str):
        super().__init__(reason)
        self.check = check
        self.reason = reason
