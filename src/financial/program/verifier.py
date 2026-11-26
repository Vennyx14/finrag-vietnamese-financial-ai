"""Generic program verifier. It recomputes with its own arithmetic and re-reads the question."""

import math
from pathlib import Path
import re
from typing import Dict, List, Optional, Sequence, Tuple

from src.financial.metrics import _DEFAULT_METRICS
from src.financial.program.bank import BANK_LINES_BY_NAME, fact_matches_item, is_bank_item
from src.financial.program.catalog import LINE_ITEMS, is_balance_sheet_item
from src.financial.program.executor import lookup_value
from src.financial.program.income_identity import (
    identity_check,
    identity_expense_steps,
    read_financial_expense,
    working_value,
)
from src.financial.program.models import (
    SELECTION_OPERATIONS,
    Program,
    ProgramStep,
    operand_lookups,
    series_operands,
    series_problem,
)
from src.financial.program.planner import PERIOD_REGEX, normalize_spelling, total_before_item, without_item_names
from src.financial.result import FinancialResult
from src.financial.verification import (
    CheckSeverity,
    CheckStatus,
    VerificationCheck,
    VerificationEngine,
    VerificationResult,
    VerificationStatus,
)
from src.ingestion.loader import build_table_id, read_report_file, split_into_pages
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
    ranked = sorted(zip((values[operand] for operand in step.operands), step.labels), reverse=step.op in ("argmax", "max"))
    best = ranked[0][0]
    tied = [label for value, label in ranked if math.isclose(value, best, rel_tol=RELATIVE_TOLERANCE)]
    return tied[0] if len(tied) == 1 else None


# Direction words the verifier reads from the question itself. They are kept apart from the
# planner's lists (and include wordings the planner does not accept), so a planner that
# picked the wrong direction is caught. It is still a reading of words: a PASS does not
# show that the answer is what the asker meant.
_ASKS_HIGHER = re.compile(r"\b(cao hơn|lớn hơn|nhiều hơn|cao nhất|lớn nhất|nhiều nhất)\b")
_ASKS_LOWER = re.compile(r"\b(thấp hơn|nhỏ hơn|bé hơn|ít hơn|kém hơn|thấp nhất|nhỏ nhất|ít nhất)\b")


_OPENING_LABEL = re.compile(r"đầu năm ((?:19|20)\d{2})")
_YEAR_END_LABEL = re.compile(r"(?:(?:cuối )?năm )?((?:19|20)\d{2})")


def _label_fits(label: str, lookup: ProgramStep, opening_years: set[int]) -> bool:
    """A company label names the lookup's company; a period label names its balance date.

    "2024", "năm 2024" and "cuối năm 2024" name fiscal year 2024 (its year end). "đầu năm 2024"
    names the year-end 2023 balance, and only when the question asks for that opening balance.
    A bare year never stands for an opening balance, so the two balances of one year cannot
    share a label (P4.2 review).
    """
    opening = _OPENING_LABEL.fullmatch(label)
    if opening:
        year = int(opening.group(1))
        return year in opening_years and lookup.year == year - 1
    year_end = _YEAR_END_LABEL.fullmatch(label)
    if year_end:
        return lookup.year == int(year_end.group(1))
    return lookup.ticker == label


def _check_selection_question(
    step: ProgramStep, program: Program, question: str, opening_years: set[int],
    checks: List[VerificationCheck], errors: List[str],
) -> None:
    """Re-read the question for the direction, and tie each label to the facts under its operand."""
    text = re.sub(r"\s+", " ", question.lower())
    higher, lower = bool(_ASKS_HIGHER.search(text)), bool(_ASKS_LOWER.search(text))
    if higher and lower:
        _check(
            "program_selection_direction", False,
            "Câu hỏi yêu cầu cả giá trị cao hơn và thấp hơn, nhưng phép tính chỉ chọn một chiều.",
            checks, errors,
        )
    elif not higher and not lower:
        checks.append(
            VerificationCheck(
                check_name="program_selection_direction",
                status=CheckStatus.NOT_RUN,
                severity=CheckSeverity.CRITICAL,
                message="The question names no direction (higher or lower); the choice of "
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
    _check_label_facts(step, program, opening_years, checks, errors)


def _check_label_facts(
    step: ProgramStep, program: Program, opening_years: set[int], checks: List[VerificationCheck], errors: List[str]
) -> None:
    """Each answer label names the company or period of the facts under its operand, once."""
    mismatched = [
        label
        for operand, label in zip(step.operands, step.labels)
        if not all(_label_fits(label, lookup, opening_years) for lookup in operand_lookups(program, operand))
    ]
    repeated = sorted({label for label in step.labels if step.labels.count(label) > 1})
    if mismatched:
        message = f"Labels {mismatched} do not name the facts under their operands."
    elif repeated:
        message = f"Labels {repeated} name more than one operand, so the answer cannot name one."
    else:
        message = "Each label names the company or period of the facts under its operand."
    _check(
        "program_selection_label_facts",
        len(step.labels) == len(step.operands) and not mismatched and not repeated,
        message,
        checks, errors,
    )


# P4.2: words the verifier reads from the question for an aggregate over several years. They
# are kept apart from the planner's lists. They are read outside the catalog item names, since
# "tổng" is part of names such as "tổng tài sản" (P4.2 review), and "tổng" is read as a sum only
# when no other aggregate is named.
_SERIES_KINDS = (
    ("max", re.compile(r"\b(cao nhất|lớn nhất|nhiều nhất)\b")),
    ("min", re.compile(r"\b(thấp nhất|nhỏ nhất|ít nhất)\b")),
    ("avg", re.compile(r"\b(trung bình|bình quân)\b")),
)
_SERIES_SUM = re.compile(r"\b(tổng|cộng lại|lũy kế|tích lũy)\b")
_SERIES_WHICH = re.compile(r"\bnăm nào\b")
# "giai đoạn 2016–2020", "từ năm 2016 đến năm 2020": every year of the span, both ends included.
_SERIES_SPAN = re.compile(
    r"(?:giai đoạn|từ)\s*(?:năm\s*|cuối năm\s*)?((?:19|20)\d{2})\s*(?:-|–|—|đến|tới)\s*"
    r"(?:năm\s*|cuối năm\s*)?((?:19|20)\d{2})"
)


def _question_series_years(text: str) -> set[int]:
    """The fiscal years a multi-year question asks to read, with every year of a span.

    An opening balance ("đầu năm 2024", "01/01/2024") is the prior year's closing balance.
    """
    years: set[int] = set()
    for match in _SERIES_SPAN.finditer(text):
        first, last = int(match.group(1)), int(match.group(2))
        years.update(range(first, last + 1) if first < last else (first, last))
    for match in PERIOD_REGEX.finditer(_SERIES_SPAN.sub(" ", text)):
        if match.group("opening"):
            years.add(int(match.group("open_year")) - 1)
        else:
            years.add(int(match.group("close_date") or match.group("close_long") or match.group("plain")))
    return years


_SERIES_PROBLEMS = {
    "items": "The operands of the series read different items.",
    "years": "An operand of the series reads several fiscal years.",
    "repeated": "Two operands read the same fiscal year (an opening balance is the prior year end), "
    "so one balance would be counted twice.",
}


def _reads_bank_items(groups: List[List[ProgramStep]]) -> bool:
    return any(is_bank_item(lookup.item) for group in groups for lookup in group)


def _series_sum_cue(text: str, groups: List[List[ProgramStep]]) -> bool:
    """Whether the question asks for a sum with a word outside the catalog item names.

    For year-end balances the word must also stand apart from the name: "tổng vốn chủ sở hữu"
    names the item and does not ask to add the balances of several years (K48).
    """
    bank = _reads_bank_items(groups)
    if any(is_balance_sheet_item(lookup.item) for group in groups for lookup in group):
        text = total_before_item(bank).sub(" ", text)
    return bool(_SERIES_SUM.search(without_item_names(text, bank)))


def _check_series(
    program: Program,
    groups: List[List[ProgramStep]],
    question: str,
    checks: List[VerificationCheck],
    errors: List[str],
) -> None:
    """Re-read the question for the years and the kind of an aggregate over several years (P4.2)."""
    text = normalize_spelling(re.sub(r"\s+", " ", question))
    final = program.step(program.final_step_id)

    problem = series_problem(program, groups)
    _check(
        "program_series_periods",
        problem is None,
        _SERIES_PROBLEMS.get(problem, "Each operand reads the one item at its own fiscal year."),
        checks, errors,
    )

    asked = _question_series_years(text)
    read = [group[0].year for group in groups]
    if not asked:
        checks.append(VerificationCheck(
            check_name="program_series_years", status=CheckStatus.NOT_RUN, severity=CheckSeverity.CRITICAL,
            message="No year was read from the question; the years of the series are not checked.",
        ))
    else:
        _check(
            "program_series_years",
            set(read) == asked and len(read) == len(asked),
            f"Question asks for the fiscal years {sorted(asked)} (an opening balance as the prior year end); "
            f"the program reads {sorted(read)}.",
            checks, errors,
        )

    outside_items = without_item_names(text, _reads_bank_items(groups))
    kinds = [kind for kind, words in _SERIES_KINDS if words.search(outside_items)]
    if not kinds and _series_sum_cue(text, groups):
        kinds = ["sum"]
    if not kinds and final.op == "sum":
        # Adding the years is never a default: "Tổng tài sản" names one item (P4.2 review, K48).
        _check(
            "program_series_kind", False,
            "The question names no sum outside the item names (for year-end balances, none apart "
            "from the name); the program adds the years.",
            checks, errors,
        )
        return
    if not kinds:
        checks.append(VerificationCheck(
            check_name="program_series_kind", status=CheckStatus.NOT_RUN, severity=CheckSeverity.CRITICAL,
            message=f"The question names no aggregate (highest, lowest, mean or sum); {final.op} is not checked.",
        ))
        return
    if len(kinds) > 1:
        _check(
            "program_series_kind", False,
            f"The question names several aggregates {kinds}; the program computes only {final.op}.",
            checks, errors,
        )
        return
    expected = kinds[0]
    if _SERIES_WHICH.search(text):
        expected = {"max": "argmax", "min": "argmin"}.get(expected, f"which year of {expected}")
    _check(
        "program_series_kind",
        final.op == expected,
        f"The question asks for {expected}; the program computes {final.op}.",
        checks, errors,
    )


def _check_selection(
    program: Program, result: FinancialResult, values: Dict[str, float], checks: List[VerificationCheck], errors: List[str]
) -> None:
    """For "which one" programs: the named label and the units behind the comparison (P4.1)."""
    step = program.step(program.final_step_id)
    if step.op not in SELECTION_OPERATIONS and not (step.op in ("max", "min") and step.labels):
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
    if is_bank_item(step.item):
        # A bank item is a keyed credit-institution row of its statement (bank phase 2). Like the
        # line-code check, this guards the resolver's code, not the reading of the question.
        line = BANK_LINES_BY_NAME[step.item]
        _check(
            name, fact_matches_item(line, fact),
            f"Fact {fact.fact_id} is a {fact.schema_family} {fact.statement_type} row keyed {fact.bank_item} "
            f"'{fact.original_label}'; {step.item} is the {line.statement} row keyed {line.bank_item}.",
            checks, errors,
        )
        return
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


# Line 440 (total resources) must equal line 270 and lines 300 + 400 of the same balance
# sheet; older and transitional layouts put minority interest (429 or 439) outside 400. OCR
# misreads of 440 exist (for example GEX 2016 consolidated), and the fact item check cannot
# see them, so each 440 fact is checked against the report's own lines, which the planner
# did not choose (principle 23). The service supplies those lines.
TOTAL_RESOURCES_ITEM = "total_liabilities_and_equity"
TOTAL_RESOURCES_IDENTITY_CODES = ("270", "300", "400", "429", "439")
TOTAL_RESOURCES_LINE_CODE = next(line.line_code for line in LINE_ITEMS if line.name == TOTAL_RESOURCES_ITEM)
_MINORITY_INTEREST_SECTION = re.compile(r"^\s*[a-e]\s*[.\-–—:]\s*lợi ích\b", re.IGNORECASE)
_MINORITY_INTEREST_FORMULA = re.compile(r"\b300\s*\+\s*400\s*\+\s*(429|439)\b")
# Legacy tolerances apply when the two references are missing or disagree. When they
# corroborate each other, the owner requires 440 to agree to one report unit (K52c).
IDENTITY_ROUNDING_UNITS = 2
IDENTITY_RELATIVE_TOLERANCE = 1e-4
IDENTITY_SMALL_GAP_WARNING = (
    "Tổng cộng nguồn vốn (Mã số 440) lệch nhỏ so với các dòng khác của cùng bảng cân đối "
    "(vượt mức làm tròn); có thể một chữ số bị đọc sai."
)
IDENTITY_NOT_RUN_WARNING = (
    "Chưa đối chiếu được Tổng cộng nguồn vốn (Mã số 440) với Tổng cộng tài sản (Mã số 270) "
    "hoặc Nợ phải trả (300) + Vốn chủ sở hữu (400) của cùng bảng cân đối, vì không đọc được các dòng này."
)
IDENTITY_DISAGREEMENT_WARNING = (
    "Tổng cộng nguồn vốn (Mã số 440) khớp với một đẳng thức của bảng cân đối nhưng không khớp với đẳng thức "
    "còn lại; có thể một dòng khác của bảng bị đọc sai."
)


def _identity_value(facts: Sequence[RetrievalResult], code: str) -> Optional[float]:
    """The one value a line has in the given facts, or None when it is absent or ambiguous."""
    values = {fact.normalized_value for fact in facts if fact.line_code == code}
    return values.pop() if len(values) == 1 else None


def _check_total_resources(
    step: ProgramStep,
    fact: RetrievalResult,
    identity_facts: Sequence[RetrievalResult],
    checks: List[VerificationCheck],
    errors: List[str],
    warnings: List[str],
) -> None:
    """Check a line-440 fact against 300 + 400 and 270 of its own balance sheet.

    Two agreeing references rule out the small-gap warning for a misread of 440.
    Without that corroboration, keep the existing treatment for a missing or discrepant
    reference. If neither can run, report NOT_RUN and a WARNING (principle 20).
    """
    if step.item != TOTAL_RESOURCES_ITEM:
        return
    same_sheet = [
        other
        for other in identity_facts
        if other.document_id == fact.document_id
        and other.is_comparative == fact.is_comparative
        and other.year == fact.year
        and other.statement_scope == fact.statement_scope
        and not other.quality_flag
    ]
    values = {code: _identity_value(same_sheet, code) for code in TOTAL_RESOURCES_IDENTITY_CODES}
    total = fact.normalized_value
    head = f"Mã số 440 của {fact.ticker} {fact.year} ({fact.fact_id}) là {total:,.0f}; "
    references = {}  # identity name -> (reference value, message)
    if values["300"] is not None and values["400"] is not None:
        formula = "300 + 400"
        expected = values["300"] + values["400"]
        printed_formula = _MINORITY_INTEREST_FORMULA.search(fact.original_label)
        outside_equity = {
            other.line_code for other in same_sheet
            if other.line_code in ("429", "439") and other.table_id == fact.table_id
            and _MINORITY_INTEREST_SECTION.search(other.original_label)
        }
        if printed_formula:
            outside_equity = {printed_formula.group(1)}
        if len(outside_equity) <= 1:
            code = next(iter(outside_equity), None)
            extra = values[code] if code else 0.0
            if extra is not None:
                if code:
                    formula += f" + {code}"
                expected += extra
                references["300_400"] = (expected, head + f"của cùng bảng: {formula} = {expected:,.0f}.")
    if values["270"] is not None:
        references["270"] = (values["270"], head + f"Mã số 270 của cùng bảng là {values['270']:,.0f}.")

    if not references:
        checks.append(
            VerificationCheck(
                check_name=f"program_identity_440_{step.step_id}",
                status=CheckStatus.NOT_RUN,
                severity=CheckSeverity.WARNING,
                message=IDENTITY_NOT_RUN_WARNING,
            )
        )
        if IDENTITY_NOT_RUN_WARNING not in warnings:
            warnings.append(IDENTITY_NOT_RUN_WARNING)
        return

    report_unit = max(fact.unit_scale, 1.0)
    if len(references) == 2 and abs(references["300_400"][0] - references["270"][0]) <= report_unit:
        rounding = small_gap = report_unit
    else:
        rounding = IDENTITY_ROUNDING_UNITS * report_unit
        small_gap = max(abs(total) * IDENTITY_RELATIVE_TOLERANCE, rounding)

    def grade(reference: float) -> str:
        gap = abs(total - reference)
        return "pass" if gap <= rounding else "small" if gap <= small_gap else "fail"

    results = {name: (grade(reference), message) for name, (reference, message) in references.items()}
    corroborated = any(result != "fail" for result, _ in results.values())
    for name in ("300_400", "270"):
        check_name = f"program_identity_440_{name}_{step.step_id}"
        if name not in results:
            checks.append(
                VerificationCheck(
                    check_name=check_name,
                    status=CheckStatus.NOT_RUN,
                    severity=CheckSeverity.INFO,
                    message=f"Mã số {name.replace('_', ' + ')} của cùng bảng không đọc được; đẳng thức này không được kiểm tra.",
                )
            )
            continue
        result, message = results[name]
        if result == "pass" or (result == "fail" and not corroborated):
            _check(check_name, result == "pass", message, checks, errors)
            continue
        checks.append(
            VerificationCheck(
                check_name=check_name, status=CheckStatus.WARNING, severity=CheckSeverity.WARNING, message=message
            )
        )
        note = IDENTITY_SMALL_GAP_WARNING if result == "small" else IDENTITY_DISAGREEMENT_WARNING
        if note not in warnings:
            warnings.append(note)


# The signed children of each Circular 200 subtotal must be printed in full.
BALANCE_SUBTOTAL_IDENTITIES = {
    code: identity
    for codes, identity in (
        (("136",), ("130", "131", "132", "133", "134", "135", "136", "137", "139")),
        (("151",), ("150", "151", "152", "153", "154", "155")),
        (("212",), ("210", "211", "212", "213", "214", "215", "216", "219")),
        (("230",), ("230", "231", "232")),
        (("242",), ("240", "241", "242")),
        (("250", "251", "252"), ("250", "251", "252", "253", "254", "255")),
        (("261", "262", "269"), ("260", "261", "262", "263", "268", "269")),
        (("313", "322"), ("310", *(str(code) for code in range(311, 325)))),
    )
    for code in codes
}
_REPORT_DIRECTORY = Path("data/external/ViFinQA/financial_statements")
_REPORT_ROOT = Path(__file__).resolve().parents[3] / _REPORT_DIRECTORY
_CIRCULAR_200_FORM = re.compile(
    r"(?<![A-Z0-9])B\s*0\s*1\s*[-–—−]\s*DN\b(?P<consolidated>\s*/\s*HN\b)?", re.IGNORECASE
)
_OTHER_BALANCE_LAYOUT = re.compile(
    r"\b(?:133/2016|15/2006|48/2006|334/2016|210/2014)\b|\bB\s*0\s*1\s*[ab]\s*[-–—−]\s*DNN\b",
    re.IGNORECASE,
)
_FACT_CELL = re.compile(r"_r(\d+)_c(\d+)$")


def _is_circular_200_table(fact: RetrievalResult) -> bool:
    doc = fact.document_id
    if (
        not doc or fact.report_year is None
        or not all(re.fullmatch(r"[A-Za-z0-9_-]+", part) for part in (doc, fact.ticker))
        or fact.table_id != build_table_id(doc, fact.page, 0)
        or fact.statement_scope not in {"separate", "consolidated"}
    ):
        return False
    suffix = Path(fact.ticker) / str(fact.report_year) / doc / f"{doc}_extracted.txt"
    if Path(fact.source_path) != _REPORT_DIRECTORY / suffix:
        return False
    try:
        root = _REPORT_ROOT.resolve()
        path = (root / suffix).resolve()
        if not path.is_relative_to(root):
            return False
        pages = split_into_pages(read_report_file(path))
    except OSError:
        return False
    source_pages = [text for page, text in pages if page == fact.page]
    if len(source_pages) != 1:
        return False
    # A declaration before the first table ties the form to this page's first table.
    parts = re.split(r"<table\b", source_pages[0], maxsplit=1, flags=re.IGNORECASE)
    header = parts[0]
    form = _CIRCULAR_200_FORM.search(header)
    return bool(
        len(parts) == 2 and form and re.search(r"\b200/2014\b", header) and not _OTHER_BALANCE_LAYOUT.search(header)
        and bool(form.group("consolidated")) == (fact.statement_scope == "consolidated")
    )


def _check_balance_subtotal(
    step: ProgramStep,
    fact: RetrievalResult,
    identity_facts: Sequence[RetrievalResult],
    checks: List[VerificationCheck],
    errors: List[str],
    warnings: List[str],
) -> None:
    identity = BALANCE_SUBTOTAL_IDENTITIES.get(fact.line_code)
    if identity is None:
        return
    if identity[0] == "260" and fact.statement_scope == "separate":
        # Goodwill is a child of 260 only on the consolidated form.
        identity = tuple(code for code in identity if code != "269")
    parent, *children = identity
    check_name = f"program_balance_identity_{parent}_{step.step_id}"
    if fact.line_code not in identity or not _is_circular_200_table(fact):
        checks.append(VerificationCheck(
            check_name=check_name, status=CheckStatus.NOT_RUN, severity=CheckSeverity.INFO,
            message=f"Chưa xác định được bảng của Mã số {fact.line_code} theo mẫu Thông tư 200.",
        ))
        return

    # The suffix records the actual OCR column. A fiscal year can label columns with different roles.
    matches = {code: {} for code in identity}
    anchor_cell = _FACT_CELL.search(fact.fact_id)
    for other in (fact, *identity_facts):
        cell = _FACT_CELL.search(other.fact_id)
        if (
            other.line_code in matches and other.document_id == fact.document_id
            and other.source_path == fact.source_path and other.table_id == fact.table_id
            and other.page == fact.page and other.year == fact.year
            and other.statement_scope == fact.statement_scope and other.period_label == fact.period_label
            and anchor_cell and cell and cell.group(2) == anchor_cell.group(2)
        ):
            matches[other.line_code][other.fact_id] = (int(cell.group(1)), other)
    rows = [next(iter(found.values())) for found in matches.values() if len(found) == 1]
    row_numbers = [number for number, _ in rows]
    if (
        len(rows) != len(identity) or row_numbers != sorted(set(row_numbers)) or not fact.period_label
        or not all(
            not entry.quality_flag and entry.currency == "VND" and entry.unit_status != "unknown"
            and math.isfinite(entry.normalized_value) and 0 < entry.unit_scale == fact.unit_scale
            for _, entry in rows
        )
    ):
        message = (
            f"Chưa đối chiếu được Mã số {parent} vì thiếu dòng hoặc có dòng không xác định được "
            "trong cùng bảng, cột, kỳ và đơn vị của báo cáo."
        )
        checks.append(VerificationCheck(
            check_name=check_name, status=CheckStatus.NOT_RUN, severity=CheckSeverity.WARNING, message=message,
        ))
        if message not in warnings:
            warnings.append(message)
        return

    subtotal = rows[0][1].normalized_value
    expected = math.fsum(entry.normalized_value for _, entry in rows[1:])
    formula = " + ".join(children)
    _check(
        check_name, abs(subtotal - expected) <= fact.unit_scale,
        f"Mã số {parent} = {subtotal:,.0f}, tổng {formula} = {expected:,.0f} trong cùng cột của bảng.",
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
    identity_facts: Optional[Sequence[RetrievalResult]] = None,
) -> VerificationResult:
    """Check a program result against its facts, its arithmetic, and the question.

    ``extra_checks`` are checks made elsewhere, for example of an LLM plan against the
    question (layer 3). A FAIL among them rejects the answer like any other critical check.
    ``identity_facts`` are reference lines of the balance sheets that hold a line-440
    or Circular 200 subtotal input, and lines of the income statements that hold a line-22
    input of net financial profit (income_identity.IDENTITY_CODES); without them those
    identities are NOT_RUN.
    """
    checks: List[VerificationCheck] = []
    errors: List[str] = []
    warnings: List[str] = []
    lookups = [step for step in program.steps if step.op == "lookup"]
    expense_steps = identity_expense_steps(program)
    working: Dict[str, float] = {}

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
        _check_total_resources(step, fact, identity_facts or (), checks, errors, warnings)
        _check_balance_subtotal(step, fact, identity_facts or (), checks, errors, warnings)
        working[step.step_id] = lookup_value(step, fact)
        if step.step_id in expense_steps:
            # Line 22 inside 21 − 22 is read as line 30 of its own table decides, from rows the
            # service supplies, not from the executor's reading (owner decision 2026-11-18).
            reading = read_financial_expense(fact, identity_facts or ())
            check = identity_check(step.step_id, reading)
            checks.append(check)
            if check.status != CheckStatus.PASS:
                errors.append(check.message)
            else:
                working[step.step_id] = working_value(reading, fact)
        _check(
            f"program_provenance_{step.step_id}",
            bool(fact.source_path) and fact.page >= 1 and bool(fact.row_id),
            f"Fact {fact.fact_id} cites page {fact.page}.",
            checks, errors,
        )

    if len(lookups) == len(result.inputs):
        values = _recompute_steps(program, {step.step_id: working[step.step_id] for step in lookups})
        recomputed = values[program.final_step_id]
        _check(
            "program_recompute",
            math.isclose(recomputed, result.value, rel_tol=RELATIVE_TOLERANCE, abs_tol=1e-9),
            f"Independent recomputation gives {recomputed}.",
            checks, errors,
        )
        _check_selection(program, result, values, checks, errors)
    opening_years = {
        int(match.group("open_year"))
        for match in PERIOD_REGEX.finditer(re.sub(r"\s+", " ", question.lower()))
        if match.group("opening")
    }
    final = program.step(program.final_step_id)
    if final.op in SELECTION_OPERATIONS:
        _check_selection_question(final, program, question, opening_years, checks, errors)
    elif final.op in ("max", "min") and final.labels:
        _check_label_facts(final, program, opening_years, checks, errors)
    groups = series_operands(program)
    if groups is not None:
        _check_series(program, groups, question, checks, errors)
        unknown = [fact.fact_id for fact in result.inputs if fact.unit_status == "unknown"]
        _check(
            "program_series_units",
            not unknown,
            "Every year's amount has a known unit scale." if not unknown
            else f"Facts with an unknown unit scale cannot be aggregated: {unknown}.",
            checks, errors,
        )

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
    lookup_years = {step.year for step in lookups}
    planned_years = lookup_years | {year for year in opening_years if year - 1 in lookup_years}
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
        elif check.status == CheckStatus.NOT_RUN and check.severity == CheckSeverity.WARNING:
            # A check that could not run and must say so (bank identities): a warning, never a pass.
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
