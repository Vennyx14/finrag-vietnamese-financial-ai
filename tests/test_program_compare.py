"""P4.1 and K42: which of two companies is higher or lower on one item in one period.

Expected values are hand-computed from scripts/make_mini_fixture.py plus the rows added
below. ZQY's revenue is stated in millions, so its raw cell (700,000) is smaller than
ZQX's (500,000,000,000) while its amount (700bn) is larger: the comparison must use
normalized values.
"""

from pathlib import Path

import pandas as pd
import pytest

from scripts.make_mini_fixture import build_mini_facts
from src.application.models import CalculationDTO, ErrorCategory, ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.program.grounding import gate_reason
from src.financial.program.planner import NO_DIRECTION_ASSUMPTION, plan_question
from src.financial.program.verifier import verify_program

PARQUET_PATH = Path(__file__).resolve().parent.parent / "data" / "processed" / "financial_facts.parquet"

YEAR_SELECTION = "Năm nào ZQX có doanh thu thuần cao nhất trong các năm 2023, 2024?"
BOTH_DIRECTIONS = YEAR_SELECTION.replace("cao nhất", "cao nhất và thấp nhất")


def _row(ticker, row, line_code, label, value, unit):
    doc = f"{ticker}_financial_statements_2024_consolidated"
    table = f"{doc}_p9_t0"
    return {
        "fact_id": f"{table}_r{row}_c1",
        "document_id": doc,
        "ticker": ticker,
        "year": 2024,
        "statement_scope": "consolidated",
        "page": 9,
        "table_id": table,
        "row_id": f"{table}_r{row}",
        "line_code": line_code,
        "original_label": label,
        "canonical_metric": None,
        "value": float(value),
        "unit": unit,
        "currency": "VND",
        "source_path": f"data/external/synthetic/{ticker}/2024/{doc}/{doc}_extracted.txt",
        "period_label": "Số cuối năm",
    }


def test_both_directions_are_refused_by_template(app):
    assert app.ask(BOTH_DIRECTIONS).status == ResponseStatus.ERROR


def test_ratio_request_with_both_directions_is_refused(app):
    question = "Tỷ lệ nợ phải trả trên tổng tài sản cao nhất và thấp nhất của ZQX năm 2024"
    assert app.ask(question).status == ResponseStatus.ERROR


def test_verifier_fails_if_selection_answering_both_directions_chooses_one(app):
    program = plan_question(YEAR_SELECTION)
    result = app.program_executor.run(program)
    verification = verify_program(program, result, BOTH_DIRECTIONS)
    checks = {check.check_name: check.status.value for check in verification.checks}
    assert checks["program_selection_direction"] == "FAIL"


def test_verifier_rejects_a_closing_year_shifted_by_one(app):
    program = plan_question(YEAR_SELECTION)
    final = program.steps[-1].model_copy(update={"labels": ["2024", "2025"]})
    shifted = program.model_copy(update={"steps": [*program.steps[:-1], final]})
    verification = verify_program(shifted, app.program_executor.run(shifted), YEAR_SELECTION)
    checks = {check.check_name: check.status.value for check in verification.checks}
    assert checks["program_selection_label_facts"] == "FAIL"


@pytest.mark.parametrize("periods", ["đầu năm 2024 và đầu năm 2025", "tại ngày 01/01/2024 và 01/01/2025"])
def test_opening_years_use_the_previous_closing_fact(app, periods):
    response = app.ask(f"Năm nào ZQX có tổng tài sản cao nhất {periods}?")
    checks = {check.name: check.status for check in response.verification.checks}
    assert checks["program_selection_label_facts"] == "PASS"
    assert checks["program_question_years"] == "PASS"


@pytest.mark.parametrize(
    "question",
    [
        "Doanh thu thuần ZQX năm 2024 có lớn hơn 50.000 tỷ không?",
        "Doanh thu thuần ZQX năm 2024 có dưới 2024 tỷ không?",
        "Doanh thu thuần ZQX năm 2024 trên 50.000 tỷ không?",
        "Doanh thu thuần ZQX năm 2024 > 50.000 tỷ không?",
    ],
)
def test_numeric_yes_no_comparisons_are_refused(app, question):
    response = app.ask(question)
    assert response.status == ResponseStatus.ERROR
    assert response.error_category == ErrorCategory.USER_INPUT_ERROR
    assert response.resolution.status == "unsupported"
    assert "ngưỡng" in response.error_message


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    extra = pd.DataFrame(
        [
            # 700,000 million = 700bn, above ZQX's 500bn.
            _row("ZQY", 0, "10", "Doanh thu thuần về bán hàng và cung cấp dịch vụ", 700_000, "triệu VND"),
            # 1,000,000 million = 1,000bn, equal to ZQX's total assets.
            _row("ZQY", 1, "270", "TỔNG CỘNG TÀI SẢN", 1_000_000, "triệu VND"),
            # No unit: the scale is unknown, so the amount cannot be compared.
            _row("ZQY", 2, "300", "NỢ PHẢI TRẢ", 600, None),
            # Per-share amounts in đồng per share.
            _row("ZQX", 50, "70", "Lãi cơ bản trên cổ phiếu", 3_903, "VND"),
            _row("ZQY", 3, "70", "Lãi cơ bản trên cổ phiếu", 2_500, "VND"),
            # Losses: -30bn (in millions) and -80bn; the bigger loss is the lower value.
            _row("ZQY", 4, "60", "Lợi nhuận sau thuế thu nhập doanh nghiệp", -30_000, "triệu VND"),
            _row("ZQV", 0, "60", "Lợi nhuận sau thuế thu nhập doanh nghiệp", -80_000_000_000, "VND"),
            # Cost of goods sold, one printed negative: compared by magnitude, 300bn > 200bn.
            _row("ZQX", 51, "11", "Giá vốn hàng bán", -300_000_000_000, "VND"),
            _row("ZQY", 5, "11", "Giá vốn hàng bán", 200_000, "triệu VND"),
        ]
    )
    path = tmp_path_factory.mktemp("compare") / "facts.parquet"
    pd.concat([build_mini_facts(), extra], ignore_index=True).to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path)


def ops(program):
    return [step.op for step in program.steps]


def check(response, name):
    return next(c for c in response.verification.checks if c.name == name)


class TestPlanner:
    @pytest.mark.parametrize(
        "question, final_op",
        [
            ("Công ty nào có doanh thu thuần cao hơn năm 2024, ZQX hay ZQY?", "argmax"),
            ("Giữa ZQX và ZQY, công ty nào có doanh thu thuần lớn hơn trong năm 2024?", "argmax"),
            ("Giữa ZQX và ZQY, công ty nào có doanh thu thuần thấp hơn năm 2024?", "argmin"),
            ("So sánh doanh thu thuần của ZQX và ZQY năm 2024", "argmax"),
            ("So sánh doanh thu thuần của ZQX và ZQY năm 2024, công ty nào thấp hơn?", "argmin"),
        ],
    )
    def test_two_company_comparison_selects_a_company(self, question, final_op):
        program = plan_question(question)
        assert ops(program) == ["lookup", "lookup", final_op]
        assert program.steps[-1].labels == ["ZQX", "ZQY"]

    @pytest.mark.parametrize(
        "word, final_op",
        [
            ("cao hơn", "argmax"),
            ("lớn hơn", "argmax"),
            ("nhiều hơn", "argmax"),
            ("thấp hơn", "argmin"),
            ("nhỏ hơn", "argmin"),
            ("bé hơn", "argmin"),
            ("ít hơn", "argmin"),
        ],
    )
    def test_each_direction_word(self, word, final_op):
        program = plan_question(f"Công ty nào có doanh thu thuần {word} năm 2024, ZQX hay ZQY?")
        assert program.steps[-1].op == final_op

    def test_compare_without_direction_records_its_assumption(self):
        program = plan_question("So sánh doanh thu thuần của ZQX và ZQY năm 2024")
        assert NO_DIRECTION_ASSUMPTION in program.assumptions
        directed = plan_question("Công ty nào có doanh thu thuần cao hơn năm 2024, ZQX hay ZQY?")
        assert NO_DIRECTION_ASSUMPTION not in directed.assumptions

    @pytest.mark.parametrize(
        "question",
        [
            "Chênh lệch doanh thu thuần của ZQX và ZQY năm 2024",
            "Năm 2024, doanh thu thuần của ZQX cao hơn ZQY bao nhiêu tỷ đồng?",
        ],
    )
    def test_difference_wording_keeps_the_difference(self, question):
        assert ops(plan_question(question)) == ["lookup", "lookup", "diff"]

    @pytest.mark.parametrize(
        "question",
        [
            # Two asks at once: which one, and by how much.
            "Công ty nào có doanh thu thuần cao hơn năm 2024 và cao hơn bao nhiêu, ZQX hay ZQY?",
            "Công ty nào có chênh lệch doanh thu thuần cao hơn năm 2024, ZQX hay ZQY?",
            # Out of scope: years instead of companies, three companies, several periods.
            "Năm nào ZQX có doanh thu thuần cao hơn, 2023 hay 2024?",
            "Công ty nào có doanh thu thuần cao hơn năm 2024, ZQX, ZQY hay ZQT?",
            "So sánh doanh thu thuần của ZQX và ZQY năm 2023 và 2024",
            # Both directions named.
            "Công ty nào có doanh thu thuần cao hơn hay thấp hơn năm 2024, ZQX hay ZQY?",
            # A threshold or a multiple is not a choice between the two companies.
            "Công ty nào có doanh thu thuần lớn hơn 200.000 tỷ đồng năm 2024, ZQX hay ZQY?",
            "So sánh doanh thu thuần của ZQX và ZQY năm 2024 với mức 200.000 tỷ đồng",
            "Công ty nào có doanh thu thuần cao hơn 2 lần năm 2024, ZQX hay ZQY?",
            # Which year, written without "hay"; and which company plus by how much.
            "Năm nào ZQX có doanh thu thuần cao hơn giữa 2023 và 2024?",
            "Công ty nào có doanh thu thuần cao hơn năm 2024 giữa ZQX và ZQY, và cao hơn bao nhiêu?",
        ],
    )
    def test_other_comparisons_get_no_program(self, question):
        assert plan_question(question) is None

    def test_layer3_gate_is_unchanged_for_compare_wording(self):
        # "so sánh" is read by the template planner only; layer 3 still treats it as unexplained.
        assert gate_reason("So sánh doanh thu thuần của ZQX, ZQY và ZQT năm 2024") == "unexplained_words"


class TestThroughAsk:
    def test_higher_company_is_named_with_both_values_as_evidence(self, app):
        response = app.ask("Công ty nào có doanh thu thuần cao hơn năm 2024, ZQX hay ZQY?")
        assert response.status == ResponseStatus.SUCCESS
        assert response.calculation.answer_label == "ZQY"
        assert response.calculation.value == 700_000_000_000.0
        assert sorted(e.ticker for e in response.evidence) == ["ZQX", "ZQY"]
        assert [s.output_value for s in response.trace.steps[:2]] == [500_000_000_000.0, 700_000_000_000.0]
        assert check(response, "program_selection_label").status == "PASS"

    def test_lower_company(self, app):
        response = app.ask("Giữa ZQX và ZQY, công ty nào có doanh thu thuần thấp hơn năm 2024?")
        assert response.calculation.answer_label == "ZQX"
        assert response.calculation.value == 500_000_000_000.0

    def test_compare_wording(self, app):
        response = app.ask("So sánh doanh thu thuần của ZQX và ZQY năm 2024")
        assert response.calculation.answer_label == "ZQY"

    def test_equal_values_name_no_company(self, app):
        response = app.ask("Công ty nào có tổng tài sản lớn hơn năm 2024, ZQX hay ZQY?")
        assert response.status == ResponseStatus.WARNING
        assert response.calculation.answer_label is None
        assert any("bằng nhau" in warning for warning in response.verification.warnings)
        assert check(response, "program_selection_label").status == "PASS"

    def test_unknown_unit_is_refused(self, app):
        response = app.ask("Công ty nào có nợ phải trả cao hơn năm 2024, ZQX hay ZQY?")
        assert response.status == ResponseStatus.ERROR
        assert response.error_category == ErrorCategory.DATA_NOT_FOUND
        assert "đơn vị" in response.error_message.lower()
        assert response.calculation is None

    def test_per_share_amounts_compare_in_dong_per_share(self, app):
        response = app.ask("Công ty nào có EPS cao hơn năm 2024, ZQX hay ZQY?")
        assert response.calculation.answer_label == "ZQX"
        assert response.calculation.value == 3_903.0
        assert response.calculation.unit == "VND/share"
        assert response.calculation.formatted_value == "3.903 đồng/cổ phiếu"

    def test_compare_without_direction_shows_its_assumption(self, app):
        response = app.ask("So sánh doanh thu thuần của ZQX và ZQY năm 2024")
        assert response.status == ResponseStatus.WARNING
        assert NO_DIRECTION_ASSUMPTION in response.verification.warnings
        assert check(response, "program_selection_direction").status == "NOT_RUN"

    def test_losses_compare_by_signed_value(self, app):
        lower = app.ask("Giữa ZQY và ZQV, công ty nào có lợi nhuận sau thuế thấp hơn năm 2024?")
        assert lower.calculation.answer_label == "ZQV"
        assert lower.calculation.value == -80_000_000_000.0
        higher = app.ask("Giữa ZQY và ZQV, công ty nào có lợi nhuận sau thuế cao hơn năm 2024?")
        assert higher.calculation.answer_label == "ZQY"
        assert higher.calculation.value == -30_000_000_000.0

    def test_expense_compares_by_magnitude(self, app):
        response = app.ask("Công ty nào có giá vốn hàng bán cao hơn năm 2024, ZQX hay ZQY?")
        assert response.calculation.answer_label == "ZQX"
        assert response.calculation.value == 300_000_000_000.0
        assert sorted(e.value for e in response.evidence) == [-300_000_000_000.0, 200_000.0]

    def test_difference_wording_still_returns_the_signed_difference(self, app):
        response = app.ask("Chênh lệch doanh thu thuần của ZQX và ZQY năm 2024")
        assert response.calculation.value == -200_000_000_000.0
        assert response.calculation.answer_label is None


class TestVerifier:
    QUESTION = "Công ty nào có doanh thu thuần cao hơn năm 2024, ZQX hay ZQY?"

    def test_wrong_company_is_rejected_even_with_the_right_value(self, app):
        program = plan_question(self.QUESTION)
        result = app.program_executor.run(program)
        tampered = result.model_copy(update={"answer_label": "ZQX"})
        verdict = verify_program(program, tampered, self.QUESTION)
        assert verdict.status.value == "REJECTED"
        label = next(c for c in verdict.checks if c.check_name == "program_selection_label")
        assert label.status.value == "FAIL"

    def test_a_winner_named_for_equal_values_is_rejected(self, app):
        question = "Công ty nào có tổng tài sản lớn hơn năm 2024, ZQX hay ZQY?"
        program = plan_question(question)
        result = app.program_executor.run(program)
        tampered = result.model_copy(update={"answer_label": "ZQX", "warnings": []})
        assert verify_program(program, tampered, question).status.value == "REJECTED"

    def test_direction_is_read_from_the_question(self, app):
        # A program that picks the higher value for a question asking for the lower one.
        program = plan_question(self.QUESTION)
        result = app.program_executor.run(program)
        question = "Công ty nào có doanh thu thuần thấp hơn năm 2024, ZQX hay ZQY?"
        verdict = verify_program(program, result, question)
        direction = next(c for c in verdict.checks if c.check_name == "program_selection_direction")
        assert direction.status.value == "FAIL"
        assert verdict.status.value == "REJECTED"

    def test_direction_passes_when_it_matches(self, app):
        # A PASS only says the direction word and the operation agree, not that the answer is right.
        program = plan_question(self.QUESTION)
        verdict = verify_program(program, app.program_executor.run(program), self.QUESTION)
        direction = next(c for c in verdict.checks if c.check_name == "program_selection_direction")
        assert direction.status.value == "PASS"

    def test_labels_must_name_the_facts_under_their_operands(self, app):
        program = plan_question(self.QUESTION)
        final = program.steps[-1]
        swapped = program.model_copy(
            update={"steps": program.steps[:-1] + [final.model_copy(update={"labels": ["ZQY", "ZQX"]})]}
        )
        # The executor names the label of the larger operand, which the swap made wrong.
        result = app.program_executor.run(swapped)
        assert result.answer_label == "ZQX"
        verdict = verify_program(swapped, result, self.QUESTION)
        facts = next(c for c in verdict.checks if c.check_name == "program_selection_label_facts")
        assert facts.status.value == "FAIL"
        assert verdict.status.value == "REJECTED"

    def test_unknown_unit_input_is_rejected(self, app):
        program = plan_question(self.QUESTION)
        result = app.program_executor.run(program)
        unknown = result.inputs[1].model_copy(update={"unit_status": "unknown"})
        tampered = result.model_copy(update={"inputs": [result.inputs[0], unknown]})
        verdict = verify_program(program, tampered, self.QUESTION)
        units = next(c for c in verdict.checks if c.check_name == "program_selection_units")
        assert units.status.value == "FAIL"
        assert verdict.status.value == "REJECTED"


def test_ui_shows_the_selected_company():
    from ui.theme import _selection_html

    calc = CalculationDTO(
        metric="Công ty có Doanh thu thuần cao hơn",
        display_name="Công ty có Doanh thu thuần cao hơn",
        operation="program",
        formula="#2=argmax(#0, #1)",
        formatted_value="₫700.00B",
        raw_value_display="700,000,000,000 VND",
        unit="VND",
        answer_label="ZQY",
    )
    assert "ZQY" in _selection_html(calc)
    assert _selection_html(calc.model_copy(update={"answer_label": None})) == ""


@pytest.mark.skipif(not PARQUET_PATH.exists(), reason="needs data/processed/financial_facts.parquet")
class TestK42RealData:
    @pytest.fixture(scope="class")
    def real_app(self):
        return FinRAGApplication()

    def test_which_company_is_higher_is_not_answered_with_a_difference(self, real_app):
        # K42: this was answered "Chênh lệch Doanh thu thuần: -₫76.01T" (FPT minus HPG).
        response = real_app.ask("Công ty nào có doanh thu thuần cao hơn năm 2024, FPT hay HPG?")
        assert response.status in (ResponseStatus.SUCCESS, ResponseStatus.WARNING)
        assert not response.calculation.metric.startswith("Chênh lệch")
        assert response.calculation.answer_label == "HPG"
        assert sorted(e.ticker for e in response.evidence) == ["FPT", "HPG"]

    @pytest.mark.parametrize(
        "question",
        [
            "Công ty nào có doanh thu thuần lớn hơn 200.000 tỷ đồng năm 2024, FPT hay HPG?",
            "So sánh doanh thu thuần của FPT và HPG năm 2024 với mức 200.000 tỷ đồng",
            "Công ty nào có doanh thu thuần cao hơn 2 lần năm 2024, FPT hay HPG?",
        ],
    )
    def test_threshold_questions_are_refused(self, real_app, question):
        assert real_app.ask(question).status == ResponseStatus.ERROR

    def test_plain_difference_is_kept(self, real_app):
        response = real_app.ask("Chênh lệch doanh thu thuần của FPT và HPG năm 2024")
        assert response.calculation.metric.startswith("Chênh lệch")
