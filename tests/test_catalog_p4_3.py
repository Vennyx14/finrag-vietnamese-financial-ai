"""Plan step P4.3: more balance-sheet lines in the program catalog, and new wordings of existing lines.

Owner decisions of 2026-11-14: the lines and wordings below; "đầu tư vào công ty liên kết" is
read as line 252 (joint ventures and associates) with a shown assumption; line 440 is its own
item; bare wordings that do not say short or long term stay refused. The new lines are not
offered to the layer-3 LLM planner in this step, so its prompt does not change.

Synthetic expected values are hand-chosen below. Real-data values were read from the raw OCR
page by the agent that wrote this step (not an independent check).
"""

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from scripts.make_mini_fixture import build_mini_facts
from src.application.models import ErrorCategory, ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.program.catalog import (
    ASSOCIATES_ALIAS_ASSUMPTION,
    LAYER3_EXCLUDED_ITEMS,
    LINE_ITEMS,
    PLAN_ITEMS,
    phrase_table,
)
from src.financial.program.grounding import gate_reason
from src.financial.program.llm_planner import SYSTEM_PROMPT
from src.financial.program.planner import plan_question
from src.financial.program import verifier as program_verifier
from src.financial.program.verifier import expected_line
from src.financial.resolution import LOOKALIKE_ITEM_NAMES, resolve_query

PARQUET_PATH = Path(__file__).resolve().parent.parent / "data" / "processed" / "financial_facts.parquet"

# SHA-256 of the layer-3 system prompt before P4.3 (commit e814a96). Every cached LLM reply
# was given to this prompt.
PROMPT_SHA256_BEFORE_P4_3 = "39cbf8c1b4a9624524b60c02d3cddf5c25607ca1fe7b6a2c86536358394f4fc5"

NEW_LINES = {
    "other_short_term_receivables": ("136", "Phải thu ngắn hạn khác"),
    "prepaid_expenses_short": ("151", "Chi phí trả trước ngắn hạn"),
    "long_term_prepayments_to_suppliers": ("212", "Trả trước cho người bán dài hạn"),
    "investment_property": ("230", "Bất động sản đầu tư"),
    "construction_in_progress": ("242", "Chi phí xây dựng cơ bản dở dang"),
    "long_term_financial_investments": ("250", "Đầu tư tài chính dài hạn"),
    "investment_in_subsidiaries": ("251", "Đầu tư vào công ty con"),
    "investments_in_associates": ("252", "Đầu tư vào công ty liên doanh, liên kết"),
    "prepaid_expenses_long": ("261", "Chi phí trả trước dài hạn"),
    "deferred_tax_assets": ("262", "Tài sản thuế thu nhập hoãn lại"),
    "goodwill": ("269", "Lợi thế thương mại"),
    "taxes_payable_to_state": ("313", "Thuế và các khoản phải nộp Nhà nước"),
    "bonus_welfare_fund": ("322", "Quỹ khen thưởng, phúc lợi"),
    "total_liabilities_and_equity": ("440", "Tổng cộng nguồn vốn"),
}


def lookup_items(question):
    program = plan_question(question)
    assert program is not None, question
    return [step.item for step in program.steps if step.op == "lookup"]


class TestCatalogLines:
    @pytest.mark.parametrize("name", sorted(NEW_LINES))
    def test_new_line_is_in_the_catalog_with_its_code(self, name):
        code, vietnamese = NEW_LINES[name]
        line = next(item for item in LINE_ITEMS if item.name == name)
        assert (line.line_code, line.vietnamese_name, line.statement) == (code, vietnamese, "balance_sheet")
        # The program verifier checks each fact against this code and these label words.
        assert expected_line(name) == ((code,), line.label_words)

    def test_label_words_appear_in_the_line_name(self):
        for item in LINE_ITEMS:
            assert all(word in item.vietnamese_name.lower() for word in item.label_words), item.name

    def test_no_phrase_names_two_items(self):
        phrases = [phrase for phrase, _ in phrase_table()]
        assert len(phrases) == len(set(phrases))

    def test_new_phrases_do_not_overlap_the_k49_lookalike_names(self):
        for item in LINE_ITEMS:
            if item.name in NEW_LINES:
                for phrase in item.phrases:
                    for name in LOOKALIKE_ITEM_NAMES:
                        assert name not in phrase and phrase not in name, (phrase, name)

    @pytest.mark.parametrize(
        "name, phrase",
        [(item.name, phrase) for item in LINE_ITEMS if item.name in NEW_LINES for phrase in item.phrases],
    )
    def test_each_phrase_alone_plans_its_own_line(self, name, phrase):
        assert lookup_items(f"{phrase} của ZQX cuối năm 2024 là bao nhiêu?") == [name]


class TestWordingsThatMustNotBeConfused:
    @pytest.mark.parametrize(
        "question, item",
        [
            ("Đầu tư tài chính dài hạn của ZQX cuối năm 2024", "long_term_financial_investments"),
            ("Chi phí trả trước ngắn hạn của ZQX cuối năm 2024", "prepaid_expenses_short"),
            ("Chi phí trả trước dài hạn của ZQX cuối năm 2024", "prepaid_expenses_long"),
            ("Trả trước cho người bán dài hạn của ZQX cuối năm 2024", "long_term_prepayments_to_suppliers"),
            ("Trả trước cho người bán ngắn hạn của ZQX cuối năm 2024", "supplier_prepayments"),
            ("Các khoản phải thu ngắn hạn khác của ZQX cuối năm 2024", "other_short_term_receivables"),
            ("Các khoản phải thu ngắn hạn của ZQX cuối năm 2024", "short_term_receivables"),
            ("Thuế và các khoản phải nộp Nhà nước của ZQX cuối năm 2024", "taxes_payable_to_state"),
            ("Tổng cộng nguồn vốn của ZQX cuối năm 2024", "total_liabilities_and_equity"),
            ("Tổng cộng tài sản của ZQX cuối năm 2024", "total_assets"),
            ("Thu nhập khác của ZQX năm 2024", "other_income"),
            ("Thu nhập khác thuần của ZQX năm 2024", "other_profit"),
            ("Thu nhập thuần từ hoạt động khác của ZQX năm 2024", "other_profit"),
            ("Lợi nhuận khác thuần của ZQX năm 2024", "other_profit"),
            ("Chi phí thuế thu nhập hiện hành của ZQX năm 2024", "current_tax"),
            ("Chi phí thuế hiện hành của ZQX năm 2024", "current_tax"),
            ("Vốn cổ phần của ZQX cuối năm 2024", "contributed_capital"),
            ("Lợi nhuận chưa phân phối của ZQX cuối năm 2024", "retained_earnings"),
            ("Lợi nhuận sau thuế chưa phân phối của ZQX cuối năm 2024", "retained_earnings"),
            ("Phải thu khách hàng ngắn hạn của ZQX cuối năm 2024", "trade_receivables"),
            ("Giá trị còn lại của TSCĐ hữu hình của ZQX cuối năm 2024", "tangible_fixed_assets"),
            ("Giá trị còn lại của bất động sản đầu tư của ZQX cuối năm 2024", "investment_property"),
            ("Đầu tư vào công ty liên doanh, liên kết của ZQX cuối năm 2024", "investments_in_associates"),
            # The alias reads line 252 only where its label names associates.
            ("Đầu tư vào các công ty liên kết của ZQX cuối năm 2024", "investments_in_associates_labelled"),
        ],
    )
    def test_reads_the_right_line(self, question, item):
        assert lookup_items(question) == [item]

    def test_two_new_lines_in_one_ratio(self):
        program = plan_question("Tỷ lệ đầu tư tài chính dài hạn trên tổng cộng nguồn vốn của ZQX cuối năm 2024")
        assert [step.item for step in program.steps if step.op == "lookup"] == [
            "long_term_financial_investments", "total_liabilities_and_equity",
        ]


class TestStillRefused:
    @pytest.mark.parametrize(
        "question",
        [
            # Investment property: only the net book value (230) is in the catalog.
            "Nguyên giá bất động sản đầu tư của ZQX cuối năm 2024",
            "Giá trị hao mòn lũy kế của bất động sản đầu tư của ZQX cuối năm 2024",
            "Chi phí khấu hao bất động sản đầu tư của ZQX năm 2024",
            # The corporate income tax payable is a note figure inside line 313.
            "Thuế TNDN phải nộp của ZQX cuối năm 2024",
            "Thuế thu nhập doanh nghiệp phải nộp của ZQX cuối năm 2024",
            "Thuế giá trị gia tăng phải nộp Nhà nước của ZQX cuối năm 2024",
            # No short or long term: ambiguous.
            "Chi phí trả trước của ZQX cuối năm 2024",
            "Vay và nợ thuê tài chính của ZQX cuối năm 2024",
            "Tiền của ZQX cuối năm 2024",
            "Người mua trả tiền trước của ZQX cuối năm 2024",
            "Trả trước cho người bán của ZQX cuối năm 2024",
            "Phải thu khác của ZQX cuối năm 2024",
            # Bare "vốn góp" and other capital lines are not "vốn cổ phần".
            "Vốn góp của ZQX cuối năm 2024",
            "Thặng dư vốn cổ phần của ZQX cuối năm 2024",
            "Vốn cổ phần đã phát hành của ZQX cuối năm 2024",
            # Derived, note or out-of-scope items. ("Lợi nhuận thuần từ hoạt động tài chính" was
            # here until P4.5, when the owner approved it as line 21 − line 22: test_wording_p4_5.py.)
            "Đầu tư tài chính ngắn hạn của ZQX cuối năm 2024",
            "Tổng nguồn vốn đầu tư xây dựng cơ bản của ZQX đầu năm 2024",
            "Đầu tư vào công ty liên doanh của ZQX cuối năm 2024",
            "Giá gốc khoản đầu tư vào công ty liên kết của ZQX cuối năm 2024",
            "Giá trị thuần đầu tư vào công ty con của ZQX cuối năm 2024",
            "Trích lập quỹ khen thưởng, phúc lợi của ZQX năm 2024",
            "Dự phòng phải thu ngắn hạn khó đòi của ZQX cuối năm 2024",
            "Chi phí thuế thu nhập doanh nghiệp hoãn lại của ZQX năm 2024",
            "Chi phí trả trước ngắn hạn khác của ZQX cuối năm 2024",
            "Chi phí thuê trả trước dài hạn của ZQX cuối năm 2024",
            "Khách hàng trả trước ngắn hạn của ZQX cuối năm 2024",
            "TSCĐ vô hình của ZQX cuối năm 2024",
        ],
    )
    def test_no_program_and_no_llm_call(self, question):
        assert plan_question(question) is None
        assert gate_reason(question) is not None


class TestLayer3IsUnchanged:
    def test_prompt_is_unchanged(self):
        assert hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest() == PROMPT_SHA256_BEFORE_P4_3

    def test_new_lines_are_not_offered_to_the_llm(self):
        assert LAYER3_EXCLUDED_ITEMS == set(NEW_LINES) | {"investments_in_associates_labelled"}
        assert not set(PLAN_ITEMS) & set(NEW_LINES)
        assert not set(PLAN_ITEMS.values()) & set(NEW_LINES)

    def test_question_naming_a_new_line_is_not_sent_to_the_llm(self):
        # Every word is explained for layer 3 ("ghi sổ" is one of its fillers), but the
        # template planner refuses; the LLM could not name the line in its plan.
        question = "Giá trị ghi sổ đầu tư vào công ty con của ZQX cuối năm 2024"
        assert plan_question(question) is None
        assert gate_reason(question) == "item_not_offered_to_llm"

    def test_new_wording_of_an_old_line_may_still_reach_the_llm(self):
        assert gate_reason("Giá trị ghi sổ vốn cổ phần của ZQX cuối năm 2024") is None


def _row(ticker, row, line_code, label, value, unit="VND", scope="consolidated", period_label="Số cuối năm", year=2024):
    doc = f"{ticker}_financial_statements_{year}_{scope}"
    table = f"{doc}_p9_t0"
    return {
        "fact_id": f"{table}_r{row}_c1",
        "document_id": doc,
        "ticker": ticker,
        "year": year,
        "statement_scope": scope,
        "page": 9,
        "table_id": table,
        "row_id": f"{table}_r{row}",
        "line_code": line_code,
        "original_label": label,
        "canonical_metric": None,
        "value": float(value),
        "unit": unit,
        "currency": "VND",
        "source_path": f"data/external/synthetic/{ticker}/{year}/{doc}/{doc}_extracted.txt",
        "period_label": period_label,
    }


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    extra = pd.DataFrame(
        [
            _row("ZQP", 0, "230", "III. Bất động sản đầu tư", 120_000_000_000),
            _row("ZQP", 1, "252", "2. Đầu tư vào công ty liên doanh, liên kết", 45_000, "triệu VND"),
            _row("ZQP", 2, "322", "9. Quỹ khen thưởng, phúc lợi", 7_000_000_000),
            _row("ZQP", 3, "440", "TỔNG CỘNG NGUỒN VỐN (440 = 300 + 400)", 900_000_000_000),
            _row("ZQP", 4, "251", "1. Đầu tư vào công ty con", 300_000_000_000, scope="separate"),
            # The same balance sheet: 440 = 270 = 300 + 400.
            _row("ZQP", 5, "270", "TỔNG CỘNG TÀI SẢN (270 = 100 + 200)", 900_000_000_000),
            _row("ZQP", 6, "300", "C. NỢ PHẢI TRẢ", 400_000_000_000),
            _row("ZQP", 7, "400", "D. VỐN CHỦ SỞ HỮU", 500_000_000_000),
            # ZQR 2024: line 440 misread as 280bn (the page says 880bn = 270 = 380bn + 500bn).
            _row("ZQR", 0, "440", "TỔNG CỘNG NGUỒN VỐN", 280_000_000_000),
            _row("ZQR", 1, "270", "TỔNG CỘNG TÀI SẢN", 880_000_000_000),
            _row("ZQR", 2, "300", "C. NỢ PHẢI TRẢ", 380_000_000_000),
            _row("ZQR", 3, "400", "D. VỐN CHỦ SỞ HỮU", 500_000_000_000),
            _row("ZQR", 4, "429", "8. Lợi ích cổ đông không kiểm soát", 50_000_000_000),
            # ZQR 2023 is consistent: 800bn = 300bn + 500bn.
            _row("ZQR", 0, "440", "TỔNG CỘNG NGUỒN VỐN", 800_000_000_000, year=2023),
            _row("ZQR", 1, "270", "TỔNG CỘNG TÀI SẢN", 800_000_000_000, year=2023),
            _row("ZQR", 2, "300", "C. NỢ PHẢI TRẢ", 300_000_000_000, year=2023),
            _row("ZQR", 3, "400", "D. VỐN CHỦ SỞ HỮU", 500_000_000_000, year=2023),
            # ZQS: line 440 with no other line of its balance sheet.
            _row("ZQS", 0, "440", "TỔNG CỘNG NGUỒN VỐN", 700_000_000_000),
            _row("ZQH", 0, "440", "TỔNG CỘNG NGUỒN VỐN (440 = 300 + 400 + 429)", 700_000_000_000),
            _row("ZQH", 1, "270", "TỔNG CỘNG TÀI SẢN", 700_000_000_000),
            _row("ZQH", 2, "300", "A. NỢ PHẢI TRẢ", 400_000_000_000),
            _row("ZQH", 3, "400", "B. VỐN CHỦ SỞ HỮU", 200_000_000_000),
            # ZQU, an older layout: minority interest (439) sits outside equity (400).
            _row("ZQU", 0, "440", "TỔNG CỘNG NGUỒN VỐN", 1_000_000_000_000),
            _row("ZQU", 1, "270", "TỔNG CỘNG TÀI SẢN", 1_000_000_000_000),
            _row("ZQU", 2, "300", "A. NỢ PHẢI TRẢ", 600_000_000_000),
            _row("ZQU", 3, "400", "B. VỐN CHỦ SỞ HỮU", 350_000_000_000),
            _row("ZQU", 4, "439", "C. LỢI ÍCH CỦA CỔ ĐÔNG THIỂU SỐ", 50_000_000_000),
            # ZQK, a 2015 transitional layout: minority interest coded 429 but printed outside 400.
            _row("ZQK", 0, "440", "TỔNG CỘNG NGUỒN VỐN (440 = 300 + 400)", 1_000_000_000_000),
            _row("ZQK", 1, "270", "TỔNG CỘNG TÀI SẢN", 1_000_000_000_000),
            _row("ZQK", 2, "300", "C - NỢ PHẢI TRẢ", 600_000_000_000),
            _row("ZQK", 3, "400", "D - VỐN CHỦ SỞ HỮU", 300_000_000_000),
            _row("ZQK", 4, "429", "E. LỢI ÍCH CỔ ĐÔNG KHÔNG KIỂM SOÁT", 100_000_000_000),
            # ZQM: 440 is 10 million VND off both identities (one digit), under the 1e-4 gap.
            _row("ZQM", 0, "440", "TỔNG CỘNG NGUỒN VỐN", 1_000_010_000_000),
            _row("ZQM", 1, "270", "TỔNG CỘNG TÀI SẢN", 1_000_000_000_000),
            _row("ZQM", 2, "300", "C. NỢ PHẢI TRẢ", 600_000_000_000),
            _row("ZQM", 3, "400", "D. VỐN CHỦ SỞ HỮU", 400_000_000_000),
            # ZQV: 440 = 300 + 400, but line 270 is misread (1,100bn for 1,000bn).
            _row("ZQV", 0, "440", "TỔNG CỘNG NGUỒN VỐN", 1_000_000_000_000),
            _row("ZQV", 1, "270", "TỔNG CỘNG TÀI SẢN", 1_100_000_000_000),
            _row("ZQV", 2, "300", "C. NỢ PHẢI TRẢ", 600_000_000_000),
            _row("ZQV", 3, "400", "D. VỐN CHỦ SỞ HỮU", 400_000_000_000),
            # An older template prints taxes payable under code 322 and investment
            # property's neighbour (construction in progress) under 230.
            _row("ZQO", 0, "322", "5. Thuế và các khoản phải nộp Nhà nước", 3_000_000_000),
            _row("ZQO", 1, "230", "4. Chi phí xây dựng cơ bản dở dang", 50_000_000_000),
            # Line 250 holding "other long-term assets" in another layout.
            _row("ZQO", 2, "250", "V. Tài sản dài hạn khác", 8_000_000_000),
            # Line 252 holding joint ventures only.
            _row("ZQO", 3, "252", "1. Đầu tư vào công ty liên doanh", 10_000_000_000),
            _row("ZQO", 4, "313", "Thuế và các khoản phải nộp Nhà nước", 12_000_000_000),
        ]
    )
    path = tmp_path_factory.mktemp("p4_3") / "facts.parquet"
    pd.concat([build_mini_facts(), extra], ignore_index=True).to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path)


def answered(response):
    return response.status in (ResponseStatus.SUCCESS, ResponseStatus.WARNING)


class TestThroughAsk:
    def test_tax_payable_allows_an_explicit_closing_balance_with_year_elsewhere(self, app):
        response = app.ask("Trong năm 2024, số dư cuối năm của thuế phải nộp Nhà nước của ZQO là bao nhiêu?")
        assert response.calculation.value == 12_000_000_000

    @pytest.mark.parametrize(
        "period, refused",
        [
            ("trong năm 2024", True),
            ("trong năm tài chính 2024", True),
            ("cuối năm 2024", False),
            ("tại ngày 31/12/2024", False),
            ("cuối năm 2024 trong năm 2024", False),
        ],
    )
    def test_tax_payable_refuses_flow_wording_but_reads_closing_balance(self, app, period, refused):
        response = app.ask(f"Số thuế phải nộp Nhà nước của ZQO {period} là bao nhiêu?")
        if refused:
            assert response.status == ResponseStatus.ERROR
            assert response.error_category == ErrorCategory.USER_INPUT_ERROR
        else:
            assert response.calculation.value == 12_000_000_000
            assert [fact.line_code for fact in response.evidence] == ["313"]

    def test_investment_property(self, app):
        response = app.ask("Bất động sản đầu tư của ZQP cuối năm 2024 là bao nhiêu tỷ đồng?")
        assert response.status == ResponseStatus.SUCCESS
        assert response.calculation.value == 120_000_000_000.0
        assert response.calculation.display_name == "Bất động sản đầu tư"
        assert [e.line_code for e in response.evidence] == ["230"]
        checks = {check.name: check.status for check in response.verification.checks}
        assert checks["program_fact_item_#0"] == "PASS"

    def test_associates_wording_is_read_as_line_252_with_a_shown_assumption(self, app):
        response = app.ask("Đầu tư vào công ty liên kết của ZQP cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == 45_000_000_000.0  # 45,000 million
        assert [e.line_code for e in response.evidence] == ["252"]
        assert ASSOCIATES_ALIAS_ASSUMPTION in response.resolution.assumptions

    def test_full_line_name_of_252_needs_no_assumption(self, app):
        response = app.ask("Đầu tư vào công ty liên doanh, liên kết của ZQP cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        assert ASSOCIATES_ALIAS_ASSUMPTION not in response.resolution.assumptions

    def test_total_liabilities_and_equity_cites_line_440(self, app):
        response = app.ask("Tổng nguồn vốn của ZQP cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        assert response.calculation.value == 900_000_000_000.0
        assert [e.line_code for e in response.evidence] == ["440"]

    def test_separate_scope_line(self, app):
        response = app.ask("Đầu tư vào công ty con của công ty mẹ ZQP cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        assert response.calculation.value == 300_000_000_000.0
        assert response.evidence[0].statement_scope == "separate"

    def test_consolidated_question_does_not_read_the_separate_report(self, app):
        response = app.ask("Đầu tư vào công ty con của ZQP cuối năm 2024 là bao nhiêu?")
        assert not answered(response)
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND

    @pytest.mark.parametrize(
        "question",
        [
            "Quỹ khen thưởng, phúc lợi của ZQO cuối năm 2024 là bao nhiêu?",
            "Bất động sản đầu tư của ZQO cuối năm 2024 là bao nhiêu?",
            "Đầu tư tài chính dài hạn của ZQO cuối năm 2024 là bao nhiêu?",
        ],
    )
    def test_other_template_row_under_the_same_code_is_not_used(self, app, question):
        response = app.ask(question)
        assert not answered(response)
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND


@pytest.fixture(scope="module")
def real_app():
    return FinRAGApplication()


@pytest.mark.requires_full_data
@pytest.mark.skipif(not PARQUET_PATH.exists(), reason="needs data/processed/financial_facts.parquet")
class TestRealData:
    """Values read from the raw OCR pages named in each case (the agent's reading)."""

    @pytest.mark.parametrize(
        "question, line_code, value",
        [
            # VRE 2024 separate report, balance sheet pages 8-9, "Số cuối năm", "Đơn vị: Triệu VND".
            # Cross-checks on the page: 250 = 251 + 253; 230 = 231 + 232; 440 = 300 + 400 = 270.
            ("Bất động sản đầu tư của công ty mẹ VRE cuối năm 2024", "230", 4_938_447_000_000),
            ("Chi phí xây dựng cơ bản dở dang của công ty mẹ VRE cuối năm 2024", "242", 23_965_000_000),
            ("Đầu tư tài chính dài hạn của công ty mẹ VRE cuối năm 2024", "250", 16_337_506_000_000),
            ("Đầu tư vào công ty con của công ty mẹ VRE cuối năm 2024", "251", 13_976_356_000_000),
            ("Chi phí trả trước dài hạn của công ty mẹ VRE cuối năm 2024", "261", 104_531_000_000),
            ("Tài sản thuế thu nhập hoãn lại của công ty mẹ VRE cuối năm 2024", "262", 22_355_000_000),
            ("Thuế và các khoản phải nộp Nhà nước của công ty mẹ VRE cuối năm 2024", "313", 217_670_000_000),
            ("Tổng cộng nguồn vốn của công ty mẹ VRE cuối năm 2024", "440", 37_456_960_000_000),
            # VNM 2025 consolidated p9 line 322, unit VND; note 20 (p51) closes at the same amount.
            ("Quỹ khen thưởng và phúc lợi của VNM cuối năm 2025", "322", 953_046_624_309),
            # NKG 2017 consolidated p7 line 242, column "2017 VND"; the 2018 report repeats it.
            ("Chi phí xây dựng cơ bản dở dang của NKG cuối năm 2017", "242", 132_823_233_933),
            # GAS 2019 separate p8 line 151, unit VND.
            ("Chi phí trả trước ngắn hạn của công ty mẹ GAS cuối năm 2019", "151", 50_699_483_380),
            # DXG 2024 consolidated p10 line 411 is labelled "Vốn cổ phần", unit VND.
            ("Vốn cổ phần của DXG cuối năm 2024", "411", 7_224_509_210_000),
        ],
    )
    def test_answers_from_the_catalog_line(self, real_app, question, line_code, value):
        response = real_app.ask(question)
        assert answered(response), response.error_message
        assert {e.line_code for e in response.evidence} == {line_code}
        if value is not None:
            assert response.calculation.value == value

    def test_associates_wording_on_real_data_carries_the_assumption(self, real_app):
        # SJG 2020 consolidated p11 line 252 "Đầu tư vào công ty liên doanh, liên kết", unit VND.
        response = real_app.ask("Đầu tư vào công ty liên kết của SJG cuối năm 2020 là bao nhiêu?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == 2_403_122_974_806
        assert {e.line_code for e in response.evidence} == {"252"}
        assert ASSOCIATES_ALIAS_ASSUMPTION in response.resolution.assumptions

    def test_cost_of_investment_property_stays_refused(self, real_app):
        response = real_app.ask("Nguyên giá bất động sản đầu tư của công ty mẹ VRE cuối năm 2024 là bao nhiêu?")
        assert not answered(response)


def check_status(response, prefix):
    return {check.name: check.status for check in response.verification.checks if check.name.startswith(prefix)}


class TestBalanceSubtotalIdentity:
    @pytest.mark.parametrize(
        "scope, item, missing_child, expected",
        [
            ("separate", "261", "269", "PASS"),
            ("separate", "262", "269", "PASS"),
            ("separate", "261", "262", "NOT_RUN"),
            ("consolidated", "261", "269", "NOT_RUN"),
            ("consolidated", "269", None, "PASS"),
            ("separate", "269", None, "NOT_RUN"),
        ],
    )
    def test_other_long_term_assets_uses_the_report_form(self, tmp_path, monkeypatch, scope, item, missing_child, expected):
        subtotal = 100 if scope == "separate" else 120
        entries = [
            ("260", "Tài sản dài hạn khác", subtotal),
            ("261", "Chi phí trả trước dài hạn", 75),
            ("262", "Tài sản thuế thu nhập hoãn lại", 15),
            ("263", "Thiết bị, vật tư, phụ tùng thay thế dài hạn", 0),
            ("268", "Tài sản dài hạn khác", 10),
            ("269", "Lợi thế thương mại", 20),
        ]
        rows = [
            _row("ZQI", index, code, label, value, scope=scope)
            for index, (code, label, value) in enumerate(entries)
            if code != missing_child
        ]
        doc = rows[0]["document_id"]
        report_dir = Path("data/external/ViFinQA/financial_statements")
        relative = report_dir / "ZQI" / "2024" / doc / f"{doc}_extracted.txt"
        source = tmp_path / relative
        source.parent.mkdir(parents=True)
        form = "B01-DN" if scope == "separate" else "B01-DN/HN"
        source.write_text(f"===== PAGE 9 =====\nMẫu số {form}, 200/2014/TT-BTC\n<table></table>", encoding="utf-8")
        for row in rows:
            row["source_path"] = relative.as_posix()
        monkeypatch.setattr(program_verifier, "_REPORT_ROOT", tmp_path / report_dir)
        parquet = tmp_path / "facts.parquet"
        pd.DataFrame(rows).to_parquet(parquet, index=False)

        label = next(label for code, label, _ in entries if code == item)
        scope_word = "riêng" if scope == "separate" else "hợp nhất"
        response = FinRAGApplication(parquet_path=parquet).ask(f"{label} của ZQI {scope_word} cuối năm 2024")
        assert check_status(response, "program_balance_identity_260") == {"program_balance_identity_260_#0": expected}
        if missing_child == "262" or (scope == "consolidated" and missing_child == "269"):
            assert response.status == ResponseStatus.WARNING
        if expected == "PASS":
            assert response.status == ResponseStatus.SUCCESS

    @pytest.mark.parametrize(
        "case, expected",
        [
            ("balanced", "PASS"),
            ("one_rounding_unit", "PASS"),
            ("larger_gap", "FAIL"),
            ("missing_child", "NOT_RUN"),
            ("other_column", "NOT_RUN"),
            ("other_period_header", "NOT_RUN"),
            ("other_layout", "NOT_RUN"),
        ],
    )
    def test_property_subtotal_uses_only_its_own_circular_200_column(self, tmp_path, monkeypatch, case, expected):
        rows = [
            _row("ZQI", 0, "230", "III. Bất động sản đầu tư", 1000, "triệu VND"),
            _row("ZQI", 1, "231", "1. Nguyên giá", 1200, "triệu VND"),
            _row("ZQI", 2, "232", "2. Giá trị hao mòn lũy kế", -200, "triệu VND"),
        ]
        if case == "one_rounding_unit":
            rows[0]["value"] += 1
        if case == "larger_gap":
            rows[0]["value"] += 2
        if case == "missing_child":
            rows.pop()
        if case == "other_column":
            rows[-1]["fact_id"] = rows[-1]["fact_id"].removesuffix("_c1") + "_c2"
        if case == "other_period_header":
            rows[-1]["period_label"] = "Tại ngày 31/12/2023"
        doc = rows[0]["document_id"]
        relative = Path("data/external/ViFinQA/financial_statements") / "ZQI" / "2024" / doc / f"{doc}_extracted.txt"
        source = tmp_path / relative
        source.parent.mkdir(parents=True)
        form = "B01a-DNN, 133/2016/TT-BTC" if case == "other_layout" else "B 01 – DN/HN, 200/2014/TT-BTC"
        source.write_text(f"===== PAGE 9 =====\nMẫu số {form}\n<table><tr><td>230</td></tr></table>", encoding="utf-8")
        for row in rows:
            row["source_path"] = relative.as_posix()
        monkeypatch.setattr(program_verifier, "_REPORT_ROOT", source.parents[3], raising=False)
        parquet = tmp_path / "facts.parquet"
        pd.DataFrame(rows).to_parquet(parquet, index=False)
        response = FinRAGApplication(parquet_path=parquet).ask("Bất động sản đầu tư của ZQI cuối năm 2024 là bao nhiêu?")
        assert check_status(response, "program_balance_identity_230") == {"program_balance_identity_230_#0": expected}
        if case == "larger_gap":
            assert response.status == ResponseStatus.REJECTED and not response.is_trusted
        if case in {"missing_child", "other_column", "other_period_header"}:
            assert response.status == ResponseStatus.WARNING
            assert any("Mã số 230" in warning for warning in response.verification.warnings)


@pytest.mark.requires_full_data
@pytest.mark.skipif(not PARQUET_PATH.exists(), reason="needs data/processed/financial_facts.parquet")
@pytest.mark.parametrize(
    "item, ticker, year, parent",
    [
        ("Bất động sản đầu tư", "DLG", 2015, "230"),
        ("Đầu tư tài chính dài hạn", "DNH", 2016, "250"),
    ],
)
def test_balance_subtotal_matches_printed_circular_200_rows(real_app, item, ticker, year, parent):
    doc = f"{ticker}_financial_statements_{year}_separate"
    statements = PARQUET_PATH.parents[1] / "external/ViFinQA/financial_statements"
    if not (statements / ticker / str(year) / doc / f"{doc}_extracted.txt").is_file():
        pytest.skip("needs the corresponding raw ViFinQA OCR report")
    response = real_app.ask(f"{item} của {ticker} riêng cuối năm {year} là bao nhiêu?")
    assert set(check_status(response, f"program_balance_identity_{parent}").values()) == {"PASS"}


class TestTotalResourcesIdentity:
    def test_missing_component_of_printed_formula_does_not_check_a_different_formula(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQH cuối năm 2024 là bao nhiêu?")
        assert check_status(response, "program_identity_440") == {
            "program_identity_440_300_400_#0": "NOT_RUN",
            "program_identity_440_270_#0": "PASS",
        }

    """Line 440 is checked against 270 and 300 + 400 of the same balance sheet (principle 23)."""

    def test_consistent_line_440_passes_both_identities(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQP cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        statuses = check_status(response, "program_identity_440")
        assert len(statuses) == 2 and set(statuses.values()) == {"PASS"}

    def test_misread_line_440_is_rejected(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQR cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.REJECTED
        assert set(check_status(response, "program_identity_440").values()) == {"FAIL"}

    @pytest.mark.parametrize(
        "ticker, formula",
        [("ZQR", "300 + 400"), ("ZQU", "300 + 400 + 439"), ("ZQK", "300 + 400 + 429")],
    )
    def test_check_names_the_formula_used_in_that_layout(self, app, ticker, formula):
        response = app.ask(f"Tổng cộng nguồn vốn của {ticker} cuối năm 2024 là bao nhiêu?")
        message = next(check.message for check in response.verification.checks if check.name.startswith("program_identity_440_300_400"))
        assert f"{formula} =" in message
        assert message.count("300 + 400") == 1

    def test_growth_over_a_misread_year_is_rejected(self, app):
        response = app.ask("Tăng trưởng tổng nguồn vốn của ZQR năm 2024 so với năm 2023")
        assert response.status == ResponseStatus.REJECTED
        statuses = check_status(response, "program_identity_440")
        assert "FAIL" in statuses.values() and "PASS" in statuses.values()

    def test_comparison_of_two_companies_checks_each_line_440(self, app):
        response = app.ask("Công ty nào có tổng nguồn vốn cao hơn năm 2024, ZQP hay ZQR?")
        assert response.status == ResponseStatus.REJECTED

    def test_older_layout_with_minority_interest_outside_equity_passes(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQU cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        assert set(check_status(response, "program_identity_440").values()) == {"PASS"}

    def test_transitional_layout_with_line_429_outside_equity_passes(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQK cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        assert set(check_status(response, "program_identity_440").values()) == {"PASS"}

    def test_one_identity_holding_turns_the_other_failure_into_a_warning(self, app):
        # 440 agrees with 300 + 400, printed apart from it; the misread is in line 270.
        response = app.ask("Tổng cộng nguồn vốn của ZQV cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == 1_000_000_000_000.0
        statuses = check_status(response, "program_identity_440")
        assert statuses == {"program_identity_440_300_400_#0": "PASS", "program_identity_440_270_#0": "WARNING"}

    def test_no_line_to_check_against_is_not_run_and_warns(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQS cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.WARNING
        assert set(check_status(response, "program_identity_440").values()) == {"NOT_RUN"}
        assert any("Mã số 440" in warning for warning in response.verification.warnings)

    def test_agreeing_references_reject_a_small_gap_beyond_report_rounding(self, app):
        response = app.ask("Tổng cộng nguồn vốn của ZQM cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.REJECTED
        assert set(check_status(response, "program_identity_440").values()) == {"FAIL"}


class TestAssociatesAliasNeedsAnAssociatesLabel:
    def test_missing_associates_label_explains_the_refusal_in_vietnamese(self, app):
        response = app.ask("Đầu tư vào công ty liên kết của ZQO cuối năm 2024 là bao nhiêu?")
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND
        assert "Mã số 252" in response.error_message
        assert "liên kết" in response.error_message
        assert "investments_in_associates_labelled" not in response.error_message

    def test_alias_is_refused_for_a_joint_ventures_only_line(self, app):
        response = app.ask("Đầu tư vào công ty liên kết của ZQO cuối năm 2024 là bao nhiêu?")
        assert not answered(response)
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND

    def test_full_line_name_still_reads_the_joint_ventures_only_line(self, app):
        response = app.ask("Đầu tư vào công ty liên doanh, liên kết của ZQO cuối năm 2024 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS
        assert response.calculation.value == 10_000_000_000.0


@pytest.mark.requires_full_data
@pytest.mark.skipif(not PARQUET_PATH.exists(), reason="needs data/processed/financial_facts.parquet")
class TestRealDataIdentities:
    @pytest.mark.parametrize(
        "question",
        [
            # GEX 2016 consolidated p8: OCR reads 440 as 2.785.145.866.086; line 270 on p7 is 8.785.145.866.086.
            "Tổng cộng nguồn vốn của GEX cuối năm 2016 là bao nhiêu?",
            "Tăng trưởng tổng nguồn vốn của GEX năm 2017 so với năm 2016",
            # GAS 2015 consolidated p9: line 440 equals neither 300 + 400 nor 270.
            "Tổng cộng nguồn vốn của GAS cuối năm 2015 là bao nhiêu?",
            # DXG 2018 consolidated p8: 440 read as 1.372.814.746.541; 300 + 400 = 13.728.714.740.541.
            "Tổng cộng nguồn vốn của DXG cuối năm 2018 là bao nhiêu?",
        ],
    )
    def test_misread_line_440_is_rejected(self, real_app, question):
        assert real_app.ask(question).status == ResponseStatus.REJECTED

    @pytest.mark.parametrize(
        "question",
        [
            "Tổng cộng nguồn vốn của công ty mẹ VRE cuối năm 2024 là bao nhiêu?",
            "Tổng cộng nguồn vốn của VNM cuối năm 2025 là bao nhiêu?",
        ],
    )
    def test_consistent_line_440_passes(self, real_app, question):
        response = real_app.ask(question)
        assert answered(response)
        assert set(check_status(response, "program_identity_440").values()) == {"PASS"}

    def test_one_digit_misread_of_line_440_is_rejected(self, real_app):
        # GAS 2018 consolidated p8: 440 = 62.614.410.245.293; 270 = 300 + 400 = 62.614.420.245.293.
        # Owner decision 2026-11-18 (K52c): a gap beyond report rounding is rejected, however small.
        response = real_app.ask("Tổng cộng nguồn vốn của GAS cuối năm 2018 là bao nhiêu?")
        assert response.status == ResponseStatus.REJECTED
        assert set(check_status(response, "program_identity_440").values()) == {"FAIL"}

    def test_minority_interest_outside_equity_in_2015_layout(self, real_app):
        # FIT 2015 consolidated p6: 440 = 300 + 400 + 429 ("E. LỢI ÍCH CỔ ĐÔNG KHÔNG KIỂM SOÁT") = 270.
        response = real_app.ask("Tổng cộng nguồn vốn của FIT cuối năm 2015 là bao nhiêu?")
        assert answered(response)
        assert set(check_status(response, "program_identity_440").values()) == {"PASS"}

    def test_associates_alias_refused_for_mwg_joint_ventures_line(self, real_app):
        # MWG 2022 consolidated p7 line 252 is labelled "Đầu tư vào công ty liên doanh".
        assert not answered(real_app.ask("Đầu tư vào công ty liên kết của MWG cuối năm 2022 là bao nhiêu?"))
        assert answered(real_app.ask("Đầu tư vào công ty liên doanh, liên kết của MWG cuối năm 2022 là bao nhiêu?"))
