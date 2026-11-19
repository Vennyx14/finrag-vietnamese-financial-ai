"""Plan step P4.5: wording robustness, three derived metrics and growth over a range of years.

Owner decisions of 2026-11-15:
- F1: filler words that do not change the item are ignored; "ngàn đồng", "VNĐ" and "tỉ" are
  read as units and as "tỷ"; "hiệu" and "A trừ đi B" give A − B in the order of the question.
  Words that narrow or change the item still make the question refuse.
- E: "nợ vay" = lines 320 + 338; "lợi nhuận thuần hoạt động tài chính" = line 21 − line 22;
  "tỷ suất lợi nhuận trước thuế" = line 50 ÷ net revenue. Each carries a shown note. They are
  not offered to the layer-3 LLM planner, whose prompt does not change.
- A1: growth or difference "từ năm A đến năm B" uses the two endpoints, with the shown
  assumption that it is for the whole period, not an average per year.
- Still refused: "người mua/khách hàng trả trước" and "chi phí trả trước" without short or
  long term, "chi phí thuế TNDN" without "hiện hành", bare "vốn góp" and "vốn cổ phần đã phát hành".

Synthetic expected values are hand-chosen below. Real-data values were read from the raw OCR
page by the agent that wrote this step (not an independent check).
"""

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from scripts.make_mini_fixture import build_mini_facts
from src.application.models import ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.program.catalog import PLAN_ITEMS
from src.financial.program.grounding import _LLM_ITEM_KEYS, gate_reason
from src.financial.program.llm_planner import SYSTEM_PROMPT, LLMPlanner
from src.financial.program.planner import RANGE_ASSUMPTION_MARK, plan_question
from src.financial.program.verifier import verify_program
from src.financial.resolution import ResolutionStatus, named_other_item, resolve_query
from src.nlp.llm import MockProvider
from src.pipeline.query import order_by_mention

PARQUET_PATH = Path(__file__).resolve().parent.parent / "data" / "processed" / "financial_facts.parquet"
# SHA-256 of the layer-3 system prompt before P4.3 (commit e814a96), unchanged since.
PROMPT_SHA256 = "39cbf8c1b4a9624524b60c02d3cddf5c25607ca1fe7b6a2c86536358394f4fc5"

BN = 1_000_000_000


def program_of(question):
    program = plan_question(question)
    assert program is not None, question
    return program


def lookups(question):
    return [(step.item, step.ticker, step.year) for step in program_of(question).steps if step.op == "lookup"]


def final_op(question):
    program = program_of(question)
    return program.step(program.final_step_id).op


class TestFillerWords:
    @pytest.mark.parametrize(
        "question, item",
        [
            ("Khoản vay ngắn hạn của ZQX cuối năm 2024 là bao nhiêu?", "short_term_borrowings"),
            ("Khoản mục Vay và nợ thuê tài chính ngắn hạn của ZQX cuối năm 2024", "short_term_borrowings"),
            ("Tổng số tiền phải thu ngắn hạn của khách hàng của ZQX cuối năm 2024", "trade_receivables"),
            ("Số dư khoản trả trước cho người bán ngắn hạn của ZQX cuối năm 2024", "supplier_prepayments"),
            ("Chỉ tiêu Thu nhập khác của ZQX ở dữ liệu công ty mẹ năm 2024", "other_income"),
            ("Thu nhập khác của ZQX theo số liệu năm 2024", None),  # "theo" is not a filler
            ("Xin cho biết chi phí bán hàng của ZQX năm 2024", "selling_expense"),
            ("Đối với ZQX, chi phí bán hàng năm 2024 là bao nhiêu?", "selling_expense"),
            ("Lợi nhuận sau thuế TNDN của ZQX năm 2024 là bao nhiêu?", "net_income"),
            ("Lợi nhuận trước thuế TNDN của ZQX năm 2024 là bao nhiêu?", "profit_before_tax"),
        ],
    )
    def test_filler_does_not_change_the_item(self, question, item):
        program = plan_question(question)
        if item is None:
            assert program is None
            return
        assert program is not None, question
        assert [step.item for step in program.steps if step.op == "lookup"] == [item]

    def test_scope_word_after_filler_is_still_read(self):
        program = program_of("Chỉ tiêu Thu nhập khác của ZQX ở dữ liệu công ty mẹ năm 2024")
        assert {step.statement_scope for step in program.steps} == {"separate"}

    def test_average_with_unit_after_ra(self):
        question = "Tính trung bình chi phí bán hàng của ZQX năm 2023 và 2024 ra đơn vị tỷ đồng."
        assert final_op(question) == "avg"

    def test_sum_with_cong_lai(self):
        question = "Tổng chi phí bán hàng năm 2024 của ZQX và ZQY cộng lại là bao nhiêu tỷ đồng?"
        assert final_op(question) == "sum"
        assert [ticker for _, ticker, _ in lookups(question)] == ["ZQX", "ZQY"]
        # "cộng lại" is a filler, not a sum word of its own.
        assert plan_question("Chi phí bán hàng năm 2024 của ZQX và ZQY cộng lại là bao nhiêu tỷ đồng?") is None

    def test_fiscal_years_phrase(self):
        question = "Lãi cơ bản trên cổ phiếu trung bình của ZQX qua các năm tài chính 2022, 2023 và 2024 là bao nhiêu?"
        assert final_op(question) == "avg"
        assert [year for _, _, year in lookups(question)] == [2022, 2023, 2024]


class TestUnitWords:
    @pytest.mark.parametrize(
        "question",
        [
            "Tổng lợi nhuận kế toán trước thuế của ZQX năm 2024 là bao nhiêu ngàn đồng?",
            "Chi phí bán hàng của ZQX năm 2024 là bao nhiêu VNĐ?",
            "Tính tổng chi phí tài chính của ZQX và ZQY năm 2024, tính bằng trăm tỷ VNĐ.",
            "Chi phí bán hàng của ZQX năm 2024 là bao nhiêu tỉ đồng?",
            "Chi phí bán hàng của ZQX năm 2024 là bao nhiêu ngàn tỷ đồng?",
        ],
    )
    def test_money_units_are_explained(self, question):
        program = program_of(question)
        # The unit asked for is not applied (K32); the program's unit stays VND.
        assert program.unit == "VND"

    def test_ti_spelling_of_ratio_words(self):
        question = "Tỉ trọng chi phí tài chính trên doanh thu thuần của ZQX năm 2024 là bao nhiêu (%)"
        program = program_of(question)
        assert program.unit == "ratio"
        assert final_op(question) == "ratio"


class TestDifferenceInTheOrderOfTheQuestion:
    @pytest.mark.parametrize(
        "question, years",
        [
            ("Chi phí bán hàng của ZQX năm 2024 trừ đi chi phí bán hàng năm 2023 là bao nhiêu?", [2024, 2023]),
            ("Chi phí bán hàng của ZQX năm 2023 trừ đi chi phí bán hàng năm 2024 là bao nhiêu?", [2023, 2024]),
            ("Hiệu giữa chi phí bán hàng năm 2024 và năm 2023 của ZQX là bao nhiêu?", [2024, 2023]),
            ("Hiệu giữa chi phí bán hàng năm 2023 và năm 2024 của ZQX là bao nhiêu?", [2023, 2024]),
            ("Chi phí bán hàng của ZQX năm 2023 trừ đi năm 2024 là bao nhiêu?", [2023, 2024]),
        ],
    )
    def test_two_years(self, question, years):
        assert final_op(question) == "diff"
        assert [year for _, _, year in lookups(question)] == years

    @pytest.mark.parametrize(
        "question, tickers",
        [
            ("Chi phí bán hàng của ZQX năm 2024 trừ đi chi phí bán hàng của ZQY năm 2024 là bao nhiêu?", ["ZQX", "ZQY"]),
            ("Chi phí bán hàng của ZQY năm 2024 trừ đi chi phí bán hàng của ZQX năm 2024 là bao nhiêu?", ["ZQY", "ZQX"]),
            ("Hiệu giữa chi phí bán hàng của ZQY và ZQX năm 2024 là bao nhiêu?", ["ZQY", "ZQX"]),
            ("Hiệu giữa chi phí bán hàng của ZQX và ZQY năm 2024 là bao nhiêu?", ["ZQX", "ZQY"]),
        ],
    )
    def test_two_companies(self, question, tickers):
        assert final_op(question) == "diff"
        assert [ticker for _, ticker, _ in lookups(question)] == tickers

    @pytest.mark.parametrize(
        "question",
        [
            # A growth is not a difference.
            "Tăng trưởng chi phí bán hàng của ZQX năm 2024 trừ đi năm 2023",
            # A lower-direction word conflicts with the stated order.
            "Hiệu giữa chi phí bán hàng của ZQX và ZQY năm 2024 thấp hơn bao nhiêu?",
            # A range has no order of its own.
            "Hiệu chi phí bán hàng của ZQX từ năm 2021 đến năm 2024",
            # Two different items.
            "Chi phí bán hàng của ZQX năm 2024 trừ đi chi phí quản lý doanh nghiệp năm 2024",
        ],
    )
    def test_refused(self, question):
        assert plan_question(question) is None

    def test_mention_order_mixes_names_and_tickers(self):
        # Names are read before tickers by extract_all_tickers; the mention order is positional.
        question = "ZQY năm 2024 trừ đi ZQX"
        assert order_by_mention(question, ["ZQX", "ZQY"]) == ["ZQY", "ZQX"]


class TestNarrowingWordsStillRefuse:
    @pytest.mark.parametrize(
        "question",
        [
            "Giá trị thuần phải thu ngắn hạn của khách hàng của ZQX cuối năm 2024",
            "Giá trị ghi sổ khoản vay ngắn hạn của ZQX cuối năm 2024",
            "Chi phí bán hàng khác của ZQX năm 2024",
            "Khoản nợ vay ngắn hạn của ZQX cuối năm 2024",
            "Số dư nợ phải trả người bán ngắn hạn của ZQX cuối năm 2024",
            "Nguyên giá khoản tài sản cố định hữu hình của ZQX cuối năm 2024",
            "Chênh lệch tuyệt đối chi phí bán hàng của ZQX năm 2024 và năm 2023",
            "Tổng số dư nợ vay dài hạn từ ngân hàng của ZQX cuối năm 2024",
            "Tổng nợ vay ngân hàng của ZQX cuối năm 2024",
            "Dư nợ vay ngắn hạn của ZQX cuối năm 2024",
            # Owner decision 2026-11-15: these stay refused.
            "Người mua trả trước của ZQX cuối năm 2024",
            "Tổng số tiền người mua trả trước của ZQX cuối năm 2024",
            "Số tiền khách hàng trả trước của ZQX cuối năm 2024",
            "Khoản chi phí trả trước của ZQX cuối năm 2024",
            "Chi phí thuế TNDN của ZQX năm 2024",
            "Tổng chi phí thuế thu nhập doanh nghiệp của ZQX năm 2024",
            "Vốn góp của ZQX cuối năm 2024",
            "Tổng vốn góp của ZQX cuối năm 2024",
            "Vốn cổ phần đã phát hành của ZQX cuối năm 2024",
            # Out of scope: compound annual growth, an average growth, an average of a ratio.
            "Tốc độ tăng trưởng kép chi phí bán hàng của ZQX từ năm 2021 đến năm 2024",
            "Tăng trưởng bình quân chi phí bán hàng của ZQX từ năm 2021 đến năm 2024",
            "Tăng trưởng trung bình mỗi năm của chi phí bán hàng của ZQX từ năm 2021 đến năm 2024",
            "Năm nào chi phí bán hàng của ZQX tăng trưởng cao nhất từ năm 2021 đến năm 2024",
            # A number left after the periods (P4.1).
            "Khoản chi phí bán hàng của ZQX năm 2024 có lớn hơn 50 tỷ đồng không?",
        ],
    )
    def test_no_program(self, question):
        assert plan_question(question) is None

    def test_k49_guard_names_the_new_items(self):
        assert named_other_item("nợ vay của zqx cuối năm 2024") == "nợ vay"
        assert named_other_item("lợi nhuận thuần từ hoạt động tài chính của zqx năm 2024") is not None
        assert named_other_item("dự thu cổ tức, lợi nhuận được chia của zqx") == "lợi nhuận được chia"


class TestRangeEndpoints:
    def test_growth_over_a_range_uses_the_two_endpoints(self):
        question = "Tăng trưởng chi phí bán hàng của ZQX từ năm 2021 đến năm 2024 là bao nhiêu %?"
        program = program_of(question)
        assert final_op(question) == "pct_change"
        assert [year for _, _, year in lookups(question)] == [2024, 2021]
        assert any(RANGE_ASSUMPTION_MARK in note for note in program.assumptions)

    @pytest.mark.parametrize(
        "question, years, op",
        [
            ("Tỷ lệ tăng trưởng khoản vay ngắn hạn của ZQX từ cuối năm 2021 đến cuối năm 2023 là bao nhiêu %?", [2023, 2021], "pct_change"),
            ("Tăng trưởng chi phí bán hàng của ZQX giai đoạn 2021-2024", [2024, 2021], "pct_change"),
            ("Chênh lệch chi phí bán hàng của ZQX từ năm 2021 đến năm 2024 là bao nhiêu tỷ đồng?", [2024, 2021], "diff"),
            ("Tỉ lệ tăng trưởng tài sản dài hạn của ZQX từ cuối năm 2016 đến cuối năm 2020 là bao nhiêu %?", [2020, 2016], "pct_change"),
        ],
    )
    def test_endpoints(self, question, years, op):
        assert final_op(question) == op
        assert [year for _, _, year in lookups(question)] == years
        assert any(RANGE_ASSUMPTION_MARK in note for note in program_of(question).assumptions)

    def test_opening_balances_from_year_to_year_carry_the_same_note(self):
        program = program_of("Tỷ lệ tăng trưởng tổng nguồn vốn của ZQX từ đầu năm 2016 đến đầu năm 2019 là bao nhiêu %?")
        assert [step.year for step in program.steps if step.op == "lookup"] == [2018, 2015]
        assert any(RANGE_ASSUMPTION_MARK in note for note in program.assumptions)

    def test_consecutive_years_need_no_note(self):
        program = program_of("Tăng trưởng chi phí bán hàng của ZQX từ năm 2023 đến năm 2024 là bao nhiêu %?")
        assert not any(RANGE_ASSUMPTION_MARK in note for note in program.assumptions)

    def test_named_years_are_not_a_range(self):
        program = program_of("Tăng trưởng chi phí bán hàng của ZQX năm 2024 so với năm 2021")
        assert not any(RANGE_ASSUMPTION_MARK in note for note in program.assumptions)

    @pytest.mark.parametrize(
        "question",
        [
            "Tăng trưởng chi phí bán hàng của ZQX và ZQY từ năm 2021 đến năm 2024",
            "Tăng trưởng chi phí bán hàng của ZQX các năm 2021, 2022 và 2024",
            "Tổng tăng trưởng chi phí bán hàng của ZQX từ năm 2021 đến năm 2024",
            "Chi phí bán hàng của ZQX từ năm 2021 đến năm 2024 tăng bao nhiêu?",
        ],
    )
    def test_refused(self, question):
        assert plan_question(question) is None


class TestDerivedMetricsPlans:
    def test_borrowings_add_lines_320_and_338(self):
        for question in ("Nợ vay của ZQX cuối năm 2024", "Tổng nợ vay của ZQX cuối năm 2024 là bao nhiêu tỷ đồng?"):
            assert [item for item, _, _ in lookups(question)] == ["short_term_borrowings", "long_term_borrowings"]
            assert final_op(question) == "sum"

    def test_borrowings_are_not_added_over_years(self):
        # K48: year-end balances of several years are not added up.
        assert plan_question("Tổng nợ vay của ZQX cuối năm 2023 và 2024") is None

    def test_borrowings_ratio(self):
        program = program_of("Tỷ số nợ vay trên tổng tài sản của công ty mẹ ZQX năm 2022 là bao nhiêu phần trăm?")
        assert [step.item for step in program.steps if step.op == "lookup"] == [
            "short_term_borrowings", "long_term_borrowings", "total_assets",
        ]
        assert program.unit == "ratio"

    @pytest.mark.parametrize(
        "question",
        [
            "Lợi nhuận thuần từ hoạt động tài chính của ZQX năm 2024 là bao nhiêu tỷ đồng?",
            "Lợi nhuận thuần hoạt động tài chính của ZQX năm 2024",
            "Lãi thuần hoạt động tài chính của ZQX năm 2024 là mấy trăm tỷ đồng?",
            "Tính lãi ròng từ hoạt động tài chính của ZQX năm 2024 theo đơn vị tỷ đồng.",
        ],
    )
    def test_net_financial_profit_is_line_21_minus_line_22(self, question):
        assert [item for item, _, _ in lookups(question)] == ["financial_income", "financial_expense"]
        assert final_op(question) == "diff"
        assert program_of(question).unit == "VND"

    @pytest.mark.parametrize(
        "question",
        [
            "Tỷ suất lợi nhuận trước thuế của ZQX năm 2024 là bao nhiêu phần trăm?",
            "Tỷ suất lợi nhuận trước thuế trên doanh thu thuần của ZQX năm 2024",
        ],
    )
    def test_pre_tax_margin_is_line_50_over_net_revenue(self, question):
        program = program_of(question)
        assert [item for item, _, _ in lookups(question)] == ["profit_before_tax", "net_revenue"]
        assert final_op(question) == "ratio"
        assert program.unit == "ratio"
        # Its own note, not the closing-balance note of ROA and ROE.
        assert not any("ROA" in note for note in program.assumptions)
        assert any("Mã số 50" in note for note in program.assumptions)


class TestLayer3IsUnchanged:
    def test_prompt_is_unchanged(self):
        assert hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest() == PROMPT_SHA256

    def test_new_items_are_not_offered_to_the_llm(self):
        keys = set(PLAN_ITEMS) | set(PLAN_ITEMS.values()) | set(_LLM_ITEM_KEYS)
        for key in ("nợ vay", "net_financial_profit", "tỷ suất lợi nhuận trước thuế"):
            assert key not in keys

    @pytest.mark.parametrize(
        "question",
        [
            "Nợ vay của ZQX cuối năm 2024 là bao nhiêu?",
            "Lợi nhuận thuần từ hoạt động tài chính của ZQX năm 2024",
            "Tỷ suất lợi nhuận trước thuế của ZQX năm 2024",
        ],
    )
    def test_question_naming_a_new_item_is_not_sent_to_the_llm(self, question):
        assert gate_reason(question) == "item_not_offered_to_llm"


def _row(ticker, row, line_code, label, value, year, scope="consolidated", unit="VND"):
    doc = f"{ticker}_financial_statements_{year}_{scope}"
    table = f"{doc}_p7_t0"
    return {
        "fact_id": f"{table}_r{row}_c1",
        "document_id": doc,
        "ticker": ticker,
        "year": year,
        "statement_scope": scope,
        "page": 7,
        "table_id": table,
        "row_id": f"{table}_r{row}",
        "line_code": line_code,
        "original_label": label,
        "canonical_metric": None,
        "value": float(value),
        "unit": unit,
        "currency": "VND",
        "source_path": f"data/external/synthetic/{ticker}/{year}/{doc}/{doc}_extracted.txt",
        "period_label": "Năm nay",
    }


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    rows = []
    # ZQA: interest expense 2021-2024; income statement and balance sheet 2024.
    for year, expense in ((2021, 8), (2022, 10), (2023, 15), (2024, 20)):
        rows.append(_row("ZQA", 0, "23", "Trong đó: Chi phí lãi vay", expense * BN, year))
    rows += [
        _row("ZQA", 1, "10", "3. Doanh thu thuần về bán hàng và cung cấp dịch vụ", 1_000 * BN, 2024),
        _row("ZQA", 2, "21", "6. Doanh thu hoạt động tài chính", 50 * BN, 2024),
        # An expense printed in parentheses is stored negative; it is read by its size.
        _row("ZQA", 3, "22", "7. Chi phí tài chính", -30 * BN, 2024),
        _row("ZQA", 4, "50", "15. Tổng lợi nhuận kế toán trước thuế", 120 * BN, 2024),
        _row("ZQA", 5, "320", "10. Vay và nợ thuê tài chính ngắn hạn", 200 * BN, 2024),
        _row("ZQA", 6, "338", "8. Vay và nợ thuê tài chính dài hạn", 300 * BN, 2024),
        _row("ZQA", 7, "270", "TỔNG CỘNG TÀI SẢN", 2_000 * BN, 2024),
        # Line 30 of the same table fits line 22 read by its size: 100 + (50 − 30) − (10 + 15) = 95.
        _row("ZQA", 8, "20", "5. Lợi nhuận gộp về bán hàng và cung cấp dịch vụ", 100 * BN, 2024),
        _row("ZQA", 9, "25", "8. Chi phí bán hàng", 10 * BN, 2024),
        _row("ZQA", 10, "26", "9. Chi phí quản lý doanh nghiệp", 15 * BN, 2024),
        _row("ZQA", 11, "30", "10. Lợi nhuận thuần từ hoạt động kinh doanh", 95 * BN, 2024),
        # ZQB 2024: interest expense only.
        _row("ZQB", 0, "23", "Trong đó: Chi phí lãi vay", 5 * BN, 2024),
        # ZQC 2024: no long-term borrowings line.
        _row("ZQC", 0, "320", "Vay ngắn hạn", 70 * BN, 2024),
    ]
    # Line 22 below zero in the four cases of the line-30 rule (owner decision 2026-11-18).
    # ZQD: a genuine negative expense (a reversal); line 30 fits only the signed value:
    # 100 + (50 − (−30)) + 5 − (10 + 15) = 160, where the size would give 100.
    # ZQE: no line 30. ZQF: line 30 fits neither reading. ZQG: line 20 printed twice with two values.
    for ticker, line_30 in (("ZQD", 160), ("ZQE", None), ("ZQF", 130), ("ZQG", 100)):
        rows += [
            _row(ticker, 1, "20", "5. Lợi nhuận gộp về bán hàng và cung cấp dịch vụ", 100 * BN, 2024),
            _row(ticker, 2, "21", "6. Doanh thu hoạt động tài chính", 50 * BN, 2024),
            _row(ticker, 3, "22", "7. Chi phí tài chính", -30 * BN, 2024),
            _row(ticker, 4, "24", "8. Phần lãi hoặc lỗ trong công ty liên doanh, liên kết", 5 * BN, 2024),
            _row(ticker, 5, "25", "9. Chi phí bán hàng", 10 * BN, 2024),
            _row(ticker, 6, "26", "10. Chi phí quản lý doanh nghiệp", 15 * BN, 2024),
        ]
        if line_30 is not None:
            rows.append(_row(ticker, 7, "30", "11. Lợi nhuận thuần từ hoạt động kinh doanh", line_30 * BN, 2024))
    rows.append(_row("ZQG", 8, "20", "Lợi nhuận gộp", 90 * BN, 2024))
    # ZQH: line 22 above zero, and line 30 fits it: 100 + (50 − 30) − (10 + 15) = 95.
    rows += [
        _row("ZQH", 1, "20", "5. Lợi nhuận gộp về bán hàng và cung cấp dịch vụ", 100 * BN, 2024),
        _row("ZQH", 2, "21", "6. Doanh thu hoạt động tài chính", 50 * BN, 2024),
        _row("ZQH", 3, "22", "7. Chi phí tài chính", 30 * BN, 2024),
        _row("ZQH", 4, "25", "8. Chi phí bán hàng", 10 * BN, 2024),
        _row("ZQH", 5, "26", "9. Chi phí quản lý doanh nghiệp", 15 * BN, 2024),
        _row("ZQH", 6, "30", "10. Lợi nhuận thuần từ hoạt động kinh doanh", 95 * BN, 2024),
    ]
    # ZQI (cross-vendor review, P1): line 26 is printed but carries a quality flag. With it,
    # only the signed reading fits: 100 + (50 − (−30)) − 60 = 120; read as zero, the size
    # reading would fit instead: 100 + (50 − 30) − 0 = 120. A flagged row is not a missing row.
    rows += [
        _row("ZQI", 1, "20", "5. Lợi nhuận gộp về bán hàng và cung cấp dịch vụ", 100 * BN, 2024),
        _row("ZQI", 2, "21", "6. Doanh thu hoạt động tài chính", 50 * BN, 2024),
        _row("ZQI", 3, "22", "7. Chi phí tài chính", -30 * BN, 2024),
        {**_row("ZQI", 4, "26", "8. Chi phí quản lý doanh nghiệp", 60 * BN, 2024), "quality_flag": "glued_numeric_cell"},
        _row("ZQI", 5, "30", "9. Lợi nhuận thuần từ hoạt động kinh doanh", 120 * BN, 2024),
    ]
    path =tmp_path_factory.mktemp("p4_5") / "facts.parquet"
    pd.concat([build_mini_facts(), pd.DataFrame(rows)], ignore_index=True).to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path)


def answered(response):
    return response.status in (ResponseStatus.SUCCESS, ResponseStatus.WARNING)


def item_checks(response):
    return {c.name: c.status for c in response.verification.checks if c.name.startswith("program_fact_item")}


def identity_checks(response):
    return {c.name: c.status for c in response.verification.checks if c.name.startswith("program_identity_30")}


NET_FINANCIAL_QUESTION = "Lợi nhuận thuần từ hoạt động tài chính của {ticker} năm 2024 là bao nhiêu tỷ đồng?"


class TestNetFinancialProfitReadsLine22WithLine30:
    """Owner decision 2026-11-18 (review finding 1): line 22 is read by its size when line 30
    of the same table fits that reading, by its printed sign when only that fits, and the
    question is refused, with no number, when neither fits or line 20, 21 or 30 is missing."""

    def test_genuine_negative_expense_keeps_its_sign(self, app):
        response = app.ask(NET_FINANCIAL_QUESTION.format(ticker="ZQD"))
        assert answered(response), response.error_message
        assert response.calculation.value == 80 * BN  # 50bn − (−30bn)
        assert [e.line_code for e in response.evidence] == ["21", "22"]
        assert identity_checks(response) == {"program_identity_30_#1": "PASS"}
        assert any("Mã số 30" in warning and "dấu" in warning for warning in response.verification.warnings)

    def test_positive_expense_that_fits_line_30(self, app):
        response = app.ask(NET_FINANCIAL_QUESTION.format(ticker="ZQH"))
        assert answered(response), response.error_message
        assert response.calculation.value == 20 * BN
        assert identity_checks(response) == {"program_identity_30_#1": "PASS"}

    @pytest.mark.parametrize(
        "ticker, status",
        [("ZQE", "NOT_RUN"), ("ZQF", "FAIL"), ("ZQG", "NOT_RUN")],
    )
    def test_refused_without_a_number(self, app, ticker, status):
        response = app.ask(NET_FINANCIAL_QUESTION.format(ticker=ticker))
        assert response.status == ResponseStatus.REJECTED
        assert response.calculation is None
        assert response.verification is not None
        assert identity_checks(response) == {"program_identity_30_#1": status}
        assert "Mã số 30" in response.error_message
        assert "không đưa ra con số" in response.error_message

    def test_the_rule_reaches_every_use_of_the_item(self, app):
        # A difference between two companies uses the reading of each one.
        response = app.ask(
            "Lợi nhuận thuần từ hoạt động tài chính của ZQD năm 2024 trừ đi lợi nhuận thuần từ hoạt động "
            "tài chính của ZQH năm 2024 là bao nhiêu tỷ đồng?"
        )
        assert answered(response), response.error_message
        assert response.calculation.value == 60 * BN  # 80bn − 20bn
        assert set(identity_checks(response).values()) == {"PASS"} and len(identity_checks(response)) == 2
        refused = app.ask(
            "Lợi nhuận thuần từ hoạt động tài chính của ZQD năm 2024 trừ đi lợi nhuận thuần từ hoạt động "
            "tài chính của ZQF năm 2024 là bao nhiêu tỷ đồng?"
        )
        assert refused.status == ResponseStatus.REJECTED and refused.calculation is None

    def test_verifier_does_not_pass_the_identity_without_the_rows(self, app):
        # Principle 20: without the rows of line 30's table the check is NOT_RUN and the answer REJECTED.
        question = NET_FINANCIAL_QUESTION.format(ticker="ZQA")
        program = plan_question(question)
        result = app.program_executor.run(program)
        verification = verify_program(program, result, question, identity_facts=[])
        statuses = {c.check_name: c.status for c in verification.checks if c.check_name.startswith("program_identity_30")}
        assert statuses == {"program_identity_30_#1": "NOT_RUN"}
        assert verification.status == "REJECTED"

    def test_verifier_rejects_a_reading_line_30_does_not_support(self, app):
        # ZQD fits only the signed value; a result computed with the size (50 − 30 = 20bn) is rejected.
        question = NET_FINANCIAL_QUESTION.format(ticker="ZQD")
        program = plan_question(question)
        result = app.program_executor.run(program)
        wrong = result.model_copy(update={"value": 20 * BN})
        verification = verify_program(program, wrong, question, identity_facts=app._collect_identity_facts(result))
        assert verification.status == "REJECTED"
        statuses = {c.check_name: c.status for c in verification.checks}
        assert statuses["program_identity_30_#1"] == "PASS"
        assert statuses["program_recompute"] == "FAIL"


class TestReviewRefusals:
    """Owner decisions 2026-11-18 (review findings 2, 4 and 5)."""

    @pytest.mark.parametrize(
        "question",
        [
            # Finding 2: an ordered difference with a direction word.
            "Hiệu giữa doanh thu thuần của FPT và HPG năm 2024, HPG cao hơn bao nhiêu?",
            "Hiệu giữa chi phí bán hàng của ZQX và ZQY năm 2024, ZQX nhiều hơn bao nhiêu?",
            "Chi phí bán hàng của ZQX năm 2024 trừ đi chi phí bán hàng năm 2023, cao hơn bao nhiêu?",
            "Chi phí bán hàng của ZQX năm 2024 trừ đi chi phí bán hàng của ZQY năm 2024 thì lớn hơn bao nhiêu?",
            # Finding 4: an average with a growth or a difference, in every branch.
            "Tăng trưởng bình quân doanh thu thuần của FPT năm 2024 so với năm 2021",
            "Tăng trưởng trung bình chi phí bán hàng của ZQX năm 2024 so với năm 2023",
            "Chênh lệch bình quân chi phí bán hàng của ZQX năm 2024 và năm 2023",
            "Chênh lệch chi phí bán hàng trung bình của ZQX và ZQY năm 2024",
            # Finding 5: a "từ … đến …" span that ends before it starts.
            "Tăng trưởng tổng tài sản của FPT từ đầu năm 2023 đến đầu năm 2019",
            "Tăng trưởng tổng tài sản của FPT từ 31/12/2023 đến 31/12/2019",
            "Chênh lệch tổng nguồn vốn của ZQX từ đầu năm 2024 đến cuối năm 2021",
            "Tăng trưởng tổng nguồn vốn của ZQX từ đầu năm 2024 đến cuối năm 2023",
        ],
    )
    def test_no_program(self, question):
        assert plan_question(question) is None

    @pytest.mark.parametrize(
        "question, years",
        [
            # Spans in their order still read the two ends.
            ("Tăng trưởng tổng nguồn vốn của ZQX từ đầu năm 2019 đến đầu năm 2023", [2022, 2018]),
            ("Tăng trưởng tổng nguồn vốn của ZQX từ 31/12/2019 đến 31/12/2023", [2023, 2019]),
            ("Tăng trưởng tổng nguồn vốn của ZQX từ đầu năm 2023 đến cuối năm 2023", [2023, 2022]),
        ],
    )
    def test_spans_in_order_still_answer(self, question, years):
        assert [year for _, _, year in lookups(question)] == years


class TestThroughAsk:
    @pytest.mark.parametrize(
        "question, value",
        [
            ("Chi phí lãi vay của ZQA năm 2024 trừ đi chi phí lãi vay của ZQB năm 2024 là bao nhiêu tỷ đồng?", 15 * BN),
            ("Chi phí lãi vay của ZQB năm 2024 trừ đi chi phí lãi vay của ZQA năm 2024 là bao nhiêu tỷ đồng?", -15 * BN),
            ("Hiệu giữa chi phí lãi vay năm 2022 và năm 2024 của ZQA là bao nhiêu?", -10 * BN),
            ("Chi phí lãi vay của ZQA năm 2024 trừ đi chi phí lãi vay năm 2022 là bao nhiêu?", 10 * BN),
        ],
    )
    def test_ordered_difference(self, app, question, value):
        response = app.ask(question)
        assert answered(response), response.error_message
        assert response.calculation.value == value

    def test_growth_over_a_range(self, app):
        response = app.ask("Tăng trưởng chi phí lãi vay của ZQA từ năm 2021 đến năm 2024 là bao nhiêu %?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == pytest.approx(1.5)  # 20bn / 8bn - 1
        assert any(RANGE_ASSUMPTION_MARK in note for note in response.resolution.assumptions)
        assert [e.fiscal_year for e in response.evidence] == [2024, 2021]

    def test_difference_over_a_range(self, app):
        response = app.ask("Chênh lệch chi phí lãi vay của ZQA từ năm 2021 đến năm 2024 là bao nhiêu tỷ đồng?")
        assert answered(response)
        assert response.calculation.value == 12 * BN

    def test_borrowings(self, app):
        response = app.ask("Tổng nợ vay của ZQA cuối năm 2024 là bao nhiêu tỷ đồng?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == 500 * BN
        assert [e.line_code for e in response.evidence] == ["320", "338"]
        assert set(item_checks(response).values()) == {"PASS"} and len(item_checks(response)) == 2
        assert any("320" in note and "338" in note for note in response.resolution.assumptions)

    def test_borrowings_ratio(self, app):
        response = app.ask("Tỷ số nợ vay trên tổng tài sản của ZQA năm 2024 là bao nhiêu phần trăm?")
        assert answered(response)
        assert response.calculation.value == pytest.approx(0.25)
        assert response.calculation.unit == "ratio"

    def test_borrowings_without_a_long_term_line_are_refused(self, app):
        assert not answered(app.ask("Nợ vay của ZQC cuối năm 2024 là bao nhiêu?"))

    def test_net_financial_profit(self, app):
        response = app.ask("Lợi nhuận thuần từ hoạt động tài chính của ZQA năm 2024 là bao nhiêu tỷ đồng?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == 20 * BN  # 50bn - |-30bn|
        assert [e.line_code for e in response.evidence] == ["21", "22"]
        assert set(item_checks(response).values()) == {"PASS"}

    def test_net_financial_profit_checks_line_30(self, app):
        response = app.ask("Lợi nhuận thuần từ hoạt động tài chính của ZQA năm 2024 là bao nhiêu tỷ đồng?")
        assert identity_checks(response) == {"program_identity_30_#1": "PASS"}

    def test_pre_tax_margin_is_a_percentage(self, app):
        response = app.ask("Tỷ suất lợi nhuận trước thuế của ZQA năm 2024 là bao nhiêu phần trăm?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.value == pytest.approx(0.12)
        assert response.calculation.unit == "ratio"
        assert response.calculation.formatted_value.endswith("%")
        assert "VND" not in response.calculation.formatted_value and "₫" not in response.calculation.formatted_value
        assert [e.line_code for e in response.evidence] == ["50", "10"]
        assert set(item_checks(response).values()) == {"PASS"}


@pytest.fixture(scope="module")
def real_app():
    return FinRAGApplication()


@pytest.mark.requires_full_data
@pytest.mark.skipif(not PARQUET_PATH.exists(), reason="needs data/processed/financial_facts.parquet")
class TestRealData:
    """Values read from the raw OCR pages named in each case (the agent's reading)."""

    @pytest.mark.parametrize(
        "question, lines, value",
        [
            # HAG 2022 separate p11 (Ngàn VND): 320 "Vay ngắn hạn" 1.958.725.949, 338 "Vay dài hạn"
            # 3.581.600.405; p10 line 270 15.071.487.424 (= line 440 on p11).
            ("Tỷ số nợ vay trên tổng tài sản của công ty mẹ HAG năm 2022 là bao nhiêu phần trăm?",
             ["320", "338", "270"], 0.3676031567513054),
            # PRT 2017 separate p9 (VND): 21 = 424.764.588.012, 22 = 91.037.923.278; line 30 agrees.
            ("Lãi thuần hoạt động tài chính của công ty mẹ Tổng Công ty Sản xuất - Xuất nhập khẩu Bình Dương"
             " - CTCP năm 2017 là mấy trăm tỷ đồng?", ["21", "22"], 333_726_664_734),
            # GEX 2024 consolidated p15 and the 2025 report p16 agree: 21 = 1.500.290.822.832, 22 = 1.689.902.579.272.
            ("Lợi nhuận thuần từ hoạt động tài chính của CTCP Tập đoàn GELEX năm 2024 là bao nhiêu tỷ đồng?",
             ["21", "22"], -189_611_756_440),
            # VNM 2023 consolidated p10 (the 2024 report repeats it): 50 = 10.967.899.391.486, 10 = 60.368.915.511.505.
            ("Tỷ suất lợi nhuận trước thuế của VNM năm 2023 là bao nhiêu phần trăm?", ["50", "10"], 0.18168123940201902),
            # MML 310 at 31/12/2023 (2023 report p9) and 31/12/2019 (2019 report p8); later reports' opening columns agree.
            ("Tỷ lệ tăng trưởng tổng nợ ngắn hạn của CTCP Masan MeatLife (mã MML) từ cuối năm 2019 đến cuối năm 2023"
             " là bao nhiêu phần trăm?", ["310", "310"], -0.008897419638534094),
            # IJC separate line 25: 2018 = 38.181.492.079 (2018 and 2019 reports), 2015 = 29.077.914.421 (2015 and 2016 reports).
            ("Tỷ lệ tăng trưởng chi phí bán hàng của công ty mẹ CTCP Phát triển Hạ tầng Kỹ thuật từ năm 2015 đến"
             " năm 2018 là bao nhiêu %?", ["25", "25"], 0.31307533016967056),
            # GEE 2023 consolidated p12 line 221 3.380.042.566.756; SAM 2023 consolidated p7 line 221 634.394.546.577.
            ("Hiệu giữa giá trị còn lại của tài sản cố định hữu hình cuối năm 2023 của CTCP Điện lực Gelex và"
             " CTCP SAM Holdings là mấy nghìn tỷ đồng?", ["221", "221"], 2_745_648_020_179),
            # HSG FY2018 (ends 30/9/2018) p11 line 23 (811.669.226.449); DPM 2018 p9 line 23 62.586.468.519.
            ("Chi phí lãi vay của CTCP Tập đoàn Hoa Sen năm 2018 trừ đi chi phí lãi vay của Tổng công ty Phân bón"
             " và Hóa chất Dầu khí - CTCP năm 2018 là bao nhiêu tỷ đồng?", ["23", "23"], 749_082_757_930),
            # The ticker named first, the company name second: still the order of the question.
            ("Chi phí lãi vay của DPM năm 2018 trừ đi chi phí lãi vay của CTCP Tập đoàn Hoa Sen năm 2018"
             " là bao nhiêu tỷ đồng?", ["23", "23"], -749_082_757_930),
        ],
    )
    def test_answer(self, real_app, question, lines, value):
        response = real_app.ask(question)
        assert answered(response), response.error_message
        assert [e.line_code for e in response.evidence] == lines
        assert response.calculation.value == pytest.approx(value, rel=1e-12)

    @pytest.mark.parametrize(
        "question, value",
        [
            # Review finding 1, read from the raw OCR pages by the agent (not an independent check).
            # DIG 2024 separate p12 (VND): 20 = 349.872.288.363, 21 = 114.572.887.886,
            # 22 = (19.156.840.104), 25 = 23.809.715.983, 26 = 118.967.778.734, 30 = 340.824.521.636.
            # Line 30 fits only the signed value of line 22; note VI.6 (p44) shows a provision
            # reversal of (42.107.569.276) behind it. 114.572.887.886 + 19.156.840.104.
            ("Lợi nhuận thuần từ hoạt động tài chính của công ty mẹ DIG năm 2024 là bao nhiêu tỷ đồng?",
             133_729_727_990),
            # FIT 2024 separate p11 (VND): 20 = 7.835.606.642, 21 = 89.148.607.028,
            # 22 = (23.893.803.184), 25 = -, 26 = 35.997.899.072, 30 = 84.880.117.782 (signed fits).
            ("Lợi nhuận thuần từ hoạt động tài chính của công ty mẹ FIT năm 2024 là bao nhiêu tỷ đồng?",
             113_042_410_212),
        ],
    )
    def test_net_financial_profit_with_a_negative_expense(self, real_app, question, value):
        response = real_app.ask(question)
        assert answered(response), response.error_message
        assert [e.line_code for e in response.evidence] == ["21", "22"]
        assert response.calculation.value == pytest.approx(value, rel=1e-12)
        assert set(identity_checks(response).values()) == {"PASS"}

    @pytest.mark.parametrize(
        "question",
        [
            "Hiệu giữa doanh thu thuần của FPT và HPG năm 2024, HPG cao hơn bao nhiêu?",
            "Tăng trưởng bình quân doanh thu thuần của FPT năm 2024 so với năm 2021",
            "Tăng trưởng tổng tài sản của FPT từ đầu năm 2023 đến đầu năm 2019",
            "Tăng trưởng tổng tài sản của FPT từ 31/12/2023 đến 31/12/2019",
        ],
    )
    def test_review_examples_are_refused(self, real_app, question):
        assert not answered(real_app.ask(question))


class TestFlaggedIdentityRowIsNotZero:
    """Cross-vendor review of P4.5 (P1): a line-30 identity row that is printed but carries a
    quality flag is unusable, not absent. The identity does not run (NOT_RUN) and net financial
    profit is refused with no number, as when a required row is missing (principle 20)."""

    def test_flagged_row_refuses_without_a_number(self, app):
        response = app.ask(NET_FINANCIAL_QUESTION.format(ticker="ZQI"))
        assert response.status == ResponseStatus.REJECTED
        assert response.calculation is None
        assert identity_checks(response) == {"program_identity_30_#1": "NOT_RUN"}
        assert "Mã số 26" in response.error_message
        assert "không đưa ra con số" in response.error_message

    def test_verifier_does_not_read_a_flagged_row_as_zero(self, app):
        # ZQH fits the size reading with line 26; with line 26 flagged the verifier must not
        # recompute the identity as if line 26 were zero.
        question = NET_FINANCIAL_QUESTION.format(ticker="ZQH")
        program = plan_question(question)
        result = app.program_executor.run(program)
        rows = [
            fact.model_copy(update={"quality_flag": "glued_numeric_cell"}) if fact.line_code == "26" else fact
            for fact in app._collect_identity_facts(result)
        ]
        assert any(fact.line_code == "26" for fact in rows)
        verification = verify_program(program, result, question, identity_facts=rows)
        statuses = {c.check_name: c.status for c in verification.checks if c.check_name.startswith("program_identity_30")}
        assert statuses == {"program_identity_30_#1": "NOT_RUN"}
        assert verification.status == "REJECTED"

    def test_a_clean_row_next_to_a_flagged_one_is_still_used(self, app):
        # ZQH with an extra flagged copy of line 26: the clean row decides, as before.
        question = NET_FINANCIAL_QUESTION.format(ticker="ZQH")
        program = plan_question(question)
        result = app.program_executor.run(program)
        rows = app._collect_identity_facts(result)
        line_26 = next(fact for fact in rows if fact.line_code == "26")
        rows.append(line_26.model_copy(update={"fact_id": "flagged_copy", "value": 1.0, "quality_flag": "x"}))
        verification = verify_program(program, result, question, identity_facts=rows)
        statuses = {c.check_name: c.status for c in verification.checks if c.check_name.startswith("program_identity_30")}
        assert statuses == {"program_identity_30_#1": "PASS"}


# Layer 3 with the mock provider: these questions must be refused before any LLM call.
@pytest.fixture(scope="module")
def layer3_app(tmp_path_factory):
    path = tmp_path_factory.mktemp("p4_5_layer3") / "facts.parquet"
    build_mini_facts().to_parquet(path, index=False)
    diff_plan = (
        '{"decision": "program", "operation": "diff", "items": ["net_revenue"], "companies": ["ZQX", "ZQY"],'
        ' "periods": [{"year": 2024, "point": "end"}]}'
    )
    provider = MockProvider([diff_plan] * 20)
    return FinRAGApplication(parquet_path=path, llm_planner=LLMPlanner(provider)), provider


ORDERED_WITH_DIRECTION = [
    "Hiệu giữa doanh thu thuần của doanh nghiệp ZQX và ZQY năm 2024, ZQY cao hơn bao nhiêu?",
    "Hiệu giữa doanh thu thuần của doanh nghiệp ZQX và ZQY năm 2024, ZQX thấp hơn bao nhiêu tỷ đồng?",
    "Doanh thu thuần của doanh nghiệp ZQX năm 2024 trừ đi doanh thu thuần năm 2023, cao hơn bao nhiêu tỷ đồng?",
    "Doanh thu thuần của doanh nghiệp ZQX năm 2024 trừ đi doanh thu thuần của ZQY năm 2024 thì lớn hơn bao nhiêu?",
]


class TestLayer3RefusesOrderedDifferenceWithDirection:
    """Cross-vendor review of P4.5 (P1): the template planner refuses "hiệu" / "trừ đi" with a
    direction word (owner decision 2026-11-18); layer 3 refuses the same questions at its gate,
    so no LLM call is made. The layer-3 prompt is unchanged (TestLayer3IsUnchanged)."""

    @pytest.mark.parametrize("question", ORDERED_WITH_DIRECTION)
    def test_gate(self, question):
        assert plan_question(question) is None
        assert gate_reason(question, {"ZQX", "ZQY"}) == "ordered_difference_with_direction"

    @pytest.mark.parametrize(
        "question",
        [
            "Hiệu giữa doanh thu thuần của doanh nghiệp ZQX và ZQY năm 2024 là bao nhiêu tỷ đồng?",
            "Doanh thu thuần của doanh nghiệp ZQX năm 2024 cao hơn ZQY năm 2024 bao nhiêu tỷ đồng?",
            "Hiệu số doanh thu thuần của doanh nghiệp ZQX năm 2024 và năm 2023, cao hơn bao nhiêu?",
        ],
    )
    def test_without_the_conflict_the_gate_is_unchanged(self, question):
        assert gate_reason(question, {"ZQX", "ZQY"}) is None

    def test_no_llm_call_through_ask(self, layer3_app):
        app, provider = layer3_app
        before = len(provider.calls)
        response = app.ask(ORDERED_WITH_DIRECTION[0])
        assert len(provider.calls) == before
        assert not answered(response)
        assert response.calculation is None
        assert response.planner.outcome == "not_attempted"
        assert response.planner.reason == "ordered_difference_with_direction"


AVERAGE_GROWTH = [
    "Tăng trưởng bình quân doanh thu thuần FPT năm 2024 so với năm 2023",
    "Tăng trưởng trung bình doanh thu FPT năm 2024 so với năm 2023",
    "Tốc độ tăng trưởng bình quân doanh thu thuần FPT năm 2024",
    "Tốc độ tăng trưởng trung bình của doanh thu FPT năm 2024 so với năm 2023",
    "Bình quân tỷ lệ tăng trưởng doanh thu thuần của FPT năm 2024 so với năm 2023",
    "Doanh thu FPT tăng trưởng bình quân mỗi năm bao nhiêu từ 2021 đến 2024?",
    "Tốc độ tăng trưởng doanh thu thuần bình quân hàng năm của FPT giai đoạn 2021-2024",
    "Tăng trưởng bình quân doanh thu thuần của doanh nghiệp ZQX năm 2024 so với năm 2023",
]


class TestAverageGrowthRefusedBeforeEveryPlanner:
    """Cross-vendor review of P4.5 (P2): average growth is refused by resolve_query, so the base
    path no longer answers it as ordinary year-on-year growth, and neither planner runs."""

    @pytest.mark.parametrize("question", AVERAGE_GROWTH)
    def test_resolution_refuses(self, question):
        res = resolve_query(question)
        assert res.status == ResolutionStatus.UNSUPPORTED
        assert res.is_terminal_refusal
        assert "bình quân" in res.reason

    @pytest.mark.parametrize(
        "question, metric",
        [
            # K50: averaged balances keep their current (separately tracked) behaviour.
            ("Vốn chủ sở hữu bình quân của FPT năm 2024", "equity"),
            ("Tổng tài sản bình quân của FPT năm 2024", "total_assets"),
            ("Tăng trưởng doanh thu FPT năm 2024", "revenue_growth"),
            ("Tốc độ tăng trưởng doanh thu thuần HPG năm 2023", "revenue_growth"),
        ],
    )
    def test_other_wordings_unchanged(self, question, metric):
        res = resolve_query(question)
        assert res.status == ResolutionStatus.RESOLVED
        assert res.metric == metric

    def test_no_llm_call_through_ask(self, layer3_app):
        app, provider = layer3_app
        before = len(provider.calls)
        response = app.ask(AVERAGE_GROWTH[-1])
        assert len(provider.calls) == before
        assert not answered(response)
        assert response.calculation is None
        assert "bình quân" in response.error_message
