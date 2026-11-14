"""Generic program verifier. It recomputes with its own arithmetic and re-reads the question."""

import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

from src.financial.metrics import _DEFAULT_METRICS
from src.financial.program.catalog import LINE_ITEMS
from src.financial.program.executor import lookup_value
from src.financial.program.models import SELECTION_OPERATIONS, Program, ProgramStep
from src.financial.result import FinancialResult
from src.financial.verification import (
    CheckSeverity,
    CheckStatus,
    VerificationCheck,
    VerificationEngine,
    VerificationResult,
    VerificationStatus,
)
from src.pipeline.query import extract_all_tickers, extract_fiscal_years
from src.retrieval.ranking import RetrievalResult

RELATIVE_TOLERANCE = 1e-9


def recompute_program(program: Program, lookups: Dict[str, float]) -> float:
    """Evaluate a program from its lookup values, without the calculator module."""
    return _recompute_steps(program, lookups)[program.final_step_id]


def _recompute_steps(program: Program, lookups: Dict[str, float]) -> Dict[str, float]:
    values = dict(lookups)
    for step in program.steps:
        if step.op == "lookup":
            continue
        args = [values[operand] for operand in step.operands]
        if step.op == "ratio":
            values[step.step_id] = args[0] / args[1]
        elif step.op == "diff":
            values[step.step_id] = args[0] - args[1]
        elif step.op == "pct_change":
            values[step.step_id] = (args[0] - args[1]) / abs(args[1])
        elif step.op == "sum":
            values[step.step_id] = math.fsum(args)
        elif step.op == "avg":
            values[step.step_id] = math.fsum(args) / len(args)
        elif step.op in ("max", "argmax"):
            values[step.step_id] = sorted(args)[-1]
        else:
            values[step.step_id] = sorted(args)[0]
    return values


def _expected_label(step: ProgramStep, values: Dict[str, float]) -> Optional[str]:
    """The one label whose operand is the extreme, or None when two or more tie.

    Written apart from the executor: it sorts, where the executor scans for the extreme.
    """
    ranked = sorted(zip((values[operand] for operand in step.operands), step.labels), reverse=step.op == "argmax")
    best = ranked[0][0]
    tied = [label for value, label in ranked if math.isclose(value, best, rel_tol=RELATIVE_TOLERANCE)]
    return tied[0] if len(tied) == 1 else None


# Direction words the verifier reads from the question itself. They are kept apart from the
# planner's lists (and include wordings the planner does not accept), so a planner that
# picked the wrong direction is caught. It is still a reading of words: a PASS does not
# show that the answer is what the asker meant.
_ASKS_HIGHER = re.compile(r"\b(cao hơn|lớn hơn|nhiều hơn|cao nhất|lớn nhất|nhiều nhất)\b")
_ASKS_LOWER = re.compile(r"\b(thấp hơn|nhỏ hơn|bé hơn|ít hơn|kém hơn|thấp nhất|nhỏ nhất|ít nhất)\b")


def _lookups_under(program: Program, step_id: str) -> List[ProgramStep]:
    step = program.step(step_id)
    if step.op == "lookup":
        return [step]
    return [lookup for operand in step.operands for lookup in _lookups_under(program, operand)]


def _label_fits(label: str, lookup: ProgramStep) -> bool:
    """A company label names the lookup's company; a year label its year (or, for an
    opening balance read from the year before, the next year)."""
    if label.isdigit():
        return lookup.year is not None and int(label) in (lookup.year, lookup.year + 1)
    return lookup.ticker == label


def _check_selection_question(
    step: ProgramStep, program: Program, question: str, checks: List[VerificationCheck], errors: List[str]
) -> None:
    """Re-read the question for the direction, and tie each label to the facts under its operand."""
    text = re.sub(r"\s+", " ", question.lower())
    higher, lower = bool(_ASKS_HIGHER.search(text)), bool(_ASKS_LOWER.search(text))
    if higher == lower:
        checks.append(
            VerificationCheck(
                check_name="program_selection_direction",
                status=CheckStatus.NOT_RUN,
                severity=CheckSeverity.CRITICAL,
                message="The question names no single direction (higher or lower); the choice of "
                f"{step.op} is not checked against it.",
            )
        )
    else:
        expected = "argmax" if higher else "argmin"
        _check(
            "program_selection_direction",
            step.op == expected,
            f"The question asks for the {'higher' if higher else 'lower'} value; the program uses {step.op}.",
            checks, errors,
        )
    mismatched = [
        label
        for operand, label in zip(step.operands, step.labels)
        if not all(_label_fits(label, lookup) for lookup in _lookups_under(program, operand))
    ]
    _check(
        "program_selection_label_facts",
        len(step.labels) == len(step.operands) and not mismatched,
        "Each label names the company or year of the facts under its operand."
        if not mismatched else f"Labels {mismatched} do not name the facts under their operands.",
        checks, errors,
    )


def _check_selection(
    program: Program, result: FinancialResult, values: Dict[str, float], checks: List[VerificationCheck], errors: List[str]
) -> None:
    """For "which one" programs: the named label and the units behind the comparison (P4.1)."""
    step = program.step(program.final_step_id)
    if step.op not in SELECTION_OPERATIONS:
        return
    expected = _expected_label(step, values)
    _check(
        "program_selection_label",
        len(step.labels) == len(step.operands) and result.answer_label == expected,
        f"Operands {[values[operand] for operand in step.operands]} for {step.labels}: "
        f"{step.op} names {expected or 'no single label (tie)'}; the answer names {result.answer_label or 'none'}.",
        checks, errors,
    )
    unknown = [fact.fact_id for fact in result.inputs if fact.unit_status == "unknown"]
    _check(
        "program_selection_units",
        not unknown,
        "Every compared amount has a known unit scale." if not unknown
        else f"Facts with an unknown unit scale cannot be compared: {unknown}.",
        checks, errors,
    )


def expected_line(item: Optional[str]) -> Optional[Tuple[Tuple[str, ...], Tuple[str, ...]]]:
    """Return the line codes and label words the catalog defines for an item, or None.

    The source is the static catalog (and, for the four base metrics it does not hold, their
    static definitions), not the fact resolver, so a resolver that picked another line with
    the right company, year and scope is caught. Label words matter because cash-flow lines
    reuse income-statement codes (20, 30, 40).
    """
    for line in LINE_ITEMS:
        if line.name == item:
            return (line.line_code,), line.label_words
    if item in _DEFAULT_METRICS:
        definition = _DEFAULT_METRICS[item]
        return tuple(definition.expected_line_codes), tuple(definition.validation_keywords)
    return None


def _check_fact_item(step: ProgramStep, fact: RetrievalResult, checks: List[VerificationCheck], errors: List[str]) -> None:
    name = f"program_fact_item_{step.step_id}"
    expected = expected_line(step.item)
    if expected is None or not expected[0]:
        checks.append(
            VerificationCheck(
                check_name=name,
                status=CheckStatus.NOT_RUN,
                severity=CheckSeverity.CRITICAL,
                message=f"No catalog line code for item {step.item}; fact {fact.fact_id} not checked.",
            )
        )
        return
    codes, words = expected
    label = (fact.original_label or "").lower()
    _check(
        name,
        fact.line_code in codes and all(word in label for word in words),
        f"Fact {fact.fact_id} is line {fact.line_code} '{fact.original_label}'; "
        f"{step.item} is line {' or '.join(codes)} with {list(words)} in its label.",
        checks, errors,
    )


def _check(name: str, passed: bool, message: str, checks: List[VerificationCheck], errors: List[str]) -> None:
    checks.append(
        VerificationCheck(
            check_name=name,
            status=CheckStatus.PASS if passed else CheckStatus.FAIL,
            severity=CheckSeverity.CRITICAL,
            message=message,
        )
    )
    if not passed:
        errors.append(message)


def verify_program(
    program: Program,
    result: FinancialResult,
    question: str,
    supporting_facts: Optional[List[RetrievalResult]] = None,
    extra_checks: Optional[Sequence[VerificationCheck]] = None,
) -> VerificationResult:
    """Check a program result against its facts, its arithmetic, and the question.

    ``extra_checks`` are checks made elsewhere, for example of an LLM plan against the
    question (layer 3). A FAIL among them rejects the answer like any other critical check.
    """
    checks: List[VerificationCheck] = []
    errors: List[str] = []
    warnings: List[str] = []
    lookups = [step for step in program.steps if step.op == "lookup"]

    _check(
        "program_input_count",
        len(lookups) == len(result.inputs),
        f"{len(lookups)} lookups and {len(result.inputs)} input facts.",
        checks, errors,
    )
    for step, fact in zip(lookups, result.inputs):
        _check(
            f"program_fact_{step.step_id}",
            fact.ticker == step.ticker
            and fact.year == step.year
            and fact.statement_scope == step.statement_scope
            and not fact.quality_flag,
            f"Fact {fact.fact_id} for {step.ticker} {step.year} {step.statement_scope}.",
            checks, errors,
        )
        _check_fact_item(step, fact, checks, errors)
        _check(
            f"program_provenance_{step.step_id}",
            bool(fact.source_path) and fact.page >= 1 and bool(fact.row_id),
            f"Fact {fact.fact_id} cites page {fact.page}.",
            checks, errors,
        )

    if len(lookups) == len(result.inputs):
        values = _recompute_steps(
            program, {step.step_id: lookup_value(step, fact) for step, fact in zip(lookups, result.inputs)}
        )
        recomputed = values[program.final_step_id]
        _check(
            "program_recompute",
            math.isclose(recomputed, result.value, rel_tol=RELATIVE_TOLERANCE, abs_tol=1e-9),
            f"Independent recomputation gives {recomputed}.",
            checks, errors,
        )
        _check_selection(program, result, values, checks, errors)
    final = program.step(program.final_step_id)
    if final.op in SELECTION_OPERATIONS:
        _check_selection_question(final, program, question, checks, errors)

    # Independent re-read of the question, not of the program it produced.
    asked_tickers = set(extract_all_tickers(question))
    planned_tickers = {step.ticker for step in lookups}
    _check(
        "program_question_tickers",
        asked_tickers == planned_tickers,
        f"Question names {sorted(asked_tickers)}; program reads {sorted(planned_tickers)}.",
        checks, errors,
    )
    asked_years = set(extract_fiscal_years(question))
    planned_years = {step.year for step in lookups} | {step.year + 1 for step in lookups}
    _check(
        "program_question_years",
        asked_years <= planned_years,
        f"Question names {sorted(asked_years)}; program reads {sorted(planned_years)}.",
        checks, errors,
    )
    for check in extra_checks or ():
        checks.append(check)
        if check.status == CheckStatus.FAIL:
            errors.append(check.message)
        elif check.status == CheckStatus.WARNING:
            warnings.append(check.message)

    # Notes the executor's calculator raised, for example a negative base period.
    for note in result.warnings:
        checks.append(
            VerificationCheck(
                check_name="calculation_warning",
                status=CheckStatus.WARNING,
                severity=CheckSeverity.WARNING,
                message=note,
            )
        )
        warnings.append(note)

    engine = VerificationEngine()
    engine._verify_fact_quality(result, checks, warnings)
    engine._verify_comparative_consistency(result, checks, warnings, supporting_facts=supporting_facts)
    if program.assumptions:
        warnings.extend(program.assumptions)
        checks.append(
            VerificationCheck(
                check_name="program_assumptions",
                status=CheckStatus.WARNING,
                severity=CheckSeverity.WARNING,
                message=" ".join(program.assumptions),
            )
        )

    if errors:
        status = VerificationStatus.REJECTED
    elif warnings:
        status = VerificationStatus.WARNING
    else:
        status = VerificationStatus.VERIFIED
    return VerificationResult(
        status=status,
        overall_pass=status != VerificationStatus.REJECTED,
        metric=result.metric,
        ticker=result.ticker,
        fiscal_year=result.year,
        verified_value=result.value,
        checks=checks,
        errors=errors,
        warnings=warnings,
    )
