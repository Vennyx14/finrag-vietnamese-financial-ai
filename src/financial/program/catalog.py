"""Catalog of statement lines the program layer can read.

Line codes follow Circular 200. Each entry names the words a label must contain,
because tables of other statements reuse the same codes.
"""

from typing import Dict, List, NamedTuple, Optional, Tuple

from src.financial.metrics import MetricDefinition, MetricRegistry, _DEFAULT_METRICS
from src.financial.program.bank import bank_display_name, is_bank_balance_sheet_item, is_bank_item

BALANCE_SHEET = "balance_sheet"
INCOME_STATEMENT = "income_statement"
CASH_FLOW = "cash_flow"


class LineItem(NamedTuple):
    name: str
    vietnamese_name: str
    line_code: str
    statement: str
    label_words: Tuple[str, ...]
    phrases: Tuple[str, ...]


LINE_ITEMS: List[LineItem] = [
    LineItem("gross_revenue", "Doanh thu bán hàng và cung cấp dịch vụ", "01", INCOME_STATEMENT, ("doanh thu",), ("doanh thu bán hàng và cung cấp dịch vụ",)),
    LineItem("revenue_deductions", "Các khoản giảm trừ doanh thu", "02", INCOME_STATEMENT, ("giảm trừ",), ("các khoản giảm trừ doanh thu", "giảm trừ doanh thu")),
    LineItem("cost_of_goods_sold", "Giá vốn hàng bán", "11", INCOME_STATEMENT, ("giá vốn",), ("giá vốn hàng bán", "giá vốn")),
    LineItem("gross_profit", "Lợi nhuận gộp", "20", INCOME_STATEMENT, ("gộp",), ("lợi nhuận gộp về bán hàng và cung cấp dịch vụ", "lợi nhuận gộp", "lãi gộp")),
    LineItem("financial_income", "Doanh thu hoạt động tài chính", "21", INCOME_STATEMENT, ("tài chính",), ("doanh thu hoạt động tài chính", "doanh thu tài chính")),
    LineItem("financial_expense", "Chi phí tài chính", "22", INCOME_STATEMENT, ("tài chính",), ("chi phí tài chính",)),
    LineItem("interest_expense", "Chi phí lãi vay", "23", INCOME_STATEMENT, ("lãi vay",), ("chi phí lãi vay",)),
    LineItem("selling_expense", "Chi phí bán hàng", "25", INCOME_STATEMENT, ("bán hàng",), ("chi phí bán hàng",)),
    LineItem("admin_expense", "Chi phí quản lý doanh nghiệp", "26", INCOME_STATEMENT, ("quản lý",), ("chi phí quản lý doanh nghiệp",)),
    LineItem("operating_profit", "Lợi nhuận thuần từ hoạt động kinh doanh", "30", INCOME_STATEMENT, ("hoạt động kinh doanh",), ("lợi nhuận thuần từ hoạt động kinh doanh",)),
    LineItem("other_income", "Thu nhập khác", "31", INCOME_STATEMENT, ("khác",), ("thu nhập khác",)),
    LineItem("other_expense", "Chi phí khác", "32", INCOME_STATEMENT, ("khác",), ("chi phí khác",)),
    LineItem("other_profit", "Lợi nhuận khác", "40", INCOME_STATEMENT, ("khác",), ("lợi nhuận khác", "thu nhập thuần từ hoạt động khác", "thu nhập khác thuần", "lợi nhuận khác thuần")),
    LineItem("profit_before_tax", "Tổng lợi nhuận kế toán trước thuế", "50", INCOME_STATEMENT, ("trước thuế",), ("tổng lợi nhuận kế toán trước thuế", "lợi nhuận kế toán trước thuế", "lợi nhuận trước thuế", "lntt")),
    LineItem("current_tax", "Chi phí thuế TNDN hiện hành", "51", INCOME_STATEMENT, ("hiện hành",), ("chi phí thuế tndn hiện hành", "chi phí thuế thu nhập doanh nghiệp hiện hành", "chi phí thuế thu nhập hiện hành", "chi phí thuế hiện hành")),
    LineItem("basic_eps", "Lãi cơ bản trên cổ phiếu", "70", INCOME_STATEMENT, ("cổ phiếu",), ("lãi cơ bản trên cổ phiếu", "lãi cơ bản trên mỗi cổ phiếu")),
    LineItem("current_assets", "Tài sản ngắn hạn", "100", BALANCE_SHEET, ("ngắn hạn",), ("tổng tài sản ngắn hạn", "tài sản ngắn hạn")),
    LineItem("cash_and_equivalents", "Tiền và các khoản tương đương tiền", "110", BALANCE_SHEET, ("tiền",), ("tiền và các khoản tương đương tiền", "tiền và tương đương tiền")),
    LineItem("short_term_receivables", "Các khoản phải thu ngắn hạn", "130", BALANCE_SHEET, ("phải thu",), ("các khoản phải thu ngắn hạn",)),
    LineItem("trade_receivables", "Phải thu ngắn hạn của khách hàng", "131", BALANCE_SHEET, ("khách hàng",), ("phải thu ngắn hạn của khách hàng", "phải thu khách hàng ngắn hạn")),
    LineItem("supplier_prepayments", "Trả trước cho người bán ngắn hạn", "132", BALANCE_SHEET, ("trả trước",), ("trả trước cho người bán ngắn hạn", "tiền trả trước cho người bán ngắn hạn")),
    LineItem("inventories", "Hàng tồn kho", "140", BALANCE_SHEET, ("tồn kho",), ("hàng tồn kho",)),
    LineItem("non_current_assets", "Tài sản dài hạn", "200", BALANCE_SHEET, ("dài hạn",), ("tổng tài sản dài hạn", "tài sản dài hạn")),
    LineItem("fixed_assets", "Tài sản cố định", "220", BALANCE_SHEET, ("cố định",), ("tài sản cố định",)),
    LineItem("tangible_fixed_assets", "Tài sản cố định hữu hình", "221", BALANCE_SHEET, ("hữu hình",), ("tài sản cố định hữu hình", "tscđ hữu hình")),
    LineItem("intangible_fixed_assets", "Tài sản cố định vô hình", "227", BALANCE_SHEET, ("vô hình",), ("tài sản cố định vô hình",)),
    LineItem("total_liabilities", "Nợ phải trả", "300", BALANCE_SHEET, ("phải trả",), ("tổng nợ phải trả", "nợ phải trả")),
    LineItem("current_liabilities", "Nợ ngắn hạn", "310", BALANCE_SHEET, ("ngắn hạn",), ("nợ ngắn hạn",)),
    LineItem("trade_payables", "Phải trả người bán ngắn hạn", "311", BALANCE_SHEET, ("người bán",), ("phải trả người bán ngắn hạn",)),
    LineItem("customer_advances", "Người mua trả tiền trước ngắn hạn", "312", BALANCE_SHEET, ("người mua",), ("người mua trả tiền trước ngắn hạn",)),
    LineItem("unearned_revenue_short", "Doanh thu chưa thực hiện ngắn hạn", "318", BALANCE_SHEET, ("chưa thực hiện",), ("doanh thu chưa thực hiện ngắn hạn",)),
    LineItem("short_term_borrowings", "Vay và nợ thuê tài chính ngắn hạn", "320", BALANCE_SHEET, ("vay",), ("vay và nợ thuê tài chính ngắn hạn", "vay ngắn hạn")),
    LineItem("unearned_revenue_long", "Doanh thu chưa thực hiện dài hạn", "336", BALANCE_SHEET, ("chưa thực hiện",), ("doanh thu chưa thực hiện dài hạn",)),
    LineItem("non_current_liabilities", "Nợ dài hạn", "330", BALANCE_SHEET, ("dài hạn",), ("nợ dài hạn",)),
    LineItem("long_term_borrowings", "Vay và nợ thuê tài chính dài hạn", "338", BALANCE_SHEET, ("vay",), ("vay và nợ thuê tài chính dài hạn", "vay dài hạn")),
    LineItem("contributed_capital", "Vốn góp của chủ sở hữu", "411", BALANCE_SHEET, ("vốn",), ("vốn góp của chủ sở hữu", "vốn cổ phần")),
    LineItem("retained_earnings", "Lợi nhuận sau thuế chưa phân phối", "421", BALANCE_SHEET, ("chưa phân phối",), ("lợi nhuận sau thuế chưa phân phối", "lợi nhuận chưa phân phối")),
    LineItem("non_controlling_interests", "Lợi ích cổ đông không kiểm soát", "429", BALANCE_SHEET, ("không kiểm soát",), ("lợi ích cổ đông không kiểm soát",)),
    # Plan step P4.3 (owner approval 2026-11-14). Label words also keep out the rows that
    # older templates print under the same codes (for example 322 "Thuế và các khoản phải
    # nộp Nhà nước", 230 "Chi phí xây dựng cơ bản dở dang", 252 "Chi phí trả trước dài hạn").
    LineItem("other_short_term_receivables", "Phải thu ngắn hạn khác", "136", BALANCE_SHEET, ("phải thu", "khác"), ("các khoản phải thu ngắn hạn khác", "các khoản phải thu khác ngắn hạn", "phải thu ngắn hạn khác", "phải thu khác ngắn hạn")),
    LineItem("prepaid_expenses_short", "Chi phí trả trước ngắn hạn", "151", BALANCE_SHEET, ("trả trước",), ("chi phí trả trước ngắn hạn",)),
    LineItem("long_term_prepayments_to_suppliers", "Trả trước cho người bán dài hạn", "212", BALANCE_SHEET, ("người bán",), ("trả trước cho người bán dài hạn", "tiền trả trước cho người bán dài hạn")),
    # Line 230 is the net book value; its cost (231) and accumulated depreciation (232) are not in the catalog.
    LineItem("investment_property", "Bất động sản đầu tư", "230", BALANCE_SHEET, ("động sản",), ("bất động sản đầu tư",)),
    LineItem("construction_in_progress", "Chi phí xây dựng cơ bản dở dang", "242", BALANCE_SHEET, ("xây dựng",), ("chi phí xây dựng cơ bản đang dở dang", "chi phí xây dựng cơ bản dở dang", "xây dựng cơ bản đang dở dang", "xây dựng cơ bản dở dang")),
    LineItem("long_term_financial_investments", "Đầu tư tài chính dài hạn", "250", BALANCE_SHEET, ("tài chính",), ("các khoản đầu tư tài chính dài hạn", "đầu tư tài chính dài hạn")),
    LineItem("investment_in_subsidiaries", "Đầu tư vào công ty con", "251", BALANCE_SHEET, ("công ty con",), ("đầu tư vào các công ty con", "đầu tư vào công ty con")),
    LineItem("investments_in_associates", "Đầu tư vào công ty liên doanh, liên kết", "252", BALANCE_SHEET, ("liên",), ("đầu tư vào các công ty liên doanh, liên kết", "đầu tư vào công ty liên doanh, liên kết", "đầu tư vào công ty liên doanh và liên kết", "đầu tư vào công ty liên doanh liên kết", "đầu tư liên doanh, liên kết")),
    # The same line read through the "đầu tư vào công ty liên kết" alias: only a label that
    # names associates qualifies, so a line holding joint ventures only ("Đầu tư vào công ty
    # liên doanh") is not read for associates. No phrase of its own.
    LineItem("investments_in_associates_labelled", "Đầu tư vào công ty liên doanh, liên kết", "252", BALANCE_SHEET, ("liên kết",), ()),
    LineItem("prepaid_expenses_long", "Chi phí trả trước dài hạn", "261", BALANCE_SHEET, ("trả trước",), ("chi phí trả trước dài hạn",)),
    LineItem("deferred_tax_assets", "Tài sản thuế thu nhập hoãn lại", "262", BALANCE_SHEET, ("hoãn lại",), ("tài sản thuế thu nhập doanh nghiệp hoãn lại", "tài sản thuế thu nhập hoãn lại", "tài sản thuế hoãn lại")),
    LineItem("goodwill", "Lợi thế thương mại", "269", BALANCE_SHEET, ("thương mại",), ("lợi thế thương mại",)),
    # Line 313 is the total; the corporate income tax payable inside it is a note figure.
    LineItem("taxes_payable_to_state", "Thuế và các khoản phải nộp Nhà nước", "313", BALANCE_SHEET, ("nhà nước",), ("thuế và các khoản phải nộp ngân sách nhà nước", "thuế và các khoản khác phải nộp nhà nước", "thuế và các khoản phải nộp nhà nước", "thuế phải nộp ngân sách nhà nước", "thuế phải nộp nhà nước")),
    LineItem("bonus_welfare_fund", "Quỹ khen thưởng, phúc lợi", "322", BALANCE_SHEET, ("khen thưởng",), ("quỹ khen thưởng, phúc lợi", "quỹ khen thưởng và phúc lợi", "quỹ khen thưởng phúc lợi")),
    LineItem("total_liabilities_and_equity", "Tổng cộng nguồn vốn", "440", BALANCE_SHEET, ("nguồn vốn",), ("tổng cộng nguồn vốn", "tổng nguồn vốn")),
    LineItem("operating_cash_flow", "Lưu chuyển tiền thuần từ hoạt động kinh doanh", "20", CASH_FLOW, ("lưu chuyển",), ("lưu chuyển tiền thuần từ hoạt động kinh doanh",)),
    LineItem("investing_cash_flow", "Lưu chuyển tiền thuần từ hoạt động đầu tư", "30", CASH_FLOW, ("lưu chuyển",), ("lưu chuyển tiền thuần từ hoạt động đầu tư",)),
    LineItem("financing_cash_flow", "Lưu chuyển tiền thuần từ hoạt động tài chính", "40", CASH_FLOW, ("lưu chuyển",), ("lưu chuyển tiền thuần từ hoạt động tài chính",)),
]

# Phrases for the eight base metrics, which already live in the default registry.
BASE_PHRASES: Dict[str, Tuple[str, ...]] = {
    "net_revenue": ("doanh thu thuần về bán hàng và cung cấp dịch vụ", "doanh thu thuần"),
    "net_income": ("lợi nhuận sau thuế thu nhập doanh nghiệp", "lợi nhuận kế toán sau thuế", "lợi nhuận thuần sau thuế", "lợi nhuận sau thuế", "lnst"),
    "total_assets": ("tổng cộng tài sản", "tổng tài sản"),
    "equity": ("tổng cộng vốn chủ sở hữu", "vốn chủ sở hữu", "vcsh"),
}

# Wordings read as a catalog line under an assumption that is shown to the user (owner
# decision 2026-11-11, K45): "lợi nhuận trên mỗi cổ phiếu", "EPS" and the like are basic EPS.
# Diluted EPS ("suy giảm", "pha loãng") is not covered: those words stay unexplained.
EPS_ALIAS_ASSUMPTION = "Hiểu là lãi cơ bản trên cổ phiếu (Mã số 70), không phải lãi suy giảm trên cổ phiếu."
ASSOCIATES_ALIAS_ASSUMPTION = (
    "Hiểu là dòng Đầu tư vào công ty liên doanh, liên kết (Mã số 252); "
    "dòng này gộp cả khoản đầu tư vào công ty liên doanh và công ty liên kết."
)
ITEM_ALIASES: List[Tuple[str, str, str]] = [
    (
        r"\b(?:lợi nhuận|lãi|thu nhập)(?: sau thuế)? trên (?:mỗi |một )?cổ phiếu(?: phổ thông)?(?: đang lưu hành)?(?: cơ bản)?(?!\w)",
        "basic_eps",
        EPS_ALIAS_ASSUMPTION,
    ),
    (r"\beps\b", "basic_eps", EPS_ALIAS_ASSUMPTION),
    # Owner decision 2026-11-14 (P4.3): "đầu tư vào công ty liên kết" is read as line 252,
    # which also holds joint ventures; the answer says so.
    (r"\bđầu tư vào (?:các )?công ty liên kết\b", "investments_in_associates_labelled", ASSOCIATES_ALIAS_ASSUMPTION),
]
# A bare profit word asked in đồng per share is basic EPS too; matched only after the catalog
# phrases, so "lợi nhuận sau thuế ... đồng/cổ phiếu" (an amount per share) is not.
# Catalog items measured per share: they may be averaged or compared, never added up.
PER_SHARE_ITEMS = frozenset({"basic_eps"})
PER_SHARE_UNIT = r"(?:(?:nghìn|ngàn)\s+)?(?:đồng|vnd|vnđ)?\s*/\s*(?:cổ phiếu|cp)\b"
BARE_PER_SHARE_ALIAS = (r"\b(?:lợi nhuận|lãi)\b", "basic_eps", EPS_ALIAS_ASSUMPTION)

# Companies with facts whose statements follow the securities-firm or insurer templates
# rather than Circular 200, so the line codes above do not mean the same lines (SSI line
# 21 is "Lỗ từ các tài sản tài chính FVTPL"). AGENTS.md section 1 puts these schemas out
# of scope. Banks read their own items (bank phase 2, src.financial.program.bank). The
# program layers (template planner and layer 3) do not plan for these companies (K46); the
# base path's eight metrics still can.
OTHER_TEMPLATE_TICKERS = frozenset({"SSI", "MBS", "FTS", "BVH"})

# Ratios computed from two lines at the end of one period.
DERIVED_ITEMS: Dict[str, Tuple[str, str, str]] = {
    "roe": ("ROE", "net_income", "equity"),
    "tỷ suất sinh lời trên vốn chủ sở hữu": ("ROE", "net_income", "equity"),
    "roa": ("ROA", "net_income", "total_assets"),
    "tỷ suất sinh lời trên tổng tài sản": ("ROA", "net_income", "total_assets"),
    "biên lợi nhuận ròng": ("Biên lợi nhuận ròng", "net_income", "net_revenue"),
    "biên lợi nhuận gộp": ("Biên lợi nhuận gộp", "gross_profit", "net_revenue"),
    # Plan step P4.5 (owner approval 2026-11-17).
    "tỷ suất lợi nhuận trước thuế": ("Tỷ suất lợi nhuận trước thuế", "profit_before_tax", "net_revenue"),
    "tỷ suất lợi nhuận trước thuế trên doanh thu thuần": (
        "Tỷ suất lợi nhuận trước thuế", "profit_before_tax", "net_revenue",
    ),
}
DERIVED_ASSUMPTION = "ROA và ROE dùng số cuối kỳ của tổng tài sản và vốn chủ sở hữu."
# A derived ratio with its own note shown in place of DERIVED_ASSUMPTION.
PRE_TAX_MARGIN_NOTE = (
    "Tỷ suất lợi nhuận trước thuế = Tổng lợi nhuận kế toán trước thuế (Mã số 50) ÷ "
    "Doanh thu thuần về bán hàng và cung cấp dịch vụ (Mã số 10)."
)
DERIVED_NOTES: Dict[str, str] = {
    "tỷ suất lợi nhuận trước thuế": PRE_TAX_MARGIN_NOTE,
    "tỷ suất lợi nhuận trước thuế trên doanh thu thuần": PRE_TAX_MARGIN_NOTE,
}

# Items that are the sum of two lines of one balance sheet.
COMPOSITE_ITEMS: Dict[str, Tuple[str, Tuple[str, str], str]] = {
    "doanh thu chưa thực hiện": (
        "Doanh thu chưa thực hiện",
        ("unearned_revenue_short", "unearned_revenue_long"),
        "Doanh thu chưa thực hiện gồm cả ngắn hạn và dài hạn.",
    ),
    # Plan step P4.5 (owner approval 2026-11-17). Both lines are read with their label word
    # "vay", so rows that older templates print under 320 or 338 (provisions, unearned revenue)
    # are not used; bonds and finance leases are included where the report puts them in these lines.
    "nợ vay": (
        "Nợ vay",
        ("short_term_borrowings", "long_term_borrowings"),
        "Nợ vay = Vay và nợ thuê tài chính ngắn hạn (Mã số 320) + Vay và nợ thuê tài chính dài hạn "
        "(Mã số 338), theo số trình bày trên bảng cân đối kế toán.",
    ),
}

# Items that are one line minus another line of one income statement (P4.5): the key is an
# ASCII ID, then the display name, the two lines (first minus second), the note shown to the
# user, and the phrases that name the item.
DIFFERENCE_ITEMS: Dict[str, Tuple[str, Tuple[str, str], str, Tuple[str, ...]]] = {
    "net_financial_profit": (
        "Lợi nhuận thuần từ hoạt động tài chính",
        ("financial_income", "financial_expense"),
        "Lợi nhuận thuần từ hoạt động tài chính = Doanh thu hoạt động tài chính (Mã số 21) − "
        "Chi phí tài chính (Mã số 22). Mã số 22 lấy theo độ lớn; nếu chỉ cách giữ dấu âm ghi trên báo cáo "
        "mới khớp với Lợi nhuận thuần từ hoạt động kinh doanh (Mã số 30) của cùng bảng thì giữ dấu âm; "
        "nếu không cách nào khớp, hệ thống không trả lời.",
        tuple(
            f"{profit} {net}{link} hoạt động tài chính"
            for profit in ("lợi nhuận", "lãi")
            for net in ("thuần", "ròng")
            for link in (" từ", "")
        ),
    ),
}

# Lines added in plan step P4.3 are not offered to the layer-3 LLM planner yet: its prompt
# lists PLAN_ITEMS, so offering them would change the prompt, and every reply measured so far
# was given to the current prompt. The layer-3 gate keeps questions that name them away from
# the LLM (grounding.gate_reason).
LAYER3_EXCLUDED_ITEMS = frozenset({
    "other_short_term_receivables", "prepaid_expenses_short", "long_term_prepayments_to_suppliers",
    "investment_property", "construction_in_progress", "long_term_financial_investments",
    "investment_in_subsidiaries", "investments_in_associates", "investments_in_associates_labelled",
    "prepaid_expenses_long",
    "deferred_tax_assets", "goodwill", "taxes_payable_to_state", "bonus_welfare_fund",
    "total_liabilities_and_equity",
})

# IDs the layer-3 LLM planner may use, mapped to the catalog key the template planner
# builds programs from. Derived and composite items get ASCII IDs; their aliases in
# DERIVED_ITEMS (for example the long Vietnamese name of ROE) are the same item.
PLAN_ITEMS: Dict[str, str] = {
    **{item.name: item.name for item in LINE_ITEMS if item.name not in LAYER3_EXCLUDED_ITEMS},
    **{name: name for name in BASE_PHRASES},
    "roe": "roe",
    "roa": "roa",
    "net_margin": "biên lợi nhuận ròng",
    "gross_margin": "biên lợi nhuận gộp",
    "unearned_revenue": "doanh thu chưa thực hiện",
}


def canonical_item(key: str) -> str:
    """Return one key per item: an alias of a derived ratio maps to the first key with its formula."""
    if key in DERIVED_ITEMS:
        return next(name for name, formula in DERIVED_ITEMS.items() if formula == DERIVED_ITEMS[key])
    return key


def item_components(key: str) -> Tuple[str, ...]:
    """Return the catalog lines a derived or composite item is made of; () for a plain line."""
    if key in DERIVED_ITEMS:
        return DERIVED_ITEMS[key][1:]
    if key in COMPOSITE_ITEMS:
        return COMPOSITE_ITEMS[key][1]
    if key in DIFFERENCE_ITEMS:
        return DIFFERENCE_ITEMS[key][1]
    return ()


# Reports show these lines either as positive amounts or in parentheses.
EXPENSE_ITEMS = {
    "revenue_deductions", "cost_of_goods_sold", "financial_expense", "interest_expense",
    "selling_expense", "admin_expense", "other_expense", "current_tax",
}
EXPENSE_ASSUMPTION = "Chi phí được lấy theo độ lớn, vì báo cáo có thể ghi số âm hoặc số dương."


def _to_definition(item: LineItem) -> MetricDefinition:
    return MetricDefinition(
        name=item.name,
        vietnamese_name=item.vietnamese_name,
        description=f"{item.vietnamese_name} (Mã số {item.line_code})",
        metric_type="absolute",
        operation="identity",
        formula_display=item.name,
        output_unit="VND",
        expected_line_codes=[item.line_code],
        search_keywords=item.vietnamese_name,
        validation_keywords=list(item.label_words),
        prefer_closing_balance=item.statement == BALANCE_SHEET,
        statement_type=None,
    )


def build_extended_registry() -> MetricRegistry:
    """Return a registry with the eight base metrics plus every catalog line."""
    registry = MetricRegistry(metrics=dict(_DEFAULT_METRICS))
    for item in LINE_ITEMS:
        registry.register(_to_definition(item))
    return registry


def phrase_table() -> List[Tuple[str, str]]:
    """Return (phrase, name) pairs, longest first so specific phrases win."""
    pairs = [(phrase, item.name) for item in LINE_ITEMS for phrase in item.phrases]
    pairs += [(phrase, name) for name, phrases in BASE_PHRASES.items() for phrase in phrases]
    pairs += [(phrase, phrase) for phrase in DERIVED_ITEMS]
    pairs += [(phrase, phrase) for phrase in COMPOSITE_ITEMS]
    pairs += [(phrase, name) for name, item in DIFFERENCE_ITEMS.items() for phrase in item[3]]
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def is_balance_sheet_item(name: str) -> bool:
    if name in ("total_assets", "equity") or name in COMPOSITE_ITEMS or is_bank_balance_sheet_item(name):
        return True
    return any(item.name == name and item.statement == BALANCE_SHEET for item in LINE_ITEMS)


def display_name(name: str, registry: Optional[MetricRegistry] = None) -> str:
    if is_bank_item(name):
        return bank_display_name(name)
    if name in DERIVED_ITEMS:
        return DERIVED_ITEMS[name][0]
    if name in COMPOSITE_ITEMS:
        return COMPOSITE_ITEMS[name][0]
    if name in DIFFERENCE_ITEMS:
        return DIFFERENCE_ITEMS[name][0]
    return (registry or build_extended_registry()).get(name).vietnamese_name
