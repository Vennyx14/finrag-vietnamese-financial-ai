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
from src.financial.program.llm_planner import SYSTEM_PROMPT
from src.financial.program.planner import RANGE_ASSUMPTION_MARK, plan_question
from src.financial.resolution import named_other_item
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
        # ZQB 2024: interest expense only.
        _row("ZQB", 0, "23", "Trong đó: Chi phí lãi vay", 5 * BN, 2024),
        # ZQC 2024: no long-term borrowings line.
        _row("ZQC", 0, "320", "Vay ngắn hạn", 70 * BN, 2024),
    ]
    path = tmp_path_factory.mktemp("p4_5") / "facts.parquet"
    pd.concat([build_mini_facts(), pd.DataFrame(rows)], ignore_index=True).to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path)


def answered(response):
    return response.status in (ResponseStatus.SUCCESS, ResponseStatus.WARNING)


def item_checks(response):
    return {c.name: c.status for c in response.verification.checks if c.name.startswith("program_fact_item")}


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
