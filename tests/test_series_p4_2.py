"""Plan step P4.2: one company, one catalog item, over several years (layers 1 and 2).

Owner decisions of 2026-11-19:
- Operations: the highest or lowest value (and its year), which year is highest or lowest,
  the arithmetic mean ("trung bình", "bình quân") and the sum ("tổng", "cộng lại") over the
  years the question lists, or over every year of a span ("giai đoạn 2016–2020", "từ năm A
  đến năm B" with an aggregate word), shown as an assumption. The mean of a ratio is the
  mean of the yearly ratios, shown as an assumption.
- No CAGR and no average growth. The new shapes are not offered to the layer-3 LLM prompt.
- Refuse first: a year without a usable fact (missing, conflicting, flagged, unknown unit)
  refuses the whole question with a Vietnamese reason naming the year.
- A tie names no single year (the P4.1 convention), and says so.
- K48, K52e, K53, K49 and the threshold refusals (K51d) are unchanged.

Expected values are hand-computed from the synthetic facts built below.
"""

import hashlib

import pandas as pd
import pytest

from scripts.make_mini_fixture import build_mini_facts
from src.application.models import ErrorCategory, ResponseStatus
from src.application.service import FinRAGApplication
import src.financial.program.executor as executor_module
from src.financial.program.llm_planner import SYSTEM_PROMPT
from src.financial.program.models import Program, ProgramStep, series_operands
from src.financial.program.planner import plan_question
from src.financial.program.verifier import verify_program
from src.financial.result import FinancialResult
from src.financial.verification import CheckStatus

# SHA-256 of the layer-3 system prompt before P4.3 (commit e814a96), unchanged since.
PROMPT_SHA256 = "39cbf8c1b4a9624524b60c02d3cddf5c25607ca1fe7b6a2c86536358394f4fc5"
BN = 1_000_000_000


def _row(template: pd.Series, *, year, line_code, label, value, unit="VND", page=5, row=0, flag=None, ticker="ZQX"):
    doc = f"{ticker}_financial_statements_{year}_consolidated"
    table = f"{doc}_p{page}_t0"
    fact = template.copy()
    fact["fact_id"] = f"{table}_r{row}_c1"
    fact["document_id"] = doc
    fact["ticker"] = ticker
    fact["year"] = year
    fact["page"] = page
    fact["table_id"] = table
    fact["row_id"] = f"{table}_r{row}"
    fact["line_code"] = line_code
    fact["original_label"] = label
    fact["value"] = float(value)
    fact["unit"] = unit
    fact["source_path"] = f"data/external/synthetic/{ticker}/{year}/{doc}/{doc}_extracted.txt"
    fact["period_label"] = "Số cuối năm"
    fact["quality_flag"] = flag
    return fact


REVENUE = "Doanh thu thuần về bán hàng và cung cấp dịch vụ"
NET_INCOME = "Lợi nhuận sau thuế thu nhập doanh nghiệp"


def build_series_facts() -> pd.DataFrame:
    """ZQX consolidated, 2020-2024.

    Net revenue (line 10): 2020 300bn (stored as 300,000 triệu VND), 2021 350bn, 2022 450bn,
    2023 400bn, 2024 500bn (the last two from the mini fixture).
    Net income (line 60): 2020 30bn, 2021 flagged (glued cell), 2022 45bn, 2023 40bn, 2024 50bn.
    Total assets (line 270): 2021 1,000bn (ties with 2024), 2022 900bn, 2023 800bn, 2024 1,000bn.
    Equity (line 400): 2021 unknown unit, 2022 200bn, 2023 350bn, 2024 400bn.
    ZQZ consolidated net revenue 2024: 700bn (a second company for one-period comparisons).
    """
    frame = build_mini_facts()
    frame["quality_flag"] = None
    template = frame.iloc[0]
    rows = [
        _row(template, year=2020, line_code="10", label=REVENUE, value=300_000, unit="triệu VND"),
        _row(template, year=2021, line_code="10", label=REVENUE, value=350 * BN),
        _row(template, year=2022, line_code="10", label=REVENUE, value=450 * BN),
        _row(template, year=2020, line_code="60", label=NET_INCOME, value=30 * BN, row=5),
        _row(template, year=2021, line_code="60", label=NET_INCOME, value=35 * BN, row=5, flag="glued_numeric_cell"),
        _row(template, year=2022, line_code="60", label=NET_INCOME, value=45 * BN, row=5),
        _row(template, year=2021, line_code="270", label="TỔNG CỘNG TÀI SẢN", value=1_000 * BN, page=3),
        _row(template, year=2021, line_code="400", label="VỐN CHỦ SỞ HỮU", value=300_000, unit=None, page=3, row=10),
        _row(template, year=2024, line_code="10", label=REVENUE, value=700 * BN, ticker="ZQZ"),
    ]
    return pd.concat([frame, pd.DataFrame(rows)], ignore_index=True)


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    path = tmp_path_factory.mktemp("series") / "facts.parquet"
    build_series_facts().to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path)


def program_of(question: str) -> Program:
    program = plan_question(question)
    assert program is not None, question
    return program


def final(program: Program) -> ProgramStep:
    return program.step(program.final_step_id)


def lookup_years(program: Program):
    return [step.year for step in program.steps if step.op == "lookup"]


def check(response, name):
    return next(c for c in response.verification.checks if c.name == name)


class TestPlanner:
    def test_highest_value_names_its_year(self):
        program = program_of("Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2022 và 2024 là bao nhiêu?")
        assert final(program).op == "max"
        assert final(program).labels == ["2020", "2022", "2024"]
        assert lookup_years(program) == [2020, 2022, 2024]

    def test_which_year_is_lowest(self):
        program = program_of("Năm nào ZQX có doanh thu thuần thấp nhất trong các năm 2020, 2021 và 2022?")
        assert final(program).op == "argmin"
        assert final(program).labels == ["2020", "2021", "2022"]

    def test_span_is_every_year_and_shown_as_an_assumption(self):
        program = program_of("Doanh thu thuần trung bình của ZQX trong giai đoạn 2020–2024 là bao nhiêu?")
        assert final(program).op == "avg"
        assert lookup_years(program) == [2020, 2021, 2022, 2023, 2024]
        assert any("2020" in note and "2024" in note and "tính cả" in note for note in program.assumptions)

    def test_from_to_with_an_aggregate_word_is_a_span(self):
        program = program_of("Doanh thu thuần cao nhất của ZQX từ năm 2020 đến năm 2022 là bao nhiêu?")
        assert lookup_years(program) == [2020, 2021, 2022]
        assert any("tính cả" in note for note in program.assumptions)

    def test_listed_years_carry_no_span_assumption(self):
        program = program_of("Trung bình doanh thu thuần của ZQX qua các năm 2020, 2022, 2024")
        assert not any("tính cả" in note for note in program.assumptions)

    def test_sum_with_add_up_wording(self):
        program = program_of("Doanh thu thuần của ZQX các năm 2020, 2021 và 2022 cộng lại là bao nhiêu?")
        assert final(program).op == "sum"
        assert lookup_years(program) == [2020, 2021, 2022]

    def test_mean_of_a_ratio_is_the_mean_of_yearly_ratios(self):
        program = program_of("ROE trung bình của ZQX trong các năm 2022, 2023 và 2024 là bao nhiêu?")
        assert final(program).op == "avg"
        assert program.unit == "ratio"
        assert any("trung bình cộng" in note and "từng năm" in note for note in program.assumptions)

    @pytest.mark.parametrize(
        "question",
        [
            # Reversed span.
            "Doanh thu thuần trung bình của ZQX trong giai đoạn 2024–2020 là bao nhiêu?",
            "Doanh thu thuần cao nhất của ZQX từ năm 2024 đến năm 2020 là bao nhiêu?",
            # Compound or average growth stays refused.
            "CAGR doanh thu thuần của ZQX giai đoạn 2020–2024 là bao nhiêu?",
            "Tốc độ tăng trưởng doanh thu thuần bình quân của ZQX giai đoạn 2020–2024 là bao nhiêu?",
            # Threshold and counting questions (K51d).
            "Trong các năm 2020, 2021 và 2022, ZQX có bao nhiêu năm doanh thu thuần lớn hơn 400 tỷ đồng?",
            "Doanh thu thuần của ZQX năm nào trong giai đoạn 2020-2024 lớn hơn 40 tỷ?",
            # Two companies over several years.
            "Doanh thu thuần trung bình của ZQX và ZQY trong các năm 2023 và 2024 là bao nhiêu?",
            # A span written with dates is not read as every year.
            "Tổng tài sản trung bình của ZQX từ đầu năm 2022 đến cuối năm 2024 là bao nhiêu?",
            # Both directions at once.
            "Doanh thu thuần cao nhất và thấp nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?",
            # Year-end balances are added only with a separate sum word (K48).
            "Tổng tài sản của ZQX các năm 2022, 2023 và 2024 là bao nhiêu?",
            # Several items at once.
            "Doanh thu thuần và lợi nhuận sau thuế trung bình của ZQX trong các năm 2022 và 2023",
        ],
    )
    def test_refused_shapes(self, question):
        assert plan_question(question) is None

    def test_add_up_wording_is_a_separate_sum_word_for_balances(self):
        # K48: a balance is summed over years only when the sum word stands apart from the item.
        program = program_of("Tổng tài sản của ZQX các năm 2022, 2023 và 2024 cộng lại là bao nhiêu?")
        assert final(program).op == "sum"

    def test_add_up_wording_does_not_widen_company_sums(self):
        # "cộng lại" is read as a sum only for one company over several years (P4.2 scope).
        assert plan_question("Doanh thu thuần của ZQX và ZQY năm 2024 cộng lại là bao nhiêu?") is None


class TestThroughAsk:
    def test_highest_value_and_its_year(self, app):
        response = app.ask("Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?")
        assert response.status == ResponseStatus.SUCCESS, response.error_message
        assert response.calculation.value == 450 * BN
        assert response.calculation.answer_label == "2022"
        assert check(response, "program_series_years").status == CheckStatus.PASS
        assert check(response, "program_series_kind").status == CheckStatus.PASS
        assert check(response, "program_selection_label").status == CheckStatus.PASS

    def test_lowest_year(self, app):
        response = app.ask("Năm nào ZQX có doanh thu thuần thấp nhất trong các năm 2020, 2021 và 2022?")
        assert response.calculation.answer_label == "2020"
        assert response.calculation.value == 300 * BN

    def test_mean_over_a_span_normalizes_scales_and_cites_every_year(self, app):
        # (300 + 350 + 450 + 400 + 500) / 5 = 400bn; 2020 is stored in millions.
        response = app.ask("Doanh thu thuần trung bình của ZQX trong giai đoạn 2020-2024 là bao nhiêu?")
        assert response.status == ResponseStatus.WARNING, response.error_message
        assert response.calculation.value == pytest.approx(400 * BN)
        assert sorted(e.fiscal_year for e in response.evidence) == [2020, 2021, 2022, 2023, 2024]
        lookup_steps = [s for s in response.trace.steps if s.operation == "identity"]
        assert {s.operand_ids[0] for s in lookup_steps} == {e.fact_id for e in response.evidence}
        assert lookup_steps[0].output_value == 300 * BN
        assert any("tính cả" in w for w in response.verification.warnings)
        assert check(response, "program_series_years").status == CheckStatus.PASS

    def test_sum_over_listed_years(self, app):
        response = app.ask("Tổng doanh thu thuần của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?")
        assert response.calculation.value == pytest.approx(1_100 * BN)
        assert check(response, "program_series_kind").status == CheckStatus.PASS

    def test_mean_of_roe_is_the_mean_of_yearly_ratios(self, app):
        # 2022: 45/200 = 0.225; 2023: 40/350; 2024: 50/400 = 0.125.
        response = app.ask("ROE trung bình của ZQX trong các năm 2022, 2023 và 2024 là bao nhiêu?")
        expected = (0.225 + 40 / 350 + 0.125) / 3
        assert response.status == ResponseStatus.WARNING, response.error_message
        assert response.calculation.value == pytest.approx(expected)
        assert any("trung bình cộng" in w for w in response.verification.warnings)

    def test_missing_year_refuses_and_names_it(self, app):
        response = app.ask("Doanh thu thuần cao nhất của ZQX trong các năm 2019, 2020 và 2021 là bao nhiêu?")
        assert response.status == ResponseStatus.ERROR
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND
        assert "năm 2019" in response.error_message
        assert "2020" not in response.error_message
        assert "No " not in response.error_message  # a Vietnamese reason, not the resolver's English
        assert response.calculation is None

    def test_flagged_year_refuses_and_names_it(self, app):
        response = app.ask("Lợi nhuận sau thuế trung bình của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?")
        assert response.status == ResponseStatus.ERROR
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND
        assert "năm 2021" in response.error_message
        assert "No " not in response.error_message
        assert response.calculation is None

    def test_unknown_unit_year_refuses_and_names_it(self, app):
        response = app.ask("Vốn chủ sở hữu cao nhất của ZQX trong các năm 2021, 2022 và 2023 là bao nhiêu?")
        assert response.status == ResponseStatus.ERROR
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND
        assert "2021" in response.error_message
        assert "đơn vị" in response.error_message
        assert response.calculation is None

    def test_tie_names_no_single_year(self, app):
        response = app.ask("Năm nào ZQX có tổng tài sản cao nhất trong các năm 2021, 2023 và 2024?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.answer_label is None
        assert response.calculation.value == 1_000 * BN
        assert any("bằng nhau" in w and "2021" in w and "2024" in w for w in response.verification.warnings)

    def test_tie_on_the_highest_value_keeps_the_value_and_names_no_year(self, app):
        response = app.ask("Tổng tài sản cao nhất của ZQX trong các năm 2021, 2022 và 2024 là bao nhiêu?")
        assert response.calculation.value == 1_000 * BN
        assert response.calculation.answer_label is None
        assert any("bằng nhau" in w for w in response.verification.warnings)
        assert check(response, "program_selection_label").status == CheckStatus.PASS

    def test_opening_balances_in_a_series_are_prior_year_ends(self, app):
        # Opening 2023 = end 2022 (900bn), opening 2024 = end 2023 (800bn), end 2024 1,000bn.
        response = app.ask("Tổng tài sản trung bình của ZQX tại đầu năm 2023, đầu năm 2024 và cuối năm 2024 là bao nhiêu?")
        assert response.calculation.value == pytest.approx(900 * BN)
        assert sorted(e.fiscal_year for e in response.evidence) == [2022, 2023, 2024]
        assert check(response, "program_series_years").status == CheckStatus.PASS

    def test_forecast_over_a_span_stays_refused(self, app):
        response = app.ask("Dự báo doanh thu thuần trung bình của ZQX giai đoạn 2025–2027 là bao nhiêu?")
        assert response.status == ResponseStatus.ERROR
        assert response.calculation is None


def _result_for(program: Program, app: FinRAGApplication) -> FinancialResult:
    return app.program_executor.run(program)


class TestVerifier:
    def test_dropped_year_fails_the_series_years_check(self, app):
        question = "Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?"
        shorter = program_of("Doanh thu thuần cao nhất của ZQX trong các năm 2020 và 2022 là bao nhiêu?")
        verdict = verify_program(shorter, _result_for(shorter, app), question)
        years = next(c for c in verdict.checks if c.check_name == "program_series_years")
        assert years.status == CheckStatus.FAIL
        assert verdict.status.value == "REJECTED"

    def test_span_years_are_read_from_the_question(self, app):
        question = "Doanh thu thuần trung bình của ZQX trong giai đoạn 2020-2024 là bao nhiêu?"
        ends_only = program_of("Doanh thu thuần trung bình của ZQX qua các năm 2020 và 2024")
        verdict = verify_program(ends_only, _result_for(ends_only, app), question)
        years = next(c for c in verdict.checks if c.check_name == "program_series_years")
        assert years.status == CheckStatus.FAIL

    def test_wrong_kind_fails(self, app):
        question = "Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?"
        mean = program_of("Doanh thu thuần trung bình của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?")
        verdict = verify_program(mean, _result_for(mean, app), question)
        kind = next(c for c in verdict.checks if c.check_name == "program_series_kind")
        assert kind.status == CheckStatus.FAIL
        assert verdict.status.value == "REJECTED"

    def test_wrong_direction_fails(self, app):
        question = "Doanh thu thuần thấp nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?"
        highest = program_of("Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?")
        verdict = verify_program(highest, _result_for(highest, app), question)
        kind = next(c for c in verdict.checks if c.check_name == "program_series_kind")
        assert kind.status == CheckStatus.FAIL

    def test_kind_not_named_is_not_run(self, app):
        program = program_of("Trung bình doanh thu thuần của ZQX qua các năm 2020, 2022")
        verdict = verify_program(program, _result_for(program, app), "Doanh thu thuần của ZQX các năm 2020, 2022")
        kind = next(c for c in verdict.checks if c.check_name == "program_series_kind")
        assert kind.status == CheckStatus.NOT_RUN

    def test_wrong_year_label_fails(self, app):
        program = program_of("Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?")
        step = final(program)
        swapped = step.model_copy(update={"labels": ["2021", "2020", "2022"]})
        tampered = program.model_copy(update={"steps": [*program.steps[:-1], swapped]})
        question = "Doanh thu thuần cao nhất của ZQX trong các năm 2020, 2021 và 2022 là bao nhiêu?"
        verdict = verify_program(tampered, _result_for(tampered, app), question)
        facts = next(c for c in verdict.checks if c.check_name == "program_selection_label_facts")
        assert facts.status == CheckStatus.FAIL

    def test_company_comparison_gets_no_series_checks(self, app):
        question = "Công ty nào có doanh thu thuần cao hơn năm 2024, ZQX hay ZQZ?"
        program = program_of(question)
        verdict = verify_program(program, _result_for(program, app), question)
        assert not any(c.check_name.startswith("program_series") for c in verdict.checks)


class TestLayer3IsUnchanged:
    def test_prompt_is_unchanged(self):
        assert hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest() == PROMPT_SHA256


# --- Cross-vendor review of P4.2 (round 1), findings 1-3 ------------------------------------

REPEATED_EQUITY = "Vốn chủ sở hữu trung bình của ZQX tại cuối năm 2021, đầu năm 2022 và cuối năm 2023 là bao nhiêu?"
REPEATED_ASSETS = "Tổng tài sản trung bình của ZQX tại cuối năm 2021, đầu năm 2022 và cuối năm 2023 là bao nhiêu?"


class TestRepeatedBalanceDate:
    """Finding 1: "cuối năm 2021" and "đầu năm 2022" are one balance. Such a series is
    refused with a Vietnamese reason, and it never skips the gap and unit guards."""

    def test_a_repeated_balance_date_is_still_a_series(self):
        program = program_of(REPEATED_ASSETS)
        assert lookup_years(program) == [2021, 2021, 2023]
        assert series_operands(program) is not None

    def test_a_composite_item_of_one_year_is_not_a_series(self):
        program = program_of("Nợ vay của ZQX năm 2024 là bao nhiêu?")
        assert final(program).op == "sum"
        assert series_operands(program) is None

    @pytest.mark.parametrize("question", [REPEATED_EQUITY, REPEATED_ASSETS])
    def test_ask_refuses_and_names_the_repeated_balance(self, app, question):
        response = app.ask(question)
        assert response.status == ResponseStatus.ERROR
        assert response.error_category == ErrorCategory.USER_INPUT_ERROR
        assert response.calculation is None
        assert "cuối năm 2021" in response.error_message
        assert "đầu năm 2022" in response.error_message
        assert "No " not in response.error_message

    def test_executor_refuses_before_it_averages_an_unknown_unit(self, app):
        # End 2021 equity has no unit; it must never be averaged (Codex probe).
        with pytest.raises(executor_module.SeriesPeriodError):
            app.program_executor.run(program_of(REPEATED_EQUITY))

    def test_verifier_rejects_a_repeated_balance_even_without_the_executor_guard(self, app, monkeypatch):
        program = program_of(REPEATED_EQUITY)
        # The old executor path: no series guard at all.
        monkeypatch.setattr(executor_module, "series_operands", lambda _program: None)
        result = app.program_executor.run(program)
        verdict = verify_program(program, result, REPEATED_EQUITY)
        statuses = {c.check_name: c.status for c in verdict.checks}
        assert statuses["program_series_periods"] == CheckStatus.FAIL
        assert statuses["program_series_units"] == CheckStatus.FAIL
        assert verdict.status.value == "REJECTED"


OPENING_AND_CLOSING = "Tổng tài sản cao nhất của ZQX tại đầu năm 2024 và cuối năm 2024 là bao nhiêu?"


class TestPeriodPointLabels:
    """Finding 2: the opening and the closing balance of one year are named apart."""

    def test_labels_keep_the_period_point(self):
        program = program_of(OPENING_AND_CLOSING)
        assert final(program).labels == ["đầu năm 2024", "cuối năm 2024"]
        assert lookup_years(program) == [2023, 2024]

    def test_the_answer_names_the_balance_date(self, app):
        # Opening 2024 = end 2023 (800bn); end 2024 = 1,000bn.
        response = app.ask(OPENING_AND_CLOSING.replace("cao nhất", "thấp nhất"))
        assert response.calculation.value == 800 * BN
        assert response.calculation.answer_label == "đầu năm 2024"
        assert check(response, "program_selection_label_facts").status == CheckStatus.PASS

    def test_a_tie_names_both_balance_dates(self, app):
        # Opening 2022 = end 2021 (1,000bn) = end 2024.
        response = app.ask("Tổng tài sản cao nhất của ZQX tại đầu năm 2022 và cuối năm 2024 là bao nhiêu?")
        assert response.calculation.value == 1_000 * BN
        assert response.calculation.answer_label is None
        assert any(
            "bằng nhau" in w and "đầu năm 2022" in w and "cuối năm 2024" in w for w in response.verification.warnings
        )

    def test_verifier_fails_labels_that_drop_the_period_point(self, app):
        program = program_of(OPENING_AND_CLOSING)
        year_only = final(program).model_copy(update={"labels": ["2024", "2024"]})
        tampered = program.model_copy(update={"steps": [*program.steps[:-1], year_only]})
        verdict = verify_program(tampered, _result_for(tampered, app), OPENING_AND_CLOSING)
        facts = next(c for c in verdict.checks if c.check_name == "program_selection_label_facts")
        assert facts.status == CheckStatus.FAIL
        assert verdict.status.value == "REJECTED"

    def test_verifier_fails_an_opening_label_the_question_does_not_name(self, app):
        question = "Tổng tài sản cao nhất của ZQX tại cuối năm 2023 và cuối năm 2024 là bao nhiêu?"
        program = program_of(question)
        renamed = final(program).model_copy(update={"labels": ["đầu năm 2024", "2024"]})
        tampered = program.model_copy(update={"steps": [*program.steps[:-1], renamed]})
        verdict = verify_program(tampered, _result_for(tampered, app), question)
        facts = next(c for c in verdict.checks if c.check_name == "program_selection_label_facts")
        assert facts.status == CheckStatus.FAIL


class TestSumCueOutsideItemNames:
    """Finding 3: "tổng" inside an item name ("Tổng tài sản"), or right before a balance's name
    (K48), does not ask to add the years."""

    @pytest.mark.parametrize(
        "question, injected",
        [
            (
                "Tổng tài sản của ZQX các năm 2022, 2023 và 2024 là bao nhiêu?",
                "Tổng tài sản của ZQX các năm 2022, 2023 và 2024 cộng lại là bao nhiêu?",
            ),
            (
                "Tổng vốn chủ sở hữu của ZQX các năm 2023 và 2024 là bao nhiêu?",
                "Vốn chủ sở hữu của ZQX các năm 2023 và 2024 cộng lại là bao nhiêu?",
            ),
        ],
    )
    def test_an_injected_sum_of_balances_is_rejected(self, app, question, injected):
        assert plan_question(question) is None  # K48
        program = program_of(injected)
        assert final(program).op == "sum"
        verdict = verify_program(program, _result_for(program, app), question)
        kind = next(c for c in verdict.checks if c.check_name == "program_series_kind")
        assert kind.status == CheckStatus.FAIL
        assert verdict.status.value == "REJECTED"

    def test_a_separate_sum_word_still_passes(self, app):
        question = "Tổng tài sản của ZQX các năm 2022, 2023 và 2024 cộng lại là bao nhiêu?"
        program = program_of(question)
        verdict = verify_program(program, _result_for(program, app), question)
        kind = next(c for c in verdict.checks if c.check_name == "program_series_kind")
        assert kind.status == CheckStatus.PASS
