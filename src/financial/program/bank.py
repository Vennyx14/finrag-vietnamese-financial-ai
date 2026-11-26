"""Bank items of the program layer (bank phase 2, owner approval 2026-11-19 and 2026-11-22).

Credit institutions (21 commercial banks and EVF) print forms without Circular 200 line codes.
Phase 1 (``src.ingestion.credit_institution``) keys their face rows with ``bank_item``. This
module lets the template planner answer ten of those keys:

- ``BANK_LINES``: the items, the wordings that name them and the notes shown with them;
- ``resolve_bank_fact``: the fact for one company, fiscal year and scope; the latest report
  wins when reports differ (K22);
- ``bank_identity_checks``: identities of the same report and year column, run before an
  answer is shown (a FAIL rejects it with no number; one that cannot run is NOT_RUN with a
  Vietnamese warning, never a pass);
- ``bank_comparative_checks``: the same item in the other reports, a warning when a later
  report restates it.

The other nine keys are read only for the identities. Bank items are not offered to the
layer-3 LLM planner (its prompt does not change).
"""

import math
import re
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from src.financial.reasoning import AmbiguousFactError, MissingFactError, ReasoningError
from src.financial.verification import CheckSeverity, CheckStatus, VerificationCheck
from src.ingestion.credit_institution import (
    ANSWERABLE_BANK_ITEMS,
    CREDIT_INSTITUTION_TICKERS,
    EXPENSES_IN_PARENTHESES,
    EXPENSES_POSITIVE,
    bank_label_key,
)
from src.retrieval.ranking import RetrievalResult

BALANCE_SHEET = "balance_sheet"
INCOME_STATEMENT = "income_statement"
AMOUNT, CONTRA_ASSET, EXPENSE = "amount", "contra_asset", "expense"

# EVF prints no scope (statement_scope "other"). A question that names no scope reads that
# single report, with the note below (coordinator policy 2026-11-22, delegated by the owner).
UNSCOPED = "other"
UNSCOPED_TICKERS = frozenset({"EVF"})
UNSCOPED_ASSUMPTION = (
    "Báo cáo của {ticker} không ghi riêng hay hợp nhất; câu hỏi không nêu phạm vi nên số liệu "
    "lấy từ báo cáo duy nhất của {ticker} (báo cáo không ghi riêng/hợp nhất)."
)


class BankLine(NamedTuple):
    name: str                 # program item name (prefixed, so it never meets a Circular 200 name)
    bank_item: str            # key set by src.ingestion.credit_institution
    vietnamese_name: str
    statement: str
    kind: str                 # amount | contra_asset | expense
    phrases: Tuple[str, ...]  # lower-case wordings that name the item


# Wordings approved by the owner on 2026-11-22. A wording that also names something else
# ("dự phòng rủi ro chứng khoán", "tài sản cố định hữu hình", "cho vay khách hàng là tổ chức")
# leaves words over, so the template planner refuses it.
BANK_LINES: List[BankLine] = [
    BankLine("bank_deposits_at_other_cis", "deposits_at_other_credit_institutions", "Tiền gửi tại các TCTD khác",
             BALANCE_SHEET, AMOUNT, (
                 "tiền gửi tại các tổ chức tín dụng khác", "tiền gửi tại tổ chức tín dụng khác",
                 "tiền gửi tại các tctd khác", "tiền gửi tại tctd khác",
                 "tiền, vàng gửi tại các tổ chức tín dụng khác", "tiền, vàng gửi tại các tctd khác",
             )),
    BankLine("bank_customer_loans_gross", "customer_loans_gross", "Dư nợ cho vay khách hàng",
             BALANCE_SHEET, AMOUNT, ("tổng dư nợ cho vay khách hàng", "dư nợ cho vay khách hàng", "tổng dư nợ cho vay")),
    BankLine("bank_loan_loss_provision", "customer_loan_loss_provision", "Dự phòng rủi ro cho vay khách hàng",
             BALANCE_SHEET, CONTRA_ASSET, ("dự phòng rủi ro cho vay khách hàng", "dự phòng rủi ro")),
    BankLine("bank_total_assets", "total_assets", "Tổng tài sản",
             BALANCE_SHEET, AMOUNT, ("tổng cộng tài sản", "tổng tài sản có", "tổng tài sản")),
    BankLine("bank_total_liabilities", "total_liabilities", "Tổng nợ phải trả",
             BALANCE_SHEET, AMOUNT, ("tổng nợ phải trả", "nợ phải trả")),
    BankLine("bank_fixed_assets", "fixed_assets", "Tài sản cố định",
             BALANCE_SHEET, AMOUNT, ("tài sản cố định",)),
    BankLine("bank_intangible_fixed_assets", "intangible_fixed_assets", "Tài sản cố định vô hình",
             BALANCE_SHEET, AMOUNT, ("tài sản cố định vô hình", "tscđ vô hình", "tài sản vô hình")),
    BankLine("bank_profit_before_tax", "profit_before_tax", "Tổng lợi nhuận trước thuế",
             INCOME_STATEMENT, AMOUNT, (
                 "tổng lợi nhuận kế toán trước thuế", "lợi nhuận kế toán trước thuế",
                 "tổng lợi nhuận trước thuế", "lợi nhuận trước thuế", "lntt",
             )),
    BankLine("bank_profit_after_tax", "profit_after_tax", "Lợi nhuận sau thuế",
             INCOME_STATEMENT, AMOUNT, (
                 "lợi nhuận sau thuế thu nhập doanh nghiệp", "lợi nhuận kế toán sau thuế",
                 "lợi nhuận thuần sau thuế", "lợi nhuận sau thuế", "lnst", "lợi nhuận thuần",
             )),
    BankLine("bank_credit_provision_expense", "credit_provision_expense", "Chi phí dự phòng rủi ro tín dụng",
             INCOME_STATEMENT, EXPENSE, ("chi phí dự phòng rủi ro tín dụng", "trích lập dự phòng rủi ro tín dụng")),
]
BANK_LINES_BY_NAME: Dict[str, BankLine] = {line.name: line for line in BANK_LINES}
assert {line.bank_item for line in BANK_LINES} == set(ANSWERABLE_BANK_ITEMS)

# Wordings read under an assumption that is shown with the answer.
PHRASE_ASSUMPTIONS: Dict[str, str] = {
    "lợi nhuận thuần": (
        "Với ngân hàng, \"lợi nhuận thuần\" được hiểu là Lợi nhuận sau thuế trên báo cáo kết quả kinh doanh."
    ),
    "dự phòng rủi ro": (
        "\"Dự phòng rủi ro\" được hiểu là Dự phòng rủi ro cho vay khách hàng trên bảng cân đối kế toán."
    ),
    "tổng dư nợ cho vay": "Dư nợ cho vay khách hàng lấy theo số gộp (trước dự phòng rủi ro) trên bảng cân đối kế toán.",
    "tổng dư nợ cho vay khách hàng": (
        "Dư nợ cho vay khách hàng lấy theo số gộp (trước dự phòng rủi ro) trên bảng cân đối kế toán."
    ),
    "dư nợ cho vay khách hàng": (
        "Dư nợ cho vay khách hàng lấy theo số gộp (trước dự phòng rủi ro) trên bảng cân đối kế toán."
    ),
    "trích lập dự phòng rủi ro tín dụng": (
        "\"Trích lập dự phòng rủi ro tín dụng\" được hiểu là dòng Chi phí dự phòng rủi ro tín dụng "
        "trên báo cáo kết quả kinh doanh."
    ),
}
# "nợ" alone names total liabilities only in "tỷ lệ nợ trên ..." (owner approval 2026-11-22).
BANK_ALIASES: List[Tuple[str, str, str]] = [
    (r"(?<=tỷ lệ )nợ(?= trên\b)", "bank_total_liabilities",
     "\"Nợ\" trong \"tỷ lệ nợ trên ...\" được hiểu là Tổng nợ phải trả."),
]

# Provisions are printed negative (a deduction from loans) and provision expense may be printed
# either way, so both are read by size; the answer says so.
SIZE_ASSUMPTIONS: Dict[str, str] = {
    "bank_loan_loss_provision": (
        "Dự phòng rủi ro cho vay khách hàng được lấy theo độ lớn: báo cáo ghi số âm vì đây là khoản "
        "giảm trừ dư nợ cho vay."
    ),
    "bank_credit_provision_expense": (
        "Chi phí dự phòng rủi ro tín dụng được lấy theo độ lớn, vì báo cáo có thể ghi số âm hoặc số dương."
    ),
}
BANK_SIZE_ITEMS = frozenset(SIZE_ASSUMPTIONS)

# Coordinator policy 2026-11-22 (delegated by the owner): the row "Tiền, vàng gửi tại các TCTD
# khác" (KLB, SGB, MSB 2015; row III.1 of the form) counts as deposits at other credit
# institutions when a report has no row keyed so. The answer shows the printed wording.
FALLBACK_LABELS: Dict[str, frozenset] = {
    "bank_deposits_at_other_cis": frozenset({
        "tiền, vàng gửi tại các tctd khác", "tiền, vàng gửi tại các tổ chức tín dụng khác",
    }),
}
FALLBACK_NOTE = (
    "Báo cáo của {ticker} ghi dòng \"{label}\"; dòng này được tính là Tiền gửi tại các TCTD khác."
)

BANK_REFUSAL = (
    "Với ngân hàng và công ty tài chính, FinRAG hiện chỉ trả lời 10 chỉ tiêu trên bảng cân đối kế toán và "
    "báo cáo kết quả kinh doanh: tổng tài sản, tổng nợ phải trả, dư nợ cho vay khách hàng, dự phòng rủi ro "
    "cho vay khách hàng, tiền gửi tại các TCTD khác, tài sản cố định, tài sản cố định vô hình, tổng lợi nhuận "
    "trước thuế, lợi nhuận sau thuế và chi phí dự phòng rủi ro tín dụng (một chỉ tiêu, hoặc tỷ lệ, chênh lệch, "
    "tăng trưởng, so sánh giữa hai kỳ hoặc hai ngân hàng). Câu hỏi này nêu chỉ tiêu, số liệu thuyết minh hoặc "
    "phép tính chưa được hỗ trợ."
)


def is_bank_ticker(ticker: Optional[str]) -> bool:
    return bool(ticker) and ticker.upper() in CREDIT_INSTITUTION_TICKERS


def is_bank_item(name: Optional[str]) -> bool:
    return name in BANK_LINES_BY_NAME


def bank_phrase_table() -> List[Tuple[str, str]]:
    """(phrase, item) pairs, longest first so specific phrases win."""
    pairs = [(phrase, line.name) for line in BANK_LINES for phrase in line.phrases]
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def bank_display_name(name: str) -> str:
    return BANK_LINES_BY_NAME[name].vietnamese_name


def is_bank_balance_sheet_item(name: str) -> bool:
    return is_bank_item(name) and BANK_LINES_BY_NAME[name].statement == BALANCE_SHEET


def fact_matches_item(line: BankLine, fact: RetrievalResult) -> bool:
    """A credit-institution fact keyed as the item, or (deposits only) its fallback row."""
    if fact.schema_family != "credit_institution" or fact.statement_type != line.statement:
        return False
    if fact.bank_item == line.bank_item:
        return True
    return fact.bank_item is None and bank_label_key(fact.original_label) in FALLBACK_LABELS.get(line.name, ())


def is_fallback_fact(line: BankLine, fact: RetrievalResult) -> bool:
    return fact.bank_item != line.bank_item and fact_matches_item(line, fact)


class BankDataError(ReasoningError):
    """A bank fact exists but cannot answer as asked. The message is Vietnamese and shown as is."""


PROVISION_REVERSAL_MESSAGE = (
    "Không trả lời được: dòng Chi phí dự phòng rủi ro tín dụng của {ticker} năm {year} là khoản hoàn nhập "
    "(làm tăng lợi nhuận), nên không lấy theo độ lớn như một khoản chi phí."
)
PROVISION_SIGN_UNKNOWN_MESSAGE = (
    "Không trả lời được: không xác định được báo cáo của {ticker} năm {year} ghi chi phí bằng số âm hay số "
    "dương, nên không đọc được dòng Chi phí dự phòng rủi ro tín dụng."
)


def _usable(fact: RetrievalResult) -> bool:
    return not fact.quality_flag and math.isfinite(fact.value) and math.isfinite(fact.unit_scale)


def _same_value(a: float, b: float, unit: float) -> bool:
    """Two amounts agree to one printed unit."""
    return abs(a - b) <= unit


def item_candidates(line: BankLine, facts: Sequence[RetrievalResult]) -> List[RetrievalResult]:
    """Usable facts of the item; a fallback row only from a report with no row keyed as the item."""
    usable = [fact for fact in facts if _usable(fact) and fact_matches_item(line, fact)]
    keyed_documents = {fact.document_id for fact in usable if fact.bank_item == line.bank_item}
    return [
        fact for fact in usable
        if fact.bank_item == line.bank_item or fact.document_id not in keyed_documents
    ]


def resolve_bank_fact(
    retriever, ticker: str, year: int, item: str, statement_scope: str, report_year: Optional[int] = None
) -> RetrievalResult:
    """The bank fact for one company, fiscal year and scope.

    Flagged facts never answer. When several reports give the year, the latest report wins
    (K22, owner decision 2026-11-19); the comparative check warns when an earlier one differs.
    Two different values in the latest report refuse (AmbiguousFactError).
    """
    line = BANK_LINES_BY_NAME[item]
    facts = [
        fact for fact in retriever.bank_facts(ticker, year, statement_scope)
        if fact.year == year and fact.statement_scope == statement_scope
    ]
    candidates = item_candidates(line, facts)
    if report_year is not None:
        candidates = [fact for fact in candidates if fact.report_year == report_year]
    if not candidates:
        raise MissingFactError(f"No candidate fact satisfied validation rules for {ticker} {year} '{item}'")
    latest_year = max(fact.report_year or 0 for fact in candidates)
    latest = sorted(
        (fact for fact in candidates if (fact.report_year or 0) == latest_year),
        key=lambda fact: (bool(fact.is_comparative), fact.fact_id),
    )
    unit = max(fact.unit_scale for fact in latest)
    if any(not _same_value(fact.normalized_value, latest[0].normalized_value, unit) for fact in latest):
        values = sorted({fact.normalized_value for fact in latest})
        raise AmbiguousFactError(
            f"Multiple ambiguous facts found with conflicting values for {ticker} {year} '{item}': {values}"
        )
    fact = latest[0]
    if line.kind == EXPENSE:
        if fact.signed_value is None:
            raise BankDataError(PROVISION_SIGN_UNKNOWN_MESSAGE.format(ticker=ticker, year=year))
        if fact.signed_value > 0:
            raise BankDataError(PROVISION_REVERSAL_MESSAGE.format(ticker=ticker, year=year))
    return fact


def bank_lookup_value(item: str, fact: RetrievalResult) -> float:
    """The working value of a bank lookup: provisions by size, other items as printed."""
    return abs(fact.normalized_value) if item in BANK_SIZE_ITEMS else fact.normalized_value


# ---------------------------------------------------------------------------
# Identities of one report and year column, run before an answer is shown.
# ---------------------------------------------------------------------------

_CELL = re.compile(r"_r(\d+)_c(\d+)$")


def _key_value(facts: Sequence[RetrievalResult], key: str) -> Tuple[Optional[float], float]:
    """The one value of a keyed row in the column (None when absent or ambiguous), and its unit."""
    found = [fact for fact in facts if fact.bank_item == key and _usable(fact)]
    if not found:
        return None, 1.0
    unit = max(fact.unit_scale for fact in found)
    first = found[0].normalized_value
    if any(not _same_value(fact.normalized_value, first, unit) for fact in found):
        return None, unit
    return first, unit


def _key_fact(facts: Sequence[RetrievalResult], key: str) -> Optional[RetrievalResult]:
    found = [fact for fact in facts if fact.bank_item == key and _usable(fact)]
    return found[0] if len(found) == 1 else None


# Names of the reference rows, for the messages shown to the user.
_KEY_NAMES = {
    "total_assets": "Tổng tài sản",
    "total_liabilities_and_equity": "Tổng nợ phải trả và vốn chủ sở hữu",
    "total_liabilities": "Tổng nợ phải trả",
    "total_equity": "Tổng vốn chủ sở hữu",
    "customer_loans_net": "Cho vay khách hàng (thuần)",
    "customer_loans_gross": "Dư nợ cho vay khách hàng",
    "customer_loan_loss_provision": "Dự phòng rủi ro cho vay khách hàng",
    "profit_after_tax": "Lợi nhuận sau thuế",
    "profit_before_tax": "Tổng lợi nhuận trước thuế",
    "income_tax_expense": "Chi phí thuế TNDN",
    "profit_before_provision": "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng",
}


def _absent(facts: Sequence[RetrievalResult], key: str) -> bool:
    return not any(fact.bank_item == key and _usable(fact) for fact in facts)


def _reference_problem(
    name: str, facts: Sequence[RetrievalResult], keys: Sequence[str], where: str
) -> Optional[VerificationCheck]:
    """A check result when a row the identity reads cannot be trusted, else None.

    A row with an unknown unit scale cannot be compared on an assumed scale: NOT_RUN with a
    warning, never a pass. This is checked first, because two rows that differ only through an
    unknown scale do not establish a conflict. Two different values for one row among rows with
    known units refuse (FAIL, so no number is shown), as the resolver refuses two values for the
    answered row. An absent row is left to the identity (it may have a fallback).
    """
    for key in keys:
        if any(fact.bank_item == key and _usable(fact) and fact.unit_status == "unknown" for fact in facts):
            return _not_run(
                name,
                f"Chưa đối chiếu được đẳng thức vì không xác định được đơn vị của dòng {_KEY_NAMES.get(key, key)} "
                f"({where}).",
            )
    for key in keys:
        found = [fact for fact in facts if fact.bank_item == key and _usable(fact)]
        if not found:
            continue
        unit = max(fact.unit_scale for fact in found)
        if any(not _same_value(fact.normalized_value, found[0].normalized_value, unit) for fact in found):
            values = ", ".join(sorted({_amount(fact.normalized_value) for fact in found}))
            return _result(
                name, False,
                f"Dòng {_KEY_NAMES.get(key, key)} có nhiều giá trị khác nhau ({values}) trong cùng báo cáo và cột "
                f"năm ({where}), nên không đối chiếu được đẳng thức.",
            )
    return None


def _amount(value: float) -> str:
    return f"{value:,.0f}"


def _not_run(name: str, message: str) -> VerificationCheck:
    # NOT_RUN at WARNING severity: the verifier turns its message into a warning, never a pass.
    return VerificationCheck(check_name=name, status=CheckStatus.NOT_RUN, severity=CheckSeverity.WARNING, message=message)


def _result(name: str, passed: bool, message: str) -> VerificationCheck:
    return VerificationCheck(
        check_name=name, status=CheckStatus.PASS if passed else CheckStatus.FAIL,
        severity=CheckSeverity.CRITICAL, message=message,
    )


def _balance_identity(step_id: str, fact: RetrievalResult, column: Sequence[RetrievalResult]) -> VerificationCheck:
    """Total assets = total liabilities and equity; without that row, total liabilities + equity."""
    name = f"bank_identity_total_assets_{step_id}"
    where = f"báo cáo {fact.document_id}, cột năm {fact.year}"
    keys = ["total_assets", "total_liabilities_and_equity"]
    if _absent(column, "total_liabilities_and_equity"):
        keys += ["total_liabilities", "total_equity"]
    problem = _reference_problem(name, column, keys, where)
    if problem is not None:
        return problem
    total, unit_a = _key_value(column, "total_assets")
    resources, unit_b = _key_value(column, "total_liabilities_and_equity")
    if total is not None and resources is not None:
        unit = max(unit_a, unit_b)
        return _result(
            name, _same_value(total, resources, unit),
            f"Tổng tài sản = {_amount(total)}; Tổng nợ phải trả và vốn chủ sở hữu = {_amount(resources)} ({where}).",
        )
    liabilities, unit_c = _key_value(column, "total_liabilities")
    equity, unit_d = _key_value(column, "total_equity")
    if total is not None and resources is None and liabilities is not None and equity is not None:
        unit = max(unit_a, unit_c, unit_d)
        return _result(
            name, _same_value(total, liabilities + equity, unit),
            f"Không có dòng Tổng nợ phải trả và vốn chủ sở hữu; Tổng tài sản = {_amount(total)}, "
            f"Tổng nợ phải trả + Tổng vốn chủ sở hữu = {_amount(liabilities + equity)} ({where}).",
        )
    return _not_run(
        name,
        f"Chưa đối chiếu được Tổng tài sản với Tổng nợ phải trả và vốn chủ sở hữu của cùng báo cáo và cột năm "
        f"({where}), vì thiếu dòng hoặc một dòng có nhiều giá trị.",
    )


def _liabilities_identity(step_id: str, fact: RetrievalResult, column: Sequence[RetrievalResult]) -> VerificationCheck:
    """For a total-liabilities answer: total liabilities + equity = total assets (the row itself is checked)."""
    name = f"bank_identity_liabilities_{step_id}"
    where = f"báo cáo {fact.document_id}, cột năm {fact.year}"
    problem = _reference_problem(name, column, ["total_assets", "total_liabilities", "total_equity"], where)
    if problem is not None:
        return problem
    total, unit_a = _key_value(column, "total_assets")
    liabilities, unit_c = _key_value(column, "total_liabilities")
    equity, unit_d = _key_value(column, "total_equity")
    if total is None or liabilities is None or equity is None:
        return _not_run(
            name,
            f"Chưa đối chiếu được Tổng nợ phải trả + Tổng vốn chủ sở hữu với Tổng tài sản ({where}), vì thiếu dòng "
            "hoặc một dòng có nhiều giá trị.",
        )
    return _result(
        name, _same_value(total, liabilities + equity, max(unit_a, unit_c, unit_d)),
        f"Tổng nợ phải trả + Tổng vốn chủ sở hữu = {_amount(liabilities + equity)}; Tổng tài sản = {_amount(total)} "
        f"({where}).",
    )


def _loans_identity(step_id: str, fact: RetrievalResult, column: Sequence[RetrievalResult]) -> VerificationCheck:
    """Net customer loans = gross loans - provision.

    Phase 1 used this identity to tell the net row from the gross row, so it is not
    independent of the keys; it still catches a provision or loan row read from another column.
    """
    name = f"bank_identity_loans_{step_id}"
    where = f"báo cáo {fact.document_id}, cột năm {fact.year}"
    problem = _reference_problem(
        name, column, ["customer_loans_net", "customer_loans_gross", "customer_loan_loss_provision"], where
    )
    if problem is not None:
        return problem
    net, unit_a = _key_value(column, "customer_loans_net")
    gross, unit_b = _key_value(column, "customer_loans_gross")
    provision, unit_c = _key_value(column, "customer_loan_loss_provision")
    if net is None or gross is None or provision is None:
        return _not_run(
            name,
            f"Chưa đối chiếu được Cho vay khách hàng (thuần) với dư nợ gộp trừ dự phòng rủi ro ({where}), vì thiếu "
            "dòng hoặc một dòng có nhiều giá trị.",
        )
    expected = gross - abs(provision)
    return _result(
        name, _same_value(net, expected, max(unit_a, unit_b, unit_c)),
        f"Cho vay khách hàng (thuần) = {_amount(net)}; dư nợ gộp − dự phòng rủi ro = {_amount(gross)} − "
        f"{_amount(abs(provision))} = {_amount(expected)} ({where}).",
    )


def _profit_identity(step_id: str, fact: RetrievalResult, column: Sequence[RetrievalResult]) -> VerificationCheck:
    """Profit after tax = profit before tax + tax (tax with the sign it contributes)."""
    name = f"bank_identity_profit_after_tax_{step_id}"
    where = f"báo cáo {fact.document_id}, cột năm {fact.year}"
    problem = _reference_problem(name, column, ["profit_after_tax", "profit_before_tax", "income_tax_expense"], where)
    if problem is not None:
        return problem
    after, unit_a = _key_value(column, "profit_after_tax")
    before, unit_b = _key_value(column, "profit_before_tax")
    tax_fact = _key_fact(column, "income_tax_expense")
    if after is None or before is None or tax_fact is None or tax_fact.signed_value is None:
        return _not_run(
            name,
            f"Chưa đối chiếu được Lợi nhuận sau thuế với Tổng lợi nhuận trước thuế và chi phí thuế TNDN ({where}), "
            "vì thiếu dòng, một dòng có nhiều giá trị, hoặc không rõ báo cáo ghi chi phí bằng số âm hay số dương.",
        )
    tax = tax_fact.signed_value * tax_fact.unit_scale
    expected = before + tax
    return _result(
        name, _same_value(after, expected, max(unit_a, unit_b, tax_fact.unit_scale)),
        f"Lợi nhuận sau thuế = {_amount(after)}; Tổng lợi nhuận trước thuế − chi phí thuế TNDN = {_amount(before)} "
        f"− {_amount(abs(tax))} = {_amount(expected)} ({where})." if tax <= 0 else
        f"Lợi nhuận sau thuế = {_amount(after)}; Tổng lợi nhuận trước thuế + thuế TNDN ghi giảm = {_amount(before)} "
        f"+ {_amount(tax)} = {_amount(expected)} ({where}).",
    )


def _row(fact: RetrievalResult) -> Optional[int]:
    match = _CELL.search(fact.fact_id)
    return int(match.group(1)) if match else None


def _printed_signed(fact: RetrievalResult) -> Optional[float]:
    """A row of the income statement with the sign it contributes, read from the statement's convention."""
    if fact.sign_convention == EXPENSES_IN_PARENTHESES:
        return fact.normalized_value
    if fact.sign_convention == EXPENSES_POSITIVE:
        return -fact.normalized_value
    return None


def _provision_identity(step_id: str, fact: RetrievalResult, column: Sequence[RetrievalResult]) -> VerificationCheck:
    """Profit before tax = profit before provision + every row printed between the two.

    The provision expense is one of those rows; rows some banks print beside it (NVB X.2
    restructuring items, MSB 2015 reversals, SHB 2015 VAMC bonds) are used only here
    (coordinator policy 2026-11-22). Rows are read from the same table and column.
    """
    name = f"bank_identity_provision_{step_id}"
    where = f"báo cáo {fact.document_id}, cột năm {fact.year}"
    not_run = _not_run(
        name,
        f"Chưa đối chiếu được Tổng lợi nhuận trước thuế với lợi nhuận trước chi phí dự phòng và các dòng dự phòng "
        f"({where}), vì thiếu dòng, các dòng không cùng bảng, không rõ đơn vị, hoặc không rõ báo cáo ghi chi phí bằng "
        "số âm hay số dương.",
    )
    table = [other for other in column if other.table_id == fact.table_id and other.period_label == fact.period_label]
    problem = _reference_problem(name, table, ["profit_before_provision", "profit_before_tax"], where)
    if problem is not None:
        return problem
    before_provision = _key_fact(table, "profit_before_provision")
    before_tax = _key_fact(table, "profit_before_tax")
    if before_provision is None or before_tax is None:
        return not_run
    first, last, own = _row(before_provision), _row(before_tax), _row(fact)
    if first is None or last is None or own is None or not first < own < last:
        return not_run
    between = [other for other in table if (_row(other) or -1) > first and (_row(other) or -1) < last]
    if any(not _usable(other) or other.unit_status == "unknown" for other in between) or len(
        {_row(other) for other in between}
    ) != len(between):
        return not_run
    signed = [_printed_signed(other) for other in between]
    if any(value is None for value in signed):
        return not_run
    expected = before_provision.normalized_value + math.fsum(signed)
    unit = max(other.unit_scale for other in (before_provision, before_tax, *between))
    rows = "; ".join(f"{other.original_label} {_amount(value)}" for other, value in zip(between, signed))
    return _result(
        name, _same_value(before_tax.normalized_value, expected, unit),
        f"Tổng lợi nhuận trước thuế = {_amount(before_tax.normalized_value)}; lợi nhuận trước chi phí dự phòng "
        f"{_amount(before_provision.normalized_value)} cộng các dòng in giữa ({rows}) = {_amount(expected)} ({where}).",
    )


def bank_identity_checks(step_id: str, item: str, fact: RetrievalResult, report_facts: Sequence[RetrievalResult]) -> List[VerificationCheck]:
    """Identities of the answered fact's report and year column (owner decision 2026-11-22).

    ``report_facts`` are bank facts of the same company and scope; only the fact's own
    document and fiscal year are used. These facts never feed the answer.
    """
    column = [
        other for other in report_facts
        if other.document_id == fact.document_id and other.year == fact.year
        and other.statement_scope == fact.statement_scope
    ]
    line = BANK_LINES_BY_NAME[item]
    if line.statement == BALANCE_SHEET:
        checks = [_balance_identity(step_id, fact, column)]
        if line.bank_item == "total_liabilities":
            checks.append(_liabilities_identity(step_id, fact, column))
        if line.bank_item in ("customer_loans_gross", "customer_loan_loss_provision"):
            checks.append(_loans_identity(step_id, fact, column))
        return checks
    checks = [_profit_identity(step_id, fact, column)]
    if line.bank_item == "credit_provision_expense":
        checks.append(_provision_identity(step_id, fact, column))
    return checks


def bank_comparative_checks(step_id: str, item: str, fact: RetrievalResult, report_facts: Sequence[RetrievalResult]) -> List[VerificationCheck]:
    """The same item, year and scope in the other reports (K22: the latest report was used)."""
    line = BANK_LINES_BY_NAME[item]
    others = [
        other for other in item_candidates(line, report_facts)
        if other.document_id != fact.document_id and other.year == fact.year
        and other.statement_scope == fact.statement_scope
    ]
    checks: List[VerificationCheck] = []
    if is_fallback_fact(line, fact):
        checks.append(VerificationCheck(
            check_name=f"bank_printed_label_{step_id}", status=CheckStatus.WARNING, severity=CheckSeverity.WARNING,
            message=FALLBACK_NOTE.format(ticker=fact.ticker, label=fact.original_label),
        ))
    name = f"bank_comparative_{step_id}"
    if not others:
        checks.append(VerificationCheck(
            check_name=name, status=CheckStatus.NOT_RUN, severity=CheckSeverity.INFO,
            message=f"No other report gives {item} of {fact.ticker} for {fact.year}; comparative check not run.",
        ))
        return checks
    differing = [
        other for other in others
        if not _same_value(other.normalized_value, fact.normalized_value, max(other.unit_scale, fact.unit_scale))
    ]
    if not differing:
        checks.append(VerificationCheck(
            check_name=name, status=CheckStatus.PASS, severity=CheckSeverity.CRITICAL,
            message=f"The other reports give the same {item} of {fact.ticker} for {fact.year}.",
        ))
        return checks
    listed = "; ".join(
        f"báo cáo năm {other.report_year} ghi {_amount(other.normalized_value)}"
        for other in sorted(differing, key=lambda other: (other.report_year or 0, other.fact_id))
    )
    checks.append(VerificationCheck(
        check_name=name, status=CheckStatus.WARNING, severity=CheckSeverity.WARNING,
        message=(
            f"{line.vietnamese_name} của {fact.ticker} năm {fact.year} khác giữa các báo cáo ({listed}; báo cáo năm "
            f"{fact.report_year} ghi {_amount(fact.normalized_value)}). Hệ thống dùng báo cáo mới nhất (năm "
            f"{fact.report_year}), vì báo cáo sau có thể trình bày lại số liệu."
        ),
    ))
    return checks
