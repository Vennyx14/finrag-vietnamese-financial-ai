"""Deterministic template planner.

A question becomes a program only if every word is explained by a company, a
period, a catalog line, an operation, or an allowlisted filler. Any leftover word
means the question asks for something else, so no program is made.
"""

from typing import List, NamedTuple, Optional, Sequence, Tuple
import re

from src.financial.program.catalog import (
    COMPOSITE_ITEMS,
    DERIVED_ASSUMPTION,
    DERIVED_ITEMS,
    DERIVED_NOTES,
    DIFFERENCE_ITEMS,
    EXPENSE_ASSUMPTION,
    EXPENSE_ITEMS,
    BARE_PER_SHARE_ALIAS,
    ITEM_ALIASES,
    OTHER_TEMPLATE_TICKERS,
    PER_SHARE_ITEMS,
    PER_SHARE_UNIT,
    build_extended_registry,
    display_name,
    is_balance_sheet_item,
    phrase_table,
)
from src.financial.program.bank import (
    BANK_ALIASES,
    PHRASE_ASSUMPTIONS as BANK_PHRASE_ASSUMPTIONS,
    SIZE_ASSUMPTIONS as BANK_SIZE_ASSUMPTIONS,
    UNSCOPED,
    UNSCOPED_ASSUMPTION,
    UNSCOPED_TICKERS,
    bank_phrase_table,
    is_bank_ticker,
)
from src.financial.program.income_identity import NET_FINANCIAL_ITEM
from src.financial.program.models import Program, ProgramStep
from src.pipeline.query import (
    _company_name_patterns,
    extract_all_tickers,
    extract_statement_scope,
    order_by_mention,
)

PERIOD_REGEX = re.compile(
    r"(?P<opening>đầu năm\s*|(?:ngày\s*)?0?1[/.-]0?1[/.-])(?P<open_year>(?:19|20)\d{2})"
    r"|(?:ngày\s*)?31[/.-]12[/.-](?P<close_date>(?:19|20)\d{2})"
    r"|(?:ngày\s*)?31 tháng 12 năm (?P<close_long>(?:19|20)\d{2})"
    r"|(?P<plain>(?:19|20)\d{2})"
)
STUB_PERIOD_REGEX = re.compile(
    r"(?:trong\s+)?kỳ từ (?:ngày\s*)?\d{1,2}[/.-]\d{1,2}[/.-]((?:19|20)\d{2}) đến (?:ngày\s*)?31[/.-]12[/.-]\1"
)
_DURING_TAX_YEAR = re.compile(r"\btrong năm\b(?:\s+tài chính)?(?:\s+((?:19|20)\d{2})\b)?")
_TAX_CLOSING_YEAR = re.compile(
    r"\b(?:cuối năm(?: tài chính)?\s+|31[/.-]12[/.-]|31 tháng 12 năm\s+)((?:19|20)\d{2})\b"
)
RANGE_REGEX = re.compile(
    r"(?:từ|giai đoạn)\s*(?:năm\s*|cuối năm\s*)?((?:19|20)\d{2})\s*(?:đến|tới|-|–|—)\s*(?:năm\s*|cuối năm\s*)?((?:19|20)\d{2})"
)
# A money unit with or without its scale word, "VNĐ" and "ngàn" included (P4.5). The unit
# asked for is not applied to the answer (K32).
UNIT_REGEX = re.compile(
    r"(?:bao nhiêu|mấy|theo đơn vị|đơn vị)?\s*(?:"
    r"(?:(?:(?:nghìn|ngàn|trăm)\s+)?tỷ\s+|(?:trăm\s+)?triệu\s+|nghìn\s+|ngàn\s+)?(?:đồng|vnd|vnđ)"
    r"|%|phần trăm|lần)"
)
# A period range "từ ... đến ...", including opening balances and dates, which RANGE_REGEX does
# not read as a range (they stay two named periods).
SPAN_REGEX = re.compile(
    r"\btừ\s+(?:ngày\s*)?(?:đầu năm\s*|cuối năm\s*|năm\s*)?(?:\d{1,2}[/.-]\d{1,2}[/.-])?(?:19|20)\d{2}\s*"
    r"(?:đến|tới)\s+(?:ngày\s*)?(?:đầu năm\s*|cuối năm\s*|năm\s*)?(?:\d{1,2}[/.-]\d{1,2}[/.-])?(?:19|20)\d{2}"
)
SCOPE_WORDS = re.compile(r"công ty mẹ|(?:khối )?ngân hàng mẹ|hợp nhất|riêng|bctc")
RATIO_WORDS = re.compile(r"\b(tỷ lệ|tỷ số|tỷ trọng|hệ số)\b")
CONNECTOR_WORDS = re.compile(r"\b(trên|so với)\b")
# "độ chênh lệch" is "chênh lệch" (owner approval 2026-11-22).
DIFF_UP_WORDS = re.compile(
    r"\b(độ chênh lệch|chênh lệch|hiệu số|hiệu|trừ đi|biến động|thay đổi|cao hơn|nhiều hơn|lớn hơn)\b"
)
# "A tăng bao nhiêu % so với B" is a growth and "A tăng bao nhiêu đồng so với B" a difference,
# for one company (owner approval 2026-11-22). Without "so với" the word "tăng" stays
# unexplained, so "Tăng lợi nhuận ... trong năm 2022" is refused.
INCREASE_WORDS = re.compile(r"\btăng\b(?! trưởng)(?=.*\bso với\b)")
PERCENT_WORDS = re.compile(r"%|\bphần trăm\b")
MONEY_WORDS = re.compile(r"\b(?:đồng|vnd|vnđ)\b")
# "A trừ đi B" and "hiệu (giữa) A và B" are A − B in the order the question names them (P4.5).
# "hiệu số" keeps the order of the other difference words (the later year first).
ORDERED_DIFF_WORDS = re.compile(r"\b(?:hiệu(?!\s+số\b)|trừ đi)\b")
DIFF_DOWN_WORDS = re.compile(r"\b(thấp hơn|ít hơn|bé hơn|nhỏ hơn)\b")
GROWTH_WORDS = re.compile(r"\b(tốc độ tăng trưởng|tỷ lệ tăng trưởng|tăng trưởng)\b")
AVG_WORDS = re.compile(r"\b(trung bình|bình quân)\b")
SUM_WORDS = re.compile(r"\b(tổng cộng|tổng|tích lũy|lũy kế)\b")
# "A của X các năm 2020, 2021 và 2022 cộng lại": a sum of one company's years (P4.2). It is
# read as a sum word only there, so it does not widen the sums of several companies.
ADD_UP_WORDS = re.compile(r"\bcộng lại\b")
MAX_WORDS = re.compile(r"\b(cao nhất|lớn nhất)\b")
MIN_WORDS = re.compile(r"\b(thấp nhất|nhỏ nhất)\b")
WHICH_WORDS = re.compile(r"\b(năm nào|công ty nào|doanh nghiệp nào|mã nào)\b")
# P4.1: "which is higher/lower" or "so sánh" asks to pick one of two companies (K42), not
# for their difference. "so sánh" and "hay" are read here only, not by layer 3's gate
# (grounding.py). A "nào ... cao hơn" question this planner now refuses (which year, or
# which company and by how much) used to get a difference here; with layer 3 on, it now
# passes the gate and goes to the LLM, whose plan is then checked by check_plan.
COMPARE_WORDS = re.compile(r"\bso sánh\b")
HIGHER_WORDS = re.compile(r"\b(cao hơn|nhiều hơn|lớn hơn)\b")
NO_DIRECTION_ASSUMPTION = "Câu hỏi không nêu chiều so sánh; hiển thị công ty có giá trị cao hơn."
DIFF_ONLY_WORDS = re.compile(r"\b(chênh lệch|hiệu số|biến động|thay đổi)\b")
AMOUNT_WORDS = re.compile(r"\b(bao nhiêu|mấy)\b")
CHOICE_WORDS = re.compile(r"\bhay\b")  # "FPT hay HPG": the two choices of a "nào" question
# A per-share amount is in đồng per share, not an amount in VND (K45).
PER_SHARE_PROGRAM_UNIT = "VND/share"
# A growth or a difference over a range of years uses its two ends (P4.5, owner decision
# 2026-11-15); the answer says so. No average per year and no compound growth is computed.
RANGE_ASSUMPTION_MARK = "không phải bình quân mỗi năm"
RANGE_ASSUMPTION = "{what} tính cho cả giai đoạn từ {start} đến {end} (giá trị cuối so với giá trị đầu), {mark}."
# The highest, lowest, mean or sum over a span uses every year of it (P4.2, owner decision 2026-11-19).
SPAN_ASSUMPTION = (
    "Giai đoạn từ năm {start} đến năm {end} được hiểu là mọi năm từ {start} đến {end}, "
    "tính cả năm đầu và năm cuối ({count} năm)."
)
# The mean of a ratio over several years is the mean of the yearly ratios (P4.2).
RATIO_MEAN_ASSUMPTION = (
    "{label} trung bình là trung bình cộng của {label} từng năm (mỗi năm có trọng số như nhau), "
    "không phải tỷ số tính từ tổng số liệu của các năm."
)
FILLER_PHRASES = re.compile(
    r"qua các năm tài chính|số tiền|số liệu|dữ liệu|khoản mục|đối với|cộng lại|"
    r"tính đến|cho đến|kết thúc|thời điểm|tại ngày|vào ngày|đến ngày|năm tài chính|báo cáo tài chính|"
    r"qua các năm|trong các năm tài chính|các năm tài chính|trong các năm|các năm|trong giai đoạn|giai đoạn|các mốc|là bao nhiêu|bao nhiêu|"
    r"số dư cuối kỳ|số dư cuối năm|số dư|giá trị còn lại|giá trị|trong \d+ năm|\d+ năm|"
    r"ctcp|công ty cổ phần|công ty cp|tổng công ty|công ty|tập đoàn"
)
# "ngân hàng" is never filler: "vay từ ngân hàng" narrows a line to bank loans (K47), and
# bank names are blanked as company names; "ngân hàng mẹ" is a scope word (SCOPE_WORDS).
FILLER_WORDS = {
    "của", "là", "có", "năm", "vào", "tại", "đến", "ngày", "trong", "kỳ", "cuối", "và", "với", "giữa",
    "xét", "nhóm", "đạt", "ghi", "nhận", "mức", "chỉ", "tiêu", "từ", "lên", "mấy", "số", "thì", "bằng", "mốc", "các", "hãy", "tính", "cho", "biết",
    # P4.5: words that do not change the item. "tndn" is left over only after a catalog phrase
    # took "thuế" ("lợi nhuận sau thuế TNDN"); in "chi phí thuế TNDN" the words "chi phí thuế" stay.
    "khoản", "ở", "xin", "ra", "tndn",
}
OPERATION_WORD_LISTS = (
    INCREASE_WORDS, RATIO_WORDS, CONNECTOR_WORDS, DIFF_UP_WORDS, DIFF_DOWN_WORDS, GROWTH_WORDS, AVG_WORDS,
    SUM_WORDS, MAX_WORDS, MIN_WORDS, WHICH_WORDS,
)
_PHRASES = phrase_table()
# Banks are read with their own items only (bank phase 2); Circular 200 lines never apply to them.
_BANK_PHRASES = bank_phrase_table()
_REGISTRY = build_extended_registry()


def _total_before_item(phrases: Sequence[Tuple[str, str]]) -> "re.Pattern[str]":
    return re.compile(
        r"\btổng(?:\s+cộng|\s+số)?\s+(?=(?:" + "|".join(re.escape(phrase) for phrase, _ in phrases) + r"))"
    )


def _share_in(phrases: Sequence[Tuple[str, str]]) -> "re.Pattern[str]":
    """"tỷ trọng A trong (tổng) B": the share of A in B, read as A ÷ B (owner approval 2026-11-22)."""
    names = "|".join(re.escape(phrase) for phrase, _ in phrases)
    return re.compile(
        rf"\btỷ trọng\s+(?:của\s+)?(?:{names})\s+trong\s+(?:tổng\s+(?:cộng\s+|số\s+)?)?(?:{names})"
    )


# "tổng" right before a catalog item is usually part of its name ("tổng nợ ngắn hạn" is
# current liabilities). It may still ask for a sum over several points, so it is a cue for a
# sum, but it never adds year-end balances of several years (K48; layer 3 uses the same rule).
TOTAL_BEFORE_ITEM = _total_before_item(_PHRASES)
_BANK_TOTAL_BEFORE_ITEM = _total_before_item(_BANK_PHRASES)
_SHARE_IN = _share_in(_PHRASES)
_BANK_SHARE_IN = _share_in(_BANK_PHRASES)


class Period(NamedTuple):
    year: int
    is_opening: bool
    is_stated_period: bool = False


class Intent(NamedTuple):
    companies: List[str]
    periods: List[Period]
    items: List[str]
    scope: str
    text: str
    residual: List[str]
    assumptions: Tuple[str, ...] = ()
    separate_sum: bool = False
    asks_amount: bool = False
    numbers: Tuple[str, ...] = ()
    period_range: bool = False
    mention_order: Tuple[str, ...] = ()
    span: Tuple[int, ...] = ()  # (first, last) when a span "giai đoạn A–B" was read as every year
    share_in: bool = False  # "tỷ trọng A trong (tổng) B"
    asks_percent: bool = False
    asks_money: bool = False
    bank: bool = False  # every company is a credit institution: bank items only (bank phase 2)


def _blank_companies(text: str, companies: List[str]) -> str:
    for pattern, _ in _company_name_patterns():
        text = pattern.sub(" ", text)
    for ticker in companies:
        # The ticker may be written in lower case (K24); "mã" keeps its old, case-sensitive match.
        text = re.sub(rf"\(?(?:mã\s+)?\b(?i:{ticker})\b\)?", " ", text)
    return text


def normalize_spelling(text: str) -> str:
    """Lower-case text, with "tỉ" written "tỷ" ("tỉ lệ", "tỉ đồng"); both spellings are used."""
    return re.sub(r"\btỉ\b", "tỷ", text.lower())


def names_stated_period(question: str) -> bool:
    """Tell whether the question names a period, which binds it to that period's report."""
    return bool(STUB_PERIOD_REGEX.search(question.lower()))


def _read_periods(text: str) -> Tuple[List[Period], str]:
    # A short first fiscal period, such as 06/4/2018 to 31/12/2018, is that year's report.
    stub = STUB_PERIOD_REGEX.search(text)
    if stub:
        return [Period(int(stub.group(1)), False, True)], PERIOD_REGEX.sub(" ", STUB_PERIOD_REGEX.sub(" ", text))
    span = RANGE_REGEX.search(text)
    if span:
        first, last = int(span.group(1)), int(span.group(2))
        if not first < last:
            return [], text
        periods = [Period(year, False) for year in range(first, last + 1)]
        return periods, text[: span.start()] + " " + text[span.end():]
    span = SPAN_REGEX.search(text)
    if span:
        # "từ đầu năm 2023 đến đầu năm 2019": a span must end after it starts, as a range must
        # (review finding 5, owner decision 2026-11-18). An opening balance is the year before's end.
        ends = [
            int(match.group("open_year")) - 1 if match.group("opening")
            else int(match.group("close_date") or match.group("close_long") or match.group("plain"))
            for match in PERIOD_REGEX.finditer(span.group(0))
        ]
        if len(ends) != 2 or not ends[0] < ends[1]:
            return [], text

    periods: List[Period] = []

    def take(match: "re.Match[str]") -> str:
        if match.group("opening"):
            periods.append(Period(int(match.group("open_year")), True))
        else:
            year = match.group("close_date") or match.group("close_long") or match.group("plain")
            periods.append(Period(int(year), False))
        return " "

    return periods, PERIOD_REGEX.sub(take, text)


_ALIASES = [(re.compile(pattern), name, assumption) for pattern, name, assumption in ITEM_ALIASES]
_BANK_ALIASES = [(re.compile(pattern), name, assumption) for pattern, name, assumption in BANK_ALIASES]
_BARE_PER_SHARE = re.compile(BARE_PER_SHARE_ALIAS[0])
_PER_SHARE_UNIT = re.compile(PER_SHARE_UNIT)


def _read_items_detail(text: str, bank: bool = False) -> Tuple[List[str], str, List[str]]:
    """Read catalog items; also return the assumptions of any alias wording that was used.

    With ``bank`` the bank items are read instead of the Circular 200 catalog.
    """
    found: List[Tuple[int, str]] = []
    assumptions: List[str] = []
    for pattern, name, assumption in (_BANK_ALIASES if bank else _ALIASES):
        for match in pattern.finditer(text):
            found.append((match.start(), name))
            assumptions.append(assumption)
        text = pattern.sub(" ", text)
    for phrase, name in (_BANK_PHRASES if bank else _PHRASES):
        while phrase in text:
            found.append((text.index(phrase), name))
            text = text.replace(phrase, " ", 1)
            if bank and phrase in BANK_PHRASE_ASSUMPTIONS:
                assumptions.append(BANK_PHRASE_ASSUMPTIONS[phrase])
    if bank:
        return [name for _, name in sorted(found)], text, list(dict.fromkeys(assumptions))
    if _PER_SHARE_UNIT.search(text) and all(name == "basic_eps" for _, name in found):
        _, name, assumption = BARE_PER_SHARE_ALIAS
        for match in _BARE_PER_SHARE.finditer(text):
            found.append((match.start(), name))
            assumptions.append(assumption)
        text = _BARE_PER_SHARE.sub(" ", text)
        if found:
            # The answer is per share, so "đồng/cổ phiếu" is its unit, not an unexplained word.
            text = _PER_SHARE_UNIT.sub(" ", text)
    return [name for _, name in sorted(found)], text, list(dict.fromkeys(assumptions))


def _read_items(text: str) -> Tuple[List[str], str]:
    items, text, _ = _read_items_detail(text)
    return items, text


def without_item_names(text: str, bank: bool = False) -> str:
    """Normalized text with every catalog item name and alias wording removed.

    A word inside a name, such as "tổng" in "tổng tài sản", does not ask for an operation.
    With ``bank`` the bank item names are removed instead.
    """
    return _read_items_detail(text, bank)[1]


def total_before_item(bank: bool = False) -> "re.Pattern[str]":
    """TOTAL_BEFORE_ITEM for the Circular 200 catalog, or for the bank items."""
    return _BANK_TOTAL_BEFORE_ITEM if bank else TOTAL_BEFORE_ITEM


def _asks_comparison(text: str) -> bool:
    """Whether the question asks which of two is higher or lower, or says "so sánh"."""
    which_direction = WHICH_WORDS.search(text) and (HIGHER_WORDS.search(text) or DIFF_DOWN_WORDS.search(text))
    return bool(COMPARE_WORDS.search(text) or which_direction)


def alias_assumptions(question: str) -> List[str]:
    """Assumptions of the alias wordings in a question (layer 3 builds its program from a plan)."""
    return _read_items_detail(re.sub(r"\s+", " ", question.lower()))[2]


def parse_intent(question: str) -> Optional[Intent]:
    """Split a question into its parts and report any unexplained words."""
    companies = extract_all_tickers(question)
    if not companies:
        return None
    bank = any(is_bank_ticker(company) for company in companies)
    if bank and not all(is_bank_ticker(company) for company in companies):
        return None  # a bank and a company of another form have no common items
    scope = extract_statement_scope(question, default="consolidated") or "consolidated"
    scope_assumptions: List[str] = []
    if bank and extract_statement_scope(question) is None and any(c in UNSCOPED_TICKERS for c in companies):
        # EVF prints no scope; with other companies there is no single scope to read.
        if len(companies) != 1:
            return None
        scope = UNSCOPED
        scope_assumptions.append(UNSCOPED_ASSUMPTION.format(ticker=companies[0]))
    text = normalize_spelling(_blank_companies(question, companies))
    text = re.sub(r"\s+", " ", text)
    period_range = not STUB_PERIOD_REGEX.search(text) and bool(RANGE_REGEX.search(text) or SPAN_REGEX.search(text))
    span_match = None if STUB_PERIOD_REGEX.search(text) else RANGE_REGEX.search(text)
    span = (int(span_match.group(1)), int(span_match.group(2))) if span_match else ()
    periods, text = _read_periods(text)
    if not periods:
        return None
    share_in = bool((_BANK_SHARE_IN if bank else _SHARE_IN).search(text))
    # A sum word that is not part of a line name ("lũy kế", "tổng giá trị ...").
    separate_sum = bool(SUM_WORDS.search(_read_items_detail(total_before_item(bank).sub(" ", text), bank)[1]))
    separate_sum = separate_sum or bool(ADD_UP_WORDS.search(text))
    items, text, assumptions = _read_items_detail(text, bank)
    assumptions = scope_assumptions + assumptions
    asks_amount = bool(AMOUNT_WORDS.search(text))  # read before units drop "bao nhiêu tỷ đồng"
    asks_percent = bool(PERCENT_WORDS.search(text))
    asks_money = bool(MONEY_WORDS.search(text))
    text = UNIT_REGEX.sub(" ", text)
    text = SCOPE_WORDS.sub(" ", text)
    operation_text = text
    if _asks_comparison(text):
        text = CHOICE_WORDS.sub(" ", COMPARE_WORDS.sub(" ", text))
    for pattern in OPERATION_WORD_LISTS:
        text = pattern.sub(" ", text)
    text = FILLER_PHRASES.sub(" ", text)
    words = re.findall(r"[^\W\d_]+", text)
    residual = [word for word in words if word not in FILLER_WORDS]
    unique_periods = list(dict.fromkeys(periods))
    # A number left after the periods, as in "lớn hơn 200.000 tỷ đồng" or "cao hơn 2 lần".
    numbers = tuple(re.findall(r"\d+", text))
    return Intent(
        companies, unique_periods, items, scope, operation_text, residual, tuple(assumptions), separate_sum,
        asks_amount, numbers, period_range, tuple(order_by_mention(question, companies)), span,
        share_in, asks_percent, asks_money, bank,
    )


class _Builder:
    def __init__(self, scope: str):
        self.scope = scope
        self.steps: List[ProgramStep] = []
        self.assumptions: List[str] = []

    def add(self, op: str, **fields) -> str:
        step_id = f"#{len(self.steps)}"
        self.steps.append(ProgramStep(step_id=step_id, op=op, statement_scope=self.scope, **fields))
        return step_id

    def value(self, item: str, company: str, period: Period) -> str:
        year = period.year - 1 if period.is_opening else period.year
        if period.is_opening:
            self.assumptions.append(f"Số đầu năm {period.year} lấy theo số cuối năm {year}.")
        if item in DERIVED_ITEMS:
            _, numerator, denominator = DERIVED_ITEMS[item]
            note = DERIVED_NOTES.get(item, DERIVED_ASSUMPTION)
            if note not in self.assumptions:
                self.assumptions.append(note)
            top = self.add("lookup", item=numerator, ticker=company, year=year)
            bottom = self.add("lookup", item=denominator, ticker=company, year=year)
            return self.add("ratio", operands=[top, bottom])
        if item in COMPOSITE_ITEMS:
            _, lines, assumption = COMPOSITE_ITEMS[item]
            self.assumptions.append(assumption)
            parts = [self.add("lookup", item=line, ticker=company, year=year) for line in lines]
            return self.add("sum", operands=parts)
        if item in DIFFERENCE_ITEMS:
            _, lines, note, _ = DIFFERENCE_ITEMS[item]
            self.assumptions.append(note)
            # Line 22 in net financial profit is read as line 30 decides; its note says so.
            expense_by_size = item != NET_FINANCIAL_ITEM and any(line in EXPENSE_ITEMS for line in lines)
            if expense_by_size and EXPENSE_ASSUMPTION not in self.assumptions:
                self.assumptions.append(EXPENSE_ASSUMPTION)
            parts = [self.add("lookup", item=line, ticker=company, year=year) for line in lines]
            return self.add("diff", operands=parts)
        if item in EXPENSE_ITEMS and EXPENSE_ASSUMPTION not in self.assumptions:
            self.assumptions.append(EXPENSE_ASSUMPTION)
        if item in BANK_SIZE_ASSUMPTIONS and BANK_SIZE_ASSUMPTIONS[item] not in self.assumptions:
            self.assumptions.append(BANK_SIZE_ASSUMPTIONS[item])
        report_year = period.year if period.is_stated_period else None
        return self.add("lookup", item=item, ticker=company, year=year, report_year=report_year)

    def program(self, final: str, name: str, unit: str) -> Program:
        return Program(
            steps=self.steps, final_step_id=final, name=name, unit=unit,
            assumptions=list(dict.fromkeys(self.assumptions)),
        )


def _item_unit(item: str) -> str:
    return "ratio" if item in DERIVED_ITEMS else "VND"


def _across(intent: Intent, item: str) -> Tuple[List[Tuple[str, Period]], List[str]]:
    """Return the (company, period) points to compare and their answer labels."""
    if len(intent.companies) == 1:
        return [(intent.companies[0], p) for p in intent.periods], period_labels(intent.periods, item)
    return [(c, intent.periods[0]) for c in intent.companies], list(intent.companies)


def _compare(intent: Intent, item: str, builder: _Builder) -> Optional[Program]:
    """Which of two companies is higher (or lower) on one item in one period (P4.1).

    Anything wider, or a question that also asks for an amount or a difference, gets no
    program: ranking, several periods and "which year" are not this step.
    """
    text = intent.text
    lower = bool(DIFF_DOWN_WORDS.search(text))
    if len(intent.companies) != 2 or len(intent.periods) != 1 or (lower and HIGHER_WORDS.search(text)):
        return None
    other_operations = (DIFF_ONLY_WORDS, GROWTH_WORDS, AVG_WORDS, MAX_WORDS, MIN_WORDS, RATIO_WORDS)
    if intent.asks_amount or intent.separate_sum or any(words.search(text) for words in other_operations):
        return None
    if not lower and not HIGHER_WORDS.search(text):
        builder.assumptions.append(NO_DIRECTION_ASSUMPTION)
    across, labels = _across(intent, item)
    operands = [builder.value(item, company, period) for company, period in across]
    final = builder.add("argmin" if lower else "argmax", operands=operands, labels=labels)
    unit = PER_SHARE_PROGRAM_UNIT if item in PER_SHARE_ITEMS else _item_unit(item)
    label = display_name(item, _REGISTRY)
    return builder.program(final, f"Công ty có {label} {'thấp hơn' if lower else 'cao hơn'}", unit)


def _period_text(period: Period, item: str) -> str:
    if period.is_opening:
        return f"đầu năm {period.year}"
    return f"{'cuối năm' if is_balance_sheet_item(item) else 'năm'} {period.year}"


def period_labels(periods: Sequence[Period], item: str) -> List[str]:
    """Answer labels for one company's periods.

    The year alone ("2024") when every period is a year end. When an opening balance is among
    them, each label names its balance date ("đầu năm 2024", "cuối năm 2024"), so the two
    balances of one year stay apart in the answer and in a tie (P4.2 review).
    """
    if any(period.is_opening for period in periods):
        return [_period_text(period, item) for period in periods]
    return [str(period.year) for period in periods]


def _range_ends(periods: List[Period]) -> Optional[List[Period]]:
    """The first and last period of a range when they are more than one year apart, else None."""
    ends = sorted(periods, key=lambda period: (period.year, not period.is_opening))
    first, last = ends[0], ends[-1]
    span = (last.year - last.is_opening) - (first.year - first.is_opening)
    return [first, last] if span > 1 else None


def _plan(intent: Intent) -> Optional[Program]:
    text, items, companies, periods = intent.text, intent.items, intent.companies, intent.periods
    builder = _Builder(intent.scope)
    builder.assumptions.extend(intent.assumptions)
    if any(p.is_opening and not all(is_balance_sheet_item(i) for i in items) for p in periods):
        return None
    is_max = bool(MAX_WORDS.search(text))
    is_min = bool(MIN_WORDS.search(text))
    if is_max and is_min:
        return None
    ordered = bool(ORDERED_DIFF_WORDS.search(text))
    if ordered and (HIGHER_WORDS.search(text) or DIFF_DOWN_WORDS.search(text)):
        # "Hiệu giữa A và B, B cao hơn bao nhiêu?": the stated order and a direction word can
        # disagree, so no order is chosen (review finding 2, owner decision 2026-11-18).
        return None
    if AVG_WORDS.search(text) and (
        GROWTH_WORDS.search(text) or DIFF_UP_WORDS.search(text) or DIFF_DOWN_WORDS.search(text)
        or INCREASE_WORDS.search(text)
    ):
        # An average growth or difference is not computed, over a range or not (review finding 4);
        # "tăng trung bình ... so với" is one too (bank phase 2 review).
        return None
    if ordered and len(items) == 2 and items[0] == items[1]:
        # "X của A năm 2018 trừ đi X của B năm 2018" names the one item twice.
        items = items[:1]

    if len(items) == 2 and len(companies) == 1 and len(periods) == 1:
        if not (RATIO_WORDS.search(text) and (CONNECTOR_WORDS.search(text) or intent.share_in)):
            return None
        if INCREASE_WORDS.search(text):
            return None
        if any(item in DERIVED_ITEMS for item in items):
            return None
        top = builder.value(items[0], companies[0], periods[0])
        bottom = builder.value(items[1], companies[0], periods[0])
        name = f"{display_name(items[0], _REGISTRY)} / {display_name(items[1], _REGISTRY)}"
        return builder.program(builder.add("ratio", operands=[top, bottom]), name, "ratio")

    if len(items) != 1:
        return None
    item = items[0]
    label = display_name(item, _REGISTRY)
    unit = _item_unit(item)
    is_diff = bool(DIFF_UP_WORDS.search(text) or DIFF_DOWN_WORDS.search(text))
    is_growth = bool(GROWTH_WORDS.search(text))
    if INCREASE_WORDS.search(text):
        # "tăng ... so với": one company at two periods; the unit asked says growth or amount.
        if is_diff or is_growth or len(companies) != 1 or intent.asks_percent == intent.asks_money:
            return None
        is_growth, is_diff = intent.asks_percent, intent.asks_money
    is_avg = bool(AVG_WORDS.search(text))
    is_which = bool(WHICH_WORDS.search(text))
    range_note = None
    if (is_diff or is_growth) and intent.period_range and len(companies) == 1 and len(periods) >= 2:
        # A growth or difference "từ năm A đến năm B": the two ends, never an average per year.
        if ordered:
            return None
        ends = _range_ends(periods)
        if ends is not None:
            if is_max or is_min or is_which or intent.separate_sum:
                return None
            periods = ends
            intent = intent._replace(periods=ends)
            range_note = RANGE_ASSUMPTION.format(
                what="Tăng trưởng" if is_growth else "Chênh lệch",
                start=_period_text(ends[0], item),
                end=_period_text(ends[1], item),
                mark=RANGE_ASSUMPTION_MARK,
            )
    if intent.period_range and not (is_diff or is_growth):
        # P4.2: an aggregate over a span reads every year of it, for one company. A span written
        # with dates or opening balances ("từ đầu năm 2022 đến cuối năm 2024") is not read so.
        if len(intent.span) != 2 or len(companies) != 1:
            return None
        start, end = intent.span
        builder.assumptions.append(SPAN_ASSUMPTION.format(start=start, end=end, count=end - start + 1))
    points = len(companies) * len(periods)

    if _asks_comparison(text):
        # Tested before the difference words, which share "cao hơn" (K42).
        return _compare(intent, item, builder)
    if len(companies) > 1 and len(periods) > 1:
        return None
    if points == 1:
        if is_diff or is_growth or is_avg or is_max or is_min or is_which or RATIO_WORDS.search(text):
            return None
        return builder.program(builder.value(item, companies[0], periods[0]), label, unit)

    if RATIO_WORDS.search(text) and not is_growth:
        return None
    across, labels = _across(intent, item)

    if is_diff or is_growth:
        if points != 2 or is_diff == is_growth:
            return None
        if ordered:
            # The first point named minus the second (a direction word was refused above).
            if len(companies) > 1:
                across = [(company, periods[0]) for company in (intent.mention_order or companies)]
        elif len(companies) == 1:
            across = sorted(across, key=lambda point: (point[1].year, not point[1].is_opening), reverse=True)
        if range_note is not None:
            builder.assumptions.append(range_note)
        first = builder.value(item, *across[0])
        second = builder.value(item, *across[1])
        if is_growth:
            if len(companies) != 1:
                return None
            final = builder.add("pct_change", operands=[first, second])
            return builder.program(final, f"Tăng trưởng {label}", "ratio")
        if DIFF_DOWN_WORDS.search(text) and len(companies) > 1:
            first, second = second, first
        return builder.program(builder.add("diff", operands=[first, second]), f"Chênh lệch {label}", unit)

    operands = [builder.value(item, company, period) for company, period in across]
    # One company over several years: each operand is labelled with its year (P4.2), so the
    # answer can name the year of the highest or lowest value and a refusal can name a gap.
    series_labels = labels if len(companies) == 1 else []
    if is_which and (is_max or is_min):
        op = "argmax" if is_max else "argmin"
        return builder.program(builder.add(op, operands=operands, labels=labels), f"Lựa chọn theo {label}", unit)
    if is_which:
        return None
    if is_max or is_min:
        final = builder.add("max" if is_max else "min", operands=operands, labels=series_labels)
        return builder.program(final, f"{label} {'cao nhất' if is_max else 'thấp nhất'}", unit)
    if is_avg:
        if series_labels and item in DERIVED_ITEMS:
            builder.assumptions.append(RATIO_MEAN_ASSUMPTION.format(label=label))
        final = builder.add("avg", operands=operands, labels=series_labels)
        return builder.program(final, f"Trung bình {label}", unit)
    asks_sum = SUM_WORDS.search(text) or (series_labels and ADD_UP_WORDS.search(text))
    if asks_sum and item not in DERIVED_ITEMS and item not in PER_SHARE_ITEMS:
        if len(intent.periods) > 1 and is_balance_sheet_item(item) and not intent.separate_sum:
            return None
        return builder.program(builder.add("sum", operands=operands, labels=series_labels), f"Tổng {label}", unit)
    return None


def plan_question(question: str) -> Optional[Program]:
    """Return a program for the question, or None when any part is unexplained."""
    intent = parse_intent(question)
    if intent is None or intent.residual or intent.numbers or not intent.items:
        return None
    # Catalog line codes follow Circular 200; securities firms and insurers use them for other lines (K46).
    if any(company in OTHER_TEMPLATE_TICKERS for company in intent.companies):
        return None
    if "taxes_payable_to_state" in intent.items:
        text = " ".join(question.lower().split())
        during = _DURING_TAX_YEAR.findall(text)
        closing = set(_TAX_CLOSING_YEAR.findall(text))
        if len(intent.periods) == 1 and ("số dư cuối kỳ" in text or "số dư cuối năm" in text):
            closing.add(str(intent.periods[0].year))
        if any((year not in closing) if year else len(closing) != 1 for year in during):
            return None
    return _plan(intent)
