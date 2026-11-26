"""K49: profit paid to owners and profit of or from investees are not the company's net income.

These wordings name an item other than Lợi nhuận sau thuế; no catalog line holds them, so
they are refused before both planners (no template plan, no LLM call), like the out-of-scope
requests. Legitimate profit wordings keep their behaviour.
"""

import pytest

from src.application.models import ErrorCategory, ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.resolution import ResolutionStatus, resolve_query

# Probes of 2026-11-27 (main f4eb428): each was answered with FPT's net income, VERIFIED.
PROBES = [
    "Lợi nhuận chia cho các cổ đông của FPT năm 2024 là bao nhiêu?",
    "Lợi nhuận của công ty liên kết của FPT năm 2024 là bao nhiêu?",
    "Chia lợi nhuận cho cổ đông của FPT năm 2024 là bao nhiêu?",
    "Lợi nhuận từ công ty con của FPT năm 2024 là bao nhiêu?",
    "Lợi nhuận trả cổ tức của FPT năm 2024 là bao nhiêu?",
]

# Same family, other spellings (the earlier K49 wordings are now refused the same way).
FAMILY = [
    "Lợi nhuận từ công ty liên doanh, liên kết của FPT năm 2024 là bao nhiêu?",
    "Lợi nhuận trong công ty liên kết của FPT năm 2024",
    "Lợi nhuận trả cho chủ sở hữu của FPT năm 2024",
    "Lợi nhuận đã chia cho cổ đông của FPT năm 2024",
    "Lợi nhuận phân phối cho cổ đông của FPT năm 2024",
    "Lợi nhuận sau thuế của các công ty con của FPT năm 2024",
    "Lợi nhuận được chia cho các chủ sở hữu của FPT năm 2024",
    "Phân phối lợi nhuận cho các cổ đông của FPT năm 2024",
    "Lợi nhuận dùng để chi trả cổ tức của FPT năm 2024",
    "Lợi nhuận từ liên doanh của FPT năm 2024",
]


class SpyPlanner:
    """Stands in for the layer-3 planner and records every call."""

    def __init__(self):
        self.calls = []

    def plan(self, question):
        self.calls.append(question)
        raise AssertionError(f"layer 3 was asked: {question}")


@pytest.fixture(scope="module")
def spy_app():
    spy = SpyPlanner()
    return FinRAGApplication(llm_planner=spy), spy


@pytest.mark.parametrize("question", PROBES + FAMILY)
def test_profit_lookalike_is_a_terminal_refusal(question):
    res = resolve_query(question)
    assert res.status == ResolutionStatus.UNSUPPORTED, f"{question} -> {res.status.value} {res.metric}"
    assert res.metric is None
    assert res.is_terminal_refusal
    assert "lợi nhuận" in res.reason.lower() and "không phải" in res.reason


@pytest.mark.parametrize("question", PROBES + FAMILY)
def test_app_refuses_profit_lookalike_without_any_planner(spy_app, question):
    app, spy = spy_app
    spy.calls.clear()
    response = app.ask(question)
    assert response.status == ResponseStatus.ERROR
    assert response.error_category == ErrorCategory.USER_INPUT_ERROR
    assert response.calculation is None and not response.evidence
    assert response.planner is None  # neither the template planner nor layer 3 ran
    assert spy.calls == []
    assert "Lợi nhuận sau thuế" in response.error_message


@pytest.mark.parametrize(
    "question, metric",
    [
        ("Lợi nhuận sau thuế của cổ đông công ty mẹ FPT năm 2024", "net_income"),
        ("Lợi nhuận sau thuế thuộc về cổ đông của công ty mẹ của FPT năm 2024 là bao nhiêu?", "net_income"),
        ("Lợi nhuận sau thuế của cổ đông của công ty mẹ FPT năm 2024", "net_income"),
        ("Lợi nhuận sau thuế của FPT năm 2024", "net_income"),
        ("Lợi nhuận thuần của FPT năm 2024", "net_income"),
        ("Lợi nhuận sau thuế của VCB năm 2024", "net_income"),
    ],
)
def test_legitimate_profit_wordings_still_resolve(question, metric):
    res = resolve_query(question)
    assert res.status == ResolutionStatus.RESOLVED
    assert res.metric == metric
    assert not res.is_terminal_refusal


@pytest.mark.parametrize(
    "question",
    [
        # Handed to the program layer, which answers them from their own catalog lines.
        "Lợi nhuận trước thuế của FPT năm 2024",
        "Đầu tư vào công ty liên kết của FPT năm 2024",
        "Đầu tư vào công ty liên doanh, liên kết của FPT năm 2024",
        "Đầu tư vào công ty con của FPT riêng năm 2024",
        "Lợi nhuận sau thuế chưa phân phối của FPT năm 2024",
        # A formula in the question is not a distribution to owners.
        "ROE của FPT năm 2024, tính bằng lợi nhuận sau thuế chia cho vốn chủ sở hữu",
        "Lợi nhuận chia cho vốn chủ sở hữu của FPT năm 2024",
        # The parent and its subsidiaries together is the consolidated company.
        "Lợi nhuận sau thuế của công ty mẹ và các công ty con của FPT năm 2024",
    ],
)
def test_other_wordings_are_not_refused_before_the_planners(question):
    assert not resolve_query(question).is_terminal_refusal


@pytest.mark.requires_full_data
@pytest.mark.parametrize(
    "question, line_code",
    [
        ("Lợi nhuận trước thuế của FPT năm 2024", "50"),
        ("Đầu tư vào công ty liên doanh, liên kết của FPT năm 2024", "252"),
        ("Lợi nhuận sau thuế chưa phân phối của FPT năm 2024", "421"),
    ],
)
def test_program_layer_still_answers_catalog_lines(spy_app, question, line_code):
    app, spy = spy_app
    spy.calls.clear()
    response = app.ask(question)
    assert response.status in (ResponseStatus.SUCCESS, ResponseStatus.WARNING)
    assert {e.line_code for e in response.evidence} == {line_code}
    assert spy.calls == []


@pytest.mark.requires_full_data
def test_parent_share_of_profit_keeps_its_answer(spy_app):
    app, _ = spy_app
    # Behaviour kept as it was before this change (whether "công ty mẹ" here should mean the
    # separate report is K50's question, not this one's).
    response = app.ask("Lợi nhuận sau thuế của cổ đông công ty mẹ FPT năm 2024")
    assert response.status == ResponseStatus.SUCCESS
    assert response.calculation.metric == "net_income"
    assert response.planner is None


@pytest.mark.requires_full_data
def test_bank_profit_after_tax_is_still_answered(spy_app):
    app, _ = spy_app
    response = app.ask("Lợi nhuận sau thuế của VCB năm 2024")
    assert response.status == ResponseStatus.SUCCESS
    assert response.calculation.value == 33_853_117_000_000.0
