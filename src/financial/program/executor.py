"""Execute a program with the tested fact resolver and arithmetic. No generated code runs."""

import math
from typing import Dict, List, Optional

from src.financial.calculator import (
    UnitMismatchError,
    compute_difference,
    compute_percentage_change,
    compute_ratio,
)
from src.financial.program.bank import bank_lookup_value, is_bank_item, resolve_bank_fact
from src.financial.program.catalog import EXPENSE_ITEMS, display_name
from src.financial.program.income_identity import (
    IDENTITY_CODES,
    RETRIEVE_TOP_K,
    SIGNED,
    IdentityRefusal,
    identity_check,
    identity_expense_steps,
    read_financial_expense,
    signed_reading_note,
    working_value,
)
from src.financial.program.models import (
    Program,
    ProgramStep,
    SELECTION_OPERATIONS,
    series_operands,
    series_problem,
)
from src.financial.reasoning import AmbiguousFactError, FinancialReasoningEngine, MissingFactError, ReasoningError
from src.financial.result import CalculationStep, ExecutionTrace, FinancialResult, fact_to_evidence
from src.pipeline.query import FinancialQuery
from src.retrieval.ranking import RetrievalResult


def lookup_value(step: ProgramStep, fact: RetrievalResult) -> float:
    """Return the step's working value. The fact keeps its reported sign."""
    if is_bank_item(step.item):
        return bank_lookup_value(step.item, fact)
    return abs(fact.normalized_value) if step.item in EXPENSE_ITEMS else fact.normalized_value


# Shown to the user in place of the calculator's English note on a negative base period.
NEGATIVE_BASE_WARNING = (
    "Giá trị kỳ gốc là số âm, nên tỷ lệ thay đổi được tính theo quy ước "
    "(kỳ này − kỳ gốc) ÷ |kỳ gốc|; cần đọc dấu của kết quả thận trọng."
)


# A choice is made only between amounts whose scale is known (P4.1).
UNKNOWN_UNIT_MESSAGE = (
    "Đơn vị của số liệu {fact_id} không xác định được, nên không so sánh được các giá trị."
)
# Ties within this relative tolerance name no winner.
TIE_RELATIVE_TOLERANCE = 1e-9


def selection_winners(values: List[float], highest: bool) -> List[int]:
    """Indexes of every operand equal to the extreme value; more than one is a tie."""
    best = max(values) if highest else min(values)
    return [i for i, value in enumerate(values) if math.isclose(value, best, rel_tol=TIE_RELATIVE_TOLERANCE)]


# Steps whose answer names the operand that holds the extreme value.
LABELLED_EXTREMES = SELECTION_OPERATIONS | {"max", "min"}


def period_phrase(label: str) -> str:
    """A series label as text: "2024" is "năm 2024"; "đầu năm 2024" already names its date."""
    return f"năm {label}" if label.isdigit() else label


def _selection_label(step: ProgramStep, values: List[float], warnings: List[str], series: bool) -> Optional[str]:
    highest = step.op in ("argmax", "max")
    winners = selection_winners(values, highest)
    if len(winners) == 1:
        return step.labels[winners[0]]
    tied = " và ".join(step.labels[i] for i in winners)
    if series and all(step.labels[i].isdigit() for i in winners):
        warnings.append(
            f"Giá trị {'cao' if highest else 'thấp'} nhất của các năm {tied} bằng nhau, nên không nêu một năm duy nhất."
        )
    elif series:
        # Labels that name a balance date ("đầu năm 2024", "cuối năm 2024"), P4.2 review.
        warnings.append(
            f"Giá trị {'cao' if highest else 'thấp'} nhất tại {tied} bằng nhau, nên không nêu một thời điểm duy nhất."
        )
    else:
        warnings.append(f"Giá trị của {tied} bằng nhau, nên không có lựa chọn nào {'cao' if highest else 'thấp'} hơn.")
    return None


class SeriesGapError(ReasoningError):
    """A year of a multi-year question has no usable fact; nothing is computed (P4.2).

    The message is Vietnamese and names each such year.
    """


SERIES_GAP_MESSAGE = (
    "Không trả lời được vì thiếu số liệu dùng được cho {gaps}. Hệ thống không tính trên một phần "
    "của chuỗi năm mà câu hỏi nêu."
)
SERIES_GAP_REASONS = {
    "missing": "không có số liệu hợp lệ trong báo cáo đã xử lý: thiếu, hoặc số bị đánh dấu lỗi đọc",
    "conflict": "các bảng báo cáo ghi những giá trị khác nhau",
    "unknown_unit": "không xác định được đơn vị của số liệu",
}


class SeriesPeriodError(ReasoningError):
    """The periods of a multi-year question do not each read the item at its own year (P4.2 review).

    For example "cuối năm 2021" and "đầu năm 2022" are one balance. Nothing is read or
    computed; the message is Vietnamese and names the periods.
    """


SERIES_REPEAT_MESSAGE = (
    "Không trả lời được vì {periods} là cùng một số liệu (số cuối năm tài chính {year}; số đầu năm "
    "là số cuối năm trước). Hệ thống không tính một số liệu hai lần trong cùng một phép tính."
)
SERIES_SHAPE_MESSAGE = (
    "Không trả lời được vì phép tính không đọc mỗi thời điểm của chuỗi năm đúng một lần cho cùng "
    "một khoản mục."
)


def _compute(step: ProgramStep, values: List[float], warnings: List[str]) -> float:
    if step.op == "ratio":
        return compute_ratio(values[0], values[1])
    if step.op == "diff":
        return compute_difference(values[0], values[1])
    if step.op == "pct_change":
        change, notes = compute_percentage_change(values[0], values[1])
        # The calculator's only note today is the negative base; any other is kept as written.
        warnings.extend(NEGATIVE_BASE_WARNING if values[1] < 0 else note for note in notes)
        return change
    if step.op == "sum":
        return sum(values)
    if step.op == "avg":
        return sum(values) / len(values)
    if step.op in ("max", "argmax"):
        return max(values)
    return min(values)


class ProgramExecutor:
    """Run lookups through resolve_fact and computations through the calculator."""

    def __init__(self, engine: FinancialReasoningEngine):
        self.engine = engine

    def table_rows(self, fact: RetrievalResult) -> List[RetrievalResult]:
        """Rows of the line-30 identity for the fact's company, year and scope (any report)."""
        rows: List[RetrievalResult] = []
        for code in IDENTITY_CODES:
            query = FinancialQuery(
                ticker=fact.ticker, year=fact.year, statement_scope=fact.statement_scope, line_code=code
            )
            rows.extend(self.engine.retriever.retrieve(query, top_k=RETRIEVE_TOP_K))
        return rows

    def _expense_value(self, step: ProgramStep, fact: RetrievalResult, warnings: List[str]) -> float:
        """Line 22 inside 21 − 22, read as line 30 of its table decides (owner decision 2026-11-18)."""
        reading = read_financial_expense(fact, self.table_rows(fact))
        if reading.reading is None:
            raise IdentityRefusal(identity_check(step.step_id, reading), reading.reason)
        value = working_value(reading, fact)
        if reading.reading == SIGNED and value < 0:
            note = signed_reading_note(fact)
            if note not in warnings:
                warnings.append(note)
        return value

    def _resolve(self, step: ProgramStep) -> RetrievalResult:
        if is_bank_item(step.item):
            # Bank items read credit-institution facts only, never a Circular 200 line (bank phase 2).
            return resolve_bank_fact(
                self.engine.retriever, step.ticker, step.year, step.item, step.statement_scope, step.report_year
            )
        return self.engine.resolve_fact(step.ticker, step.year, step.item, step.statement_scope, step.report_year)

    def _resolve_series(self, program: Program, groups: List[List[ProgramStep]]) -> Dict[str, RetrievalResult]:
        """Read every year before computing; any year without a usable fact refuses the question.

        A series that reads one balance twice, or is otherwise malformed, is refused first.
        """
        final = program.step(program.final_step_id)
        labelled = len(final.labels) == len(groups)
        problem = series_problem(program, groups)
        if problem == "repeated":
            years = [group[0].year for group in groups]
            year = next(year for year in years if years.count(year) > 1)
            named = [period_phrase(label) for label, read in zip(final.labels, years) if read == year] if labelled else []
            periods = " và ".join(named) if named else "các thời điểm câu hỏi nêu"
            raise SeriesPeriodError(SERIES_REPEAT_MESSAGE.format(periods=periods, year=year))
        if problem is not None:
            raise SeriesPeriodError(SERIES_SHAPE_MESSAGE)
        facts: Dict[str, RetrievalResult] = {}
        gaps: List[str] = []
        for index, group in enumerate(groups):
            when = period_phrase(final.labels[index]) if labelled else f"năm {group[0].year}"
            for step in group:
                reason = None
                try:
                    fact = self._resolve(step)
                except MissingFactError:
                    reason = "missing"
                except AmbiguousFactError:
                    reason = "conflict"
                else:
                    facts[step.step_id] = fact
                    if fact.unit_status == "unknown":
                        reason = "unknown_unit"
                if reason is not None:
                    name = display_name(step.item, self.engine.registry)
                    gaps.append(f"{name} của {step.ticker} {when} ({SERIES_GAP_REASONS[reason]})")
        if gaps:
            raise SeriesGapError(SERIES_GAP_MESSAGE.format(gaps="; ".join(gaps)))
        return facts

    def run(self, program: Program) -> FinancialResult:
        """Execute every step. Reasoning errors propagate to the application layer."""
        values: Dict[str, float] = {}
        trace: List[CalculationStep] = []
        inputs: List[RetrievalResult] = []
        warnings: List[str] = []
        answer_label = None
        identity_steps = identity_expense_steps(program)
        groups = series_operands(program)
        series_facts = self._resolve_series(program, groups) if groups is not None else {}

        for step in program.steps:
            if step.op == "lookup":
                fact = series_facts[step.step_id] if step.step_id in series_facts else self._resolve(step)
                inputs.append(fact)
                if step.step_id in identity_steps:
                    values[step.step_id] = self._expense_value(step, fact, warnings)
                else:
                    values[step.step_id] = lookup_value(step, fact)
                trace.append(
                    CalculationStep(
                        step_id=step.step_id,
                        operation="identity",
                        operand_ids=[fact.fact_id],
                        input_values=[fact.value],
                        output_value=values[step.step_id],
                        unit=fact.unit or "VND",
                        unit_scale=fact.unit_scale,
                        description=f"{step.item} {step.ticker} {step.year}",
                    )
                )
                continue

            operands = [values[operand] for operand in step.operands]
            if step.op in SELECTION_OPERATIONS:
                unknown = next((fact for fact in inputs if fact.unit_status == "unknown"), None)
                if unknown is not None:
                    raise UnitMismatchError(UNKNOWN_UNIT_MESSAGE.format(fact_id=unknown.fact_id))
            values[step.step_id] = _compute(step, operands, warnings)
            if step.op in SELECTION_OPERATIONS or (step.op in LABELLED_EXTREMES and step.labels):
                answer_label = _selection_label(step, operands, warnings, series=groups is not None)
            trace.append(
                CalculationStep(
                    step_id=step.step_id,
                    operation=step.op,
                    operand_ids=list(step.operands),
                    input_values=operands,
                    output_value=values[step.step_id],
                    unit=program.unit,
                )
            )

        companies = list(dict.fromkeys(fact.ticker for fact in inputs))
        years = sorted({fact.year for fact in inputs})
        return FinancialResult(
            metric=program.name,
            operation="program",
            methodology=" ".join(program.assumptions) or None,
            value=values[program.final_step_id],
            unit=program.unit,
            formula=" ; ".join(f"{s.step_id}={s.op}({', '.join(s.operands or [s.item or ''])})" for s in program.steps),
            inputs=inputs,
            evidence=[fact_to_evidence(fact) for fact in inputs],
            trace=ExecutionTrace(steps=trace, final_step_id=program.final_step_id),
            ticker=", ".join(companies),
            year=years[0] if len(years) == 1 else None,
            years=years if len(years) > 1 else None,
            statement_scope=inputs[0].statement_scope or "consolidated",
            answer_label=answer_label,
            warnings=warnings,
        )
