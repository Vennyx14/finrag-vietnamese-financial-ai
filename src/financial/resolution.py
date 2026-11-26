"""Typed metric resolution and safe abstention for FinRAG.

Resolves natural-language Vietnamese queries into explicit, typed resolution
outcomes (RESOLVED, AMBIGUOUS, UNSUPPORTED, NEEDS_CLARIFICATION) before
executing data retrieval or calculations. Eliminates keyword catch-alls and
enforces negative qualifier checks.
"""

from enum import Enum
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel, ConfigDict, Field

from src.financial.metrics import MetricRegistry, default_metric_registry
from src.financial.program.catalog import COMPOSITE_ITEMS, DIFFERENCE_ITEMS, LINE_ITEMS, phrase_table
from src.pipeline.query import (
    VN_STOPWORDS,
    extract_all_tickers,
    extract_fiscal_years,
    extract_statement_scope,
    extract_ticker,
)

MULTI_ENTITY_INDICATORS = [
    "trong nhóm", "các công ty", "so sánh giữa", "so sánh",
    "giữa các", "doanh nghiệp có", "công ty nào", "danh sách các",
    "các doanh nghiệp",
]

_CATALOG_PHRASES = phrase_table()
_PLAN_TARGET_METRIC = "(?:" + "|".join(
    [re.escape(phrase) for phrase, _ in _CATALOG_PHRASES]
    + ["doanh thu", "lợi nhuận thuần", "lợi nhuận", "roa", "roe"]
) + ")"

# These intents remain unsupported even when a reported metric appears in the question.
OUT_OF_SCOPE_REQUESTS = (
    (
        re.compile(r"\b(?:dự báo|dự đoán|dự phóng|dự kiến|ước (?:tính|lượng)(?! kế toán\b)|triển vọng|sẽ)\b"),
        "Dự báo và ước tính kết quả tài chính nằm ngoài phạm vi hỗ trợ.",
    ),
    (
        re.compile(
            r"\b(?:nên (?:tiếp tục )?(?:mua|bán|nắm giữ|giữ|đầu tư|rót vốn)|có nên|"
            r"đáng (?:mua|đầu tư)|cổ phiếu tốt|khuyến nghị|tư vấn đầu tư)\b"
            r"|\brót vốn\b.*\bkhông[?!. ]*$"
        ),
        "Khuyến nghị đầu tư hoặc mua, bán, nắm giữ cổ phiếu nằm ngoài phạm vi hỗ trợ.",
    ),
    (
        re.compile(r"\b(?:định giá(?! lại\b)|giá (?:hợp lý|mục tiêu)(?: của)? cổ phiếu)\b"),
        "Định giá cổ phiếu nằm ngoài phạm vi hỗ trợ.",
    ),
    (
        re.compile(
            rf"\b{_PLAN_TARGET_METRIC} kế hoạch\b"
            rf"|(?<!thực hiện )\b(?:chỉ tiêu kế hoạch|(?:kế hoạch|mục tiêu) {_PLAN_TARGET_METRIC})\b"
        ),
        "FinRAG chỉ hỗ trợ số liệu đã báo cáo. Chỉ tiêu kế hoạch và mục tiêu nằm ngoài phạm vi hỗ trợ.",
    ),
)

# K49: profit paid or distributed to owners (dividends) and profit of or from subsidiaries,
# joint ventures or associates are other items than the company's Lợi nhuận sau thuế. No
# catalog line holds them, so they are refused before both planners (no template plan, no
# LLM call). The profit word must stand next to the verb or the investee, so a formula such
# as "lợi nhuận sau thuế chia cho vốn chủ sở hữu" or the parent's share of profit
# ("lợi nhuận sau thuế của cổ đông công ty mẹ") is not matched.
_PAY = r"(?:chia|trả|chi trả|phân phối)"
_OWNERS = r"(?:các )?(?:cổ đông|chủ sở hữu)"
_INVESTEE = r"(?:các )?(?:công ty (?:con|liên doanh|liên kết)|liên doanh|liên kết)"
PROFIT_LOOKALIKES = (
    re.compile(
        rf"\blợi nhuận (?:đã |được )?{_PAY}(?: cho)? {_OWNERS}\b"
        rf"|\b{_PAY} lợi nhuận(?: cho)? {_OWNERS}\b"
        rf"|\blợi nhuận (?:để |dùng để )?{_PAY} cổ tức\b"
    ),
    re.compile(rf"\blợi nhuận (?:(?:sau|trước) thuế |thuần |ròng )?(?:của|từ|trong|tại) {_INVESTEE}\b"),
)

_COMPARISON = r"(?:(?:cao|thấp|lớn|nhỏ|nhiều|ít|bé|kém) hơn|trên|dưới|bằng|vượt(?: quá)?|ít nhất|tối thiểu|tối đa|không quá)"
THRESHOLD_COMPARISON = re.compile(
    rf"(?:\b{_COMPARISON}\s+|[<>]=?\s*|[≤≥]\s*)(?:mức\s+)?[+-]?\d+(?:[.,]\d+)*"
    r"(?=\s*(?:%|(?:tỷ|tỉ|triệu|nghìn|ngàn|đồng|vnd|lần|phần trăm|không)\b|[?!.]*$))"
)
YES_NO_COMPARISON = re.compile(rf"\bcó\b.*\b{_COMPARISON}\b.*\bkhông[?!. ]*$")

# Average (mean) growth: the base path computes only the change between two periods and the
# template planner refuses an average with a growth (P4.5 review), so it is refused before
# both planners. The two words must stand close together (an item name may sit between them)
# or name a yearly average; an averaged balance with no growth word ("vốn chủ sở hữu bình
# quân", K50) is not matched.
_GROWTH = r"(?:tăng trưởng|tốc độ tăng|tỷ lệ tăng|tỉ lệ tăng)"
_AVERAGE = r"(?:bình quân|trung bình)"
AVERAGE_GROWTH = re.compile(
    rf"\b{_GROWTH}(?:\s+\S+){{0,8}}?\s+{_AVERAGE}\b"
    rf"|\b{_AVERAGE}(?:\s+\S+){{0,3}}?\s+{_GROWTH}\b"
    rf"|\b{_GROWTH}\b.*\b{_AVERAGE}\s+(?:mỗi|hàng|một)\s+năm\b"
)


class ResolutionStatus(str, Enum):
    """Lifecycle status of natural language query resolution."""
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    UNSUPPORTED = "unsupported"
    NEEDS_CLARIFICATION = "needs_clarification"


class ResolutionResult(BaseModel):
    """Explicit, typed result of query understanding and metric resolution."""

    model_config = ConfigDict(frozen=True)

    status: ResolutionStatus
    metric: Optional[str] = None
    operation: Optional[str] = None
    ticker: Optional[str] = None
    entities: List[str] = Field(default_factory=list)
    fiscal_year: Optional[int] = None
    years: Optional[List[int]] = None
    statement_scope: str = "consolidated"
    reason: Optional[str] = None
    actionable_guidance: Optional[str] = None
    is_terminal_refusal: bool = False
    assumptions: List[str] = Field(default_factory=list)
    raw_query: str = ""

    @property
    def is_resolved(self) -> bool:
        return self.status == ResolutionStatus.RESOLVED




MULTI_PERIOD_PATTERN = re.compile(
    r"\btrong\s+\d+\s+năm\b|\bqua các năm\b|\btừ\s+(năm\s+)?\d{4}\s+đến\s+(năm\s+)?\d{4}\b"
)


TOTAL_ASSETS_PATTERN = re.compile(r"tổng (cộng )?tài sản(?! cố định| ngắn hạn| dài hạn| thuần)")
GROWTH_SUBJECT_WORDS = {"của", "năm", "doanh", "so", "từ", "giữa", "trong", "bình", "kép"}
# A per-share figure (EPS) is never one of the amount metrics, whatever profit word it names (K45).
PER_SHARE_PATTERN = re.compile(r"\b(?:trên|mỗi)\s+(?:một\s+)?cổ phiếu|/\s*cổ phiếu|\beps\b")
DERIVED_QUESTION_PATTERN = re.compile(
    r"\b(tỷ lệ|tỷ số|tỷ trọng|chênh lệch|hiệu số|biến động|thay đổi|cao hơn|thấp hơn|"
    r"nhiều hơn|ít hơn|tăng bao nhiêu|giảm bao nhiêu|đầu năm|đầu kỳ|chiếm|phần trăm)\b|\btrên\s+(tổng|vốn|vcsh|doanh thu|nợ|tài sản)"
    # The base amounts are never asked in percent, and "X/Y" between two words is a ratio (K44).
    # A slash between digits is a date ("31/12/2024") and is not matched.
    r"|%|[^\W\d_]\s*/\s*[^\W\d_]"
)

# K49: a base-metric word inside the name of another item ("doanh thu chưa thực hiện",
# "dự thu cổ tức, lợi nhuận được chia") never answers with the base metric. The program
# catalog's phrases are matched longest first, so a base phrase that is part of a longer
# item name does not hide it; names outside the catalog are listed here.
_OTHER_ITEM_NAMES = frozenset(item.name for item in LINE_ITEMS) | frozenset(COMPOSITE_ITEMS) | frozenset(DIFFERENCE_ITEMS)
LOOKALIKE_ITEM_NAMES = (
    "lợi nhuận được chia",       # dividends and profit shares received or receivable
    *(
        f"lợi nhuận {relation} công ty {company_type}"
        for relation in ("từ", "trong")
        for company_type in ("liên doanh", "liên kết")
    ),
    *(
        f"lợi nhuận {prefix}{verb} cho {recipient}"
        for prefix in ("", "đã ")
        for verb in ("trả", "chia", "phân phối")
        for recipient in ("chủ sở hữu", "cổ đông")
    ),
    "lợi nhuận chưa thực hiện",  # unrealised profit
    "doanh thu nhận trước",      # revenue received in advance
    "thuộc vốn chủ sở hữu",      # "Quỹ khác thuộc vốn chủ sở hữu"
    "cổ đông không kiểm soát",   # the non-controlling share of profit or equity
    "vòng quay",                 # turnover ratios ("vòng quay vốn chủ sở hữu")
)


def named_other_item(text_lower: str) -> Optional[str]:
    """Return the name of a non-base item the question names, or None."""
    text = re.sub(r"\s+", " ", text_lower)
    for phrase in LOOKALIKE_ITEM_NAMES:
        if phrase in text:
            return phrase
    for phrase, name in _CATALOG_PHRASES:
        if phrase in text:
            if name in _OTHER_ITEM_NAMES:
                return phrase
            text = text.replace(phrase, " ")
    return None


def resolve_query(
    raw_question: str,
    registry: Optional[MetricRegistry] = None,
) -> ResolutionResult:
    """Deterministically resolve a Vietnamese financial question into a ResolutionResult.

    Enforces:
    - Rejection of multi-company comparison / ranking queries (unsupported in MVP).
    - Rejection of specific profit sub-items (before tax, gross, operating, other).
    - Rejection of specific revenue sub-items (financial, leasing, gross Line 01).
    - Rejection of non-revenue growth calculations.
    - Explicit recorded assumptions for bare terms ("lợi nhuận", "doanh thu").
    - Clean distinction between UNSUPPORTED, NEEDS_CLARIFICATION, and RESOLVED.
    """
    reg = registry or default_metric_registry

    if not raw_question or not raw_question.strip():
        return ResolutionResult(
            status=ResolutionStatus.NEEDS_CLARIFICATION,
            reason="Câu hỏi rỗng hoặc chỉ chứa khoảng trắng.",
            actionable_guidance="Vui lòng nhập câu hỏi tài chính (ví dụ: 'Biên lợi nhuận ròng FPT năm 2024').",
            raw_query=raw_question,
        )

    text = raw_question.strip()
    text_lower = text.lower()

    intent_text = " ".join(unicodedata.normalize("NFC", text_lower).split())
    for pattern, reason in OUT_OF_SCOPE_REQUESTS:
        if pattern.search(intent_text):
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                reason=reason,
                is_terminal_refusal=True,
                raw_query=text,
            )
    for pattern in PROFIT_LOOKALIKES:
        match = pattern.search(intent_text)
        if match:
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                reason=(
                    f"Câu hỏi nêu khoản mục '{match.group(0)}', không phải Lợi nhuận sau thuế của doanh nghiệp."
                ),
                actionable_guidance=(
                    f"Khoản mục '{match.group(0)}' (lợi nhuận chia hoặc trả cho chủ sở hữu, cổ tức, hoặc lợi "
                    "nhuận của, từ công ty con, công ty liên doanh, liên kết) khác với Lợi nhuận sau thuế của "
                    "doanh nghiệp, và FinRAG chưa hỗ trợ khoản mục này."
                ),
                is_terminal_refusal=True,
                raw_query=text,
            )
    if THRESHOLD_COMPARISON.search(intent_text) or YES_NO_COMPARISON.search(intent_text):
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            reason="FinRAG chưa hỗ trợ câu hỏi so sánh có/không hoặc so sánh với một ngưỡng.",
            is_terminal_refusal=True,
            raw_query=text,
        )
    if AVERAGE_GROWTH.search(intent_text):
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            reason=(
                "FinRAG chưa hỗ trợ tăng trưởng bình quân hoặc trung bình; hệ thống chỉ tính tăng trưởng "
                "giữa hai kỳ được nêu (giá trị cuối so với giá trị đầu)."
            ),
            is_terminal_refusal=True,
            raw_query=text,
        )

    # 1. Entity extraction & Multi-company detection
    tickers = extract_all_tickers(text)
    has_multi_indicator = any(ind in text_lower for ind in MULTI_ENTITY_INDICATORS)

    if len(tickers) > 1 or (len(tickers) >= 1 and has_multi_indicator):
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            entities=tickers,
            reason=f"Phát hiện truy vấn so sánh hoặc xếp hạng nhiều công ty ({', '.join(tickers)}).",
            actionable_guidance=(
                "FinRAG hiện tại chỉ hỗ trợ truy vấn chỉ tiêu tài chính cho từng "
                "doanh nghiệp đơn lẻ, chưa hỗ trợ so sánh hoặc xếp hạng giữa nhiều công ty."
            ),
            raw_query=text,
        )

    primary_ticker = tickers[0] if tickers else None

    # 2. Scope extraction
    scope = extract_statement_scope(text, default="consolidated") or "consolidated"

    # 3. Temporal extraction
    year_matches = extract_fiscal_years(text)

    # 3a. Multi-period aggregation (the engine computes one period or one YoY pair)
    distinct_years = set(year_matches)
    is_multi_period = len(distinct_years) > 1 or MULTI_PERIOD_PATTERN.search(text_lower)
    if is_multi_period and "tăng trưởng" not in text_lower:
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            ticker=primary_ticker,
            entities=tickers,
            years=year_matches,
            statement_scope=scope,
            reason="Phát hiện truy vấn tổng hợp qua nhiều kỳ.",
            actionable_guidance=(
                "FinRAG hiện tại chỉ hỗ trợ một năm tài chính hoặc tăng trưởng doanh thu "
                "giữa hai năm, chưa hỗ trợ tổng hoặc trung bình qua nhiều năm."
            ),
            raw_query=text,
        )

    # 4. Negative Qualifier Checks (Sub-item allowlists and disallowlists)

    # Per-share questions: the base path has no per-share metric (K45).
    if PER_SHARE_PATTERN.search(text_lower):
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            ticker=primary_ticker,
            entities=tickers,
            statement_scope=scope,
            fiscal_year=year_matches[0] if year_matches else None,
            reason="Chỉ tiêu tính trên mỗi cổ phiếu (EPS) không phải một trong các chỉ tiêu tổng số của FinRAG MVP.",
            actionable_guidance=(
                "Chỉ tiêu trên mỗi cổ phiếu chỉ được đọc là lãi cơ bản trên cổ phiếu (Mã số 70), và chỉ khi "
                "báo cáo của công ty có dòng này. Lãi suy giảm trên cổ phiếu và tổng số tính trên mỗi cổ phiếu "
                "chưa được hỗ trợ."
            ),
            raw_query=text,
        )

    # 4a. Profit qualifiers that must NOT resolve to net_income
    unsupported_profit_qualifiers = [
        ("trước thuế", "Lợi nhuận trước thuế"),
        ("lntt", "Lợi nhuận trước thuế (LNTT)"),
        ("pbt", "Profit Before Tax (PBT)"),
        ("lợi nhuận gộp", "Lợi nhuận gộp"),
        ("lãi gộp", "Lãi gộp"),
        ("hoạt động kinh doanh", "Lợi nhuận từ hoạt động kinh doanh"),
        ("lợi nhuận khác", "Lợi nhuận khác"),
        ("lợi nhuận tài chính", "Lợi nhuận tài chính"),
        ("hoạt động tài chính", "Lợi nhuận hoạt động tài chính"),
        ("chưa phân phối", "Lợi nhuận sau thuế chưa phân phối"),
    ]
    for pattern, label in unsupported_profit_qualifiers:
        if pattern in text_lower:
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                fiscal_year=year_matches[0] if year_matches else None,
                reason=f"Chỉ tiêu '{label}' chưa được hỗ trợ (FinRAG MVP chỉ hỗ trợ Lợi nhuận sau thuế).",
                actionable_guidance=(
                    f"FinRAG MVP hiện chỉ hỗ trợ Lợi nhuận sau thuế (LNST, Mã số 60). "
                    f"Chỉ tiêu '{label}' chưa được hỗ trợ."
                ),
                raw_query=text,
            )

    # 4b. Revenue qualifiers that must NOT resolve to net_revenue
    unsupported_rev_qualifiers = [
        ("cho thuê", "Doanh thu cho thuê"),
        ("hoạt động tài chính", "Doanh thu hoạt động tài chính"),
        ("tài chính", "Doanh thu tài chính"),
        ("doanh thu khác", "Doanh thu khác"),
        ("thu nhập khác", "Thu nhập khác"),
        ("thu nhập tài chính", "Thu nhập tài chính"),
        ("lãi tiền gửi", "Lãi tiền gửi"),
        ("bán hàng và cung cấp dịch vụ", "Doanh thu bán hàng và cung cấp dịch vụ (gộp)"),
    ]
    for pattern, label in unsupported_rev_qualifiers:
        # Check pattern presence, making sure not to disallow "Doanh thu thuần về bán hàng và cung cấp dịch vụ"
        if pattern in text_lower and "thuần" not in text_lower:
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                fiscal_year=year_matches[0] if year_matches else None,
                reason=f"Chỉ tiêu '{label}' chưa được hỗ trợ (FinRAG MVP chỉ hỗ trợ Doanh thu thuần).",
                actionable_guidance=(
                    f"FinRAG MVP hiện chỉ hỗ trợ Doanh thu thuần (Mã số 10). "
                    f"Chỉ tiêu '{label}' chưa được hỗ trợ."
                ),
                raw_query=text,
            )

    # 4c. Growth applied to non-revenue metrics
    is_growth_query = "tăng trưởng" in text_lower or "growth" in text_lower or "tốc độ tăng" in text_lower
    if is_growth_query:
        unsupported_growth_targets = [
            ("lợi nhuận", "lợi nhuận"),
            ("chi phí", "chi phí"),
            ("tổng tài sản", "tổng tài sản"),
            ("tài sản", "tài sản"),
            ("vốn chủ sở hữu", "vốn chủ sở hữu"),
            ("vốn", "vốn"),
            ("khoản phải thu", "khoản phải thu"),
            ("phải thu", "khoản phải thu"),
            ("nợ", "nợ"),
            ("dư nợ", "dư nợ"),
            ("var", "giá trị rủi ro (VaR)"),
            ("rủi ro", "rủi ro"),
        ]
        for pattern, label in unsupported_growth_targets:
            if pattern in text_lower:
                return ResolutionResult(
                    status=ResolutionStatus.UNSUPPORTED,
                    ticker=primary_ticker,
                    entities=tickers,
                    statement_scope=scope,
                    fiscal_year=year_matches[0] if year_matches else None,
                    years=year_matches[:2] if len(year_matches) >= 2 else None,
                    reason=f"Tăng trưởng cho '{label}' chưa được hỗ trợ (chỉ hỗ trợ tăng trưởng doanh thu).",
                    actionable_guidance=(
                        f"FinRAG MVP hiện chỉ hỗ trợ Tăng trưởng doanh thu thuần. "
                        f"Tốc độ tăng trưởng cho '{label}' chưa được hỗ trợ."
                    ),
                    raw_query=text,
                )

    # 4d. Banking / Capital adequacy / Advanced metrics
    banking_patterns = [
        ("an toàn vốn", "Tỷ lệ an toàn vốn (CAR)"),
        ("car", "Tỷ lệ an toàn vốn (CAR)"),
        ("nợ xấu", "Tỷ lệ nợ xấu"),
        ("dư nợ tín dụng", "Dư nợ tín dụng"),
        ("casa", "Tỷ lệ CASA"),
        ("nim", "Biên lãi thuần (NIM)"),
        ("cir", "Tỷ lệ CIR"),
    ]
    for pattern, label in banking_patterns:
        if re.search(r"\b" + re.escape(pattern) + r"\b", text_lower):
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                fiscal_year=year_matches[0] if year_matches else None,
                reason=f"Chỉ tiêu chuyên ngành ngân hàng '{label}' chưa được hỗ trợ.",
                actionable_guidance=(
                    "Chỉ tiêu tài chính chưa được hỗ trợ hoặc không nhận diện được. "
                    "FinRAG MVP hỗ trợ: Doanh thu thuần, Lợi nhuận sau thuế, Tổng tài sản, "
                    "Vốn chủ sở hữu, Biên lợi nhuận ròng, ROA, ROE, Tăng trưởng doanh thu."
                ),
                raw_query=text,
            )

    # 4e. Sub-annual / Interim period detection (Quarterly, Semi-annual)
    interim_period_patterns = [
        r"\bq[1-4]\b",
        r"\bquý\s*([1-4]|i{1,3}|iv)\b",
        r"\b[369]\s*tháng\b",
        r"\b[369]t\b",
        r"\bnửa\s*đầu\b",
        r"\bnửa\s*cuối\b",
        r"\bbán\s*niên\b",
    ]
    for pat in interim_period_patterns:
        if re.search(pat, text_lower):
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                fiscal_year=year_matches[0] if year_matches else None,
                reason="Dữ liệu theo quý/nửa năm chưa được hỗ trợ (FinRAG MVP chỉ hỗ trợ báo cáo năm tài chính).",
                actionable_guidance=(
                    "FinRAG MVP chỉ hỗ trợ dữ liệu năm tài chính đầy đủ (annual). "
                    "Báo cáo quý (Q1/Q2/Q3/Q4) và báo cáo 6 tháng/bán niên chưa được hỗ trợ."
                ),
                raw_query=text,
            )

    # 5. Missing Ticker or Year Checks (NEEDS_CLARIFICATION)
    if not primary_ticker:
        return ResolutionResult(
            status=ResolutionStatus.NEEDS_CLARIFICATION,
            entities=[],
            fiscal_year=year_matches[0] if year_matches else None,
            statement_scope=scope,
            reason="Không tìm thấy mã chứng khoán trong câu hỏi.",
            actionable_guidance=(
                "FinRAG không tìm thấy mã chứng khoán trong câu hỏi. "
                "Vui lòng cung cấp mã niêm yết (ví dụ: FPT, HPG, VNM, MWG, PNJ, GAS)."
            ),
            raw_query=text,
        )

    # 6. Supported Metric and Operation Resolution
    resolved_metric = None
    resolved_op = None
    assumptions = []

    # Bare "tăng trưởng" means revenue growth; growth of a named item does not.
    if is_growth_query and "doanh thu" not in text_lower:
        subject = re.search(r"tăng trưởng\s+(\S+)", text_lower)
        if (
            subject
            and subject.group(1) not in GROWTH_SUBJECT_WORDS
            and subject.group(1).upper() not in tickers
        ):
            return ResolutionResult(
                status=ResolutionStatus.UNSUPPORTED,
                ticker=primary_ticker,
                entities=tickers,
                fiscal_year=year_matches[0] if year_matches else None,
                statement_scope=scope,
                reason="Tăng trưởng của chỉ tiêu khác doanh thu chưa được hỗ trợ.",
                actionable_guidance="FinRAG MVP hiện chỉ hỗ trợ Tăng trưởng doanh thu thuần.",
                raw_query=text,
            )

    # Priority 1: Growth
    if is_growth_query:
        resolved_metric = reg.canonicalize_name("revenue_growth")
        resolved_op = "yoy_growth"
        if "doanh thu" not in text_lower:
            assumptions.append("Hiểu 'tăng trưởng' là tăng trưởng doanh thu theo quy ước hệ thống.")

    # Priority 2: Ratios
    elif "biên lợi nhuận" in text_lower or "net margin" in text_lower or "tỷ suất lợi nhuận ròng" in text_lower or "sau thuế trên doanh thu" in text_lower:
        resolved_metric = reg.canonicalize_name("net_margin")
        resolved_op = "ratio"

    elif re.search(r"\broa\b", text_lower) or "sau thuế trên tổng tài sản" in text_lower or ("tổng tài sản" in text_lower and ("sinh lời" in text_lower or "tỷ suất" in text_lower)):
        resolved_metric = reg.canonicalize_name("roa")
        resolved_op = "ratio"

    elif re.search(r"\broe\b", text_lower) or "sau thuế trên vốn chủ sở hữu" in text_lower or ("vốn chủ sở hữu" in text_lower and ("sinh lời" in text_lower or "tỷ suất" in text_lower)):
        resolved_metric = reg.canonicalize_name("roe")
        resolved_op = "ratio"

    # Priority 3: Absolute metrics
    elif "doanh thu thuần" in text_lower or "dtt" in text_lower:
        resolved_metric = reg.canonicalize_name("net_revenue")
        resolved_op = "identity"

    elif "doanh thu" in text_lower:
        resolved_metric = reg.canonicalize_name("net_revenue")
        resolved_op = "identity"
        assumptions.append("Hiểu 'doanh thu' là doanh thu thuần theo quy ước hệ thống.")

    elif (
        "lợi nhuận sau thuế" in text_lower
        or "lnst" in text_lower
        or "lãi sau thuế" in text_lower
        or "lợi nhuận kế toán sau thuế" in text_lower
    ):
        resolved_metric = reg.canonicalize_name("net_income")
        resolved_op = "identity"

    elif "lợi nhuận" in text_lower:
        resolved_metric = reg.canonicalize_name("net_income")
        resolved_op = "identity"
        assumptions.append("Hiểu 'lợi nhuận' là lợi nhuận sau thuế theo quy ước hệ thống.")

    elif TOTAL_ASSETS_PATTERN.search(text_lower):
        resolved_metric = reg.canonicalize_name("total_assets")
        resolved_op = "identity"

    elif "vốn chủ sở hữu" in text_lower or "vcsh" in text_lower:
        resolved_metric = reg.canonicalize_name("equity")
        resolved_op = "identity"

    # 6a. A base metric that is only one operand of the question must not be the answer.
    if resolved_op == "identity" and DERIVED_QUESTION_PATTERN.search(text_lower):
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            ticker=primary_ticker,
            entities=tickers,
            fiscal_year=year_matches[0] if year_matches else None,
            statement_scope=scope,
            reason="Câu hỏi yêu cầu phép tính dẫn xuất hoặc số đầu kỳ của chỉ tiêu.",
            actionable_guidance=(
                "FinRAG hiện tại chỉ trả lời số cuối kỳ của từng chỉ tiêu, chưa hỗ trợ tỷ lệ, "
                "chênh lệch hoặc số đầu kỳ ngoài ROA, ROE và biên lợi nhuận ròng."
            ),
            raw_query=text,
        )

    # 6b. The question names another item whose name holds a base-metric word (K49).
    other_item = named_other_item(text_lower) if resolved_metric is not None else None
    if other_item is not None:
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            ticker=primary_ticker,
            entities=tickers,
            fiscal_year=year_matches[0] if year_matches else None,
            statement_scope=scope,
            reason=f"Câu hỏi nêu khoản mục '{other_item}', không phải một chỉ tiêu cơ bản của FinRAG MVP.",
            actionable_guidance=(
                f"Khoản mục '{other_item}' khác với Doanh thu thuần, Lợi nhuận sau thuế, Tổng tài sản "
                "và Vốn chủ sở hữu, nên không được trả lời bằng các chỉ tiêu này."
            ),
            raw_query=text,
        )

    if resolved_metric is None:
        return ResolutionResult(
            status=ResolutionStatus.UNSUPPORTED,
            ticker=primary_ticker,
            entities=tickers,
            fiscal_year=year_matches[0] if year_matches else None,
            statement_scope=scope,
            reason=f"Could not identify supported financial metric in query: '{text}'",
            actionable_guidance=(
                "Chỉ tiêu tài chính chưa được hỗ trợ hoặc không nhận diện được. "
                "FinRAG MVP hỗ trợ: Doanh thu thuần, Lợi nhuận sau thuế, Tổng tài sản, "
                "Vốn chủ sở hữu, Biên lợi nhuận ròng, ROA, ROE, Tăng trưởng doanh thu."
            ),
            raw_query=text,
        )

    # 7. Year validation for resolved metric
    if resolved_op in {"yoy_growth", "percentage_change"}:
        if len(year_matches) > 2:
            return ResolutionResult(
                status=ResolutionStatus.NEEDS_CLARIFICATION,
                metric=resolved_metric,
                operation=resolved_op,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                assumptions=assumptions,
                reason=(
                    f"Phát hiện {len(year_matches)} năm trong câu hỏi ({year_matches}). "
                    f"FinRAG MVP chỉ hỗ trợ tính tăng trưởng giữa hai năm liên tiếp."
                ),
                actionable_guidance=(
                    "Vui lòng chỉ nêu hai năm tài chính cần tính tăng trưởng "
                    "(ví dụ: 'năm 2024 so với 2023')."
                ),
                raw_query=text,
            )
        elif len(year_matches) == 2:
            y_min, y_max = min(year_matches), max(year_matches)
            year_gap = y_max - y_min
            if year_gap == 0:
                return ResolutionResult(
                    status=ResolutionStatus.NEEDS_CLARIFICATION,
                    metric=resolved_metric,
                    operation=resolved_op,
                    ticker=primary_ticker,
                    entities=tickers,
                    statement_scope=scope,
                    assumptions=assumptions,
                    reason=f"Growth calculation requires two distinct years, but got identical years: {y_min}.",
                    actionable_guidance=(
                        "Vui lòng nêu rõ hai năm tài chính khác nhau cần tính tăng trưởng "
                        "(ví dụ: 'năm 2024 so với 2023')."
                    ),
                    raw_query=text,
                )
            if year_gap > 1:
                return ResolutionResult(
                    status=ResolutionStatus.UNSUPPORTED,
                    metric=resolved_metric,
                    operation=resolved_op,
                    ticker=primary_ticker,
                    entities=tickers,
                    statement_scope=scope,
                    assumptions=assumptions,
                    reason=(
                        f"Non-consecutive multi-year growth calculation between {y_min} and {y_max} "
                        f"(gap: {year_gap} years) is unsupported. FinRAG MVP only supports "
                        f"consecutive Year-over-Year (YoY) growth."
                    ),
                    actionable_guidance=(
                        f"FinRAG MVP hiện chỉ hỗ trợ tính tăng trưởng liên tiếp theo từng năm (YoY, "
                        f"ví dụ: 'năm 2024 so với 2023' hoặc 'năm 2024'). Tăng trưởng nhiều năm "
                        f"không liên tiếp ({y_min} - {y_max}) chưa được hỗ trợ."
                    ),
                    raw_query=text,
                )
            years = [y_min, y_max]
            fiscal_year = y_max
        elif len(year_matches) == 1:
            curr_y = year_matches[0]
            years = [curr_y - 1, curr_y]
            fiscal_year = curr_y
        else:
            return ResolutionResult(
                status=ResolutionStatus.NEEDS_CLARIFICATION,
                metric=resolved_metric,
                operation=resolved_op,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                assumptions=assumptions,
                reason=f"Growth calculation requires at least one fiscal year in query: '{text}'",
                actionable_guidance=(
                    "FinRAG chưa xác định được năm tài chính cần tra cứu. "
                    "Vui lòng nêu rõ năm (ví dụ: 'năm 2024' hoặc '2023 2024')."
                ),
                raw_query=text,
            )
    else:
        if not year_matches:
            return ResolutionResult(
                status=ResolutionStatus.NEEDS_CLARIFICATION,
                metric=resolved_metric,
                operation=resolved_op,
                ticker=primary_ticker,
                entities=tickers,
                statement_scope=scope,
                assumptions=assumptions,
                reason=f"No fiscal year found in query: '{text}'",
                actionable_guidance=(
                    "FinRAG chưa xác định được năm tài chính cần tra cứu. "
                    "Vui lòng nêu rõ năm (ví dụ: 'năm 2024' hoặc '2023 2024')."
                ),
                raw_query=text,
            )
        fiscal_year = year_matches[0]
        years = None

    return ResolutionResult(
        status=ResolutionStatus.RESOLVED,
        metric=resolved_metric,
        operation=resolved_op,
        ticker=primary_ticker,
        entities=tickers,
        fiscal_year=fiscal_year,
        years=years,
        statement_scope=scope,
        assumptions=assumptions,
        raw_query=text,
    )
