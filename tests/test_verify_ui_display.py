"""Presentation regressions through the Streamlit entry point."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.application.service import FinRAGApplication


def _run_app(question: str, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setattr("src.application.service.create_application", FinRAGApplication)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py")
    app.session_state["current_query"] = question
    app.run(timeout=30)
    assert not app.exception
    return app


@pytest.mark.requires_full_data
def test_growth_formula_uses_fiscal_periods_for_operands_and_divisor(monkeypatch):
    app = _run_app("Tăng trưởng doanh thu FPT năm 2024", monkeypatch)
    formula = next(
        node.value for node in app.markdown
        if '<div class="finrag-trace-formula">' in node.value
    )
    assert "[2024] &minus;" in formula
    assert "[2023]) &divide;" in formula
    assert "52.617.900.827.385 đồng = <strong>+19,44%</strong>" in formula


@pytest.mark.requires_full_data
def test_render_scaled_currency_preserves_amount_and_labels_applied_scale(monkeypatch):
    app = _run_app("Doanh thu thuần VRE năm 2024", monkeypatch)
    markdown = "\n".join(node.value for node in app.markdown)
    assert "8.939,12 tỷ đồng" in markdown
    assert "8.939.117.000.000 đồng" in markdown
    assert "8.939.117 triệu đồng" in markdown
    payload = json.loads(app.json[0].value)
    assert payload["calculation"]["value"] == 8_939_117_000_000
    assert payload["evidence"][0]["value"] == 8_939_117
    step = payload["trace"]["steps"][0]
    assert step["output_value"] == 8_939_117_000_000
    assert step["unit_scale"] == 1_000_000
    assert step["formatted_output"] == "8.939.117.000.000 đồng (đã quy đổi)"
