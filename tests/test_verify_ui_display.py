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


@pytest.mark.requires_full_data
def test_app_renders_warning_ratio_and_structured_warnings(monkeypatch):
    app = _run_app("ROE VNM năm 2023", monkeypatch)
    markdown = "\n".join(node.value for node in app.markdown)
    assert "25,75%" in markdown
    assert "WARNING" in markdown
    assert '<ul class="finrag-warning-list">' in markdown
    assert len(app.dataframe) >= 1


@pytest.mark.requires_full_data
def test_app_renders_bank_query_with_unit_scaling(monkeypatch):
    app = _run_app("Tổng tài sản VCB năm 2024", monkeypatch)
    markdown = "\n".join(node.value for node in app.markdown)
    assert "2.085.873,52 tỷ đồng" in markdown
    assert "VERIFIED" in markdown
    assert "triệu đồng" in markdown


@pytest.mark.requires_full_data
def test_app_renders_peer_comparison_and_audit_payload(monkeypatch):
    app = _run_app("Công ty nào có doanh thu thuần cao hơn năm 2024, FPT hay VNM?", monkeypatch)
    markdown = "\n".join(node.value for node in app.markdown)
    assert "FPT" in markdown
    assert "VERIFIED" in markdown
    payload = json.loads(app.json[0].value)
    assert payload["calculation"]["answer_label"] == "FPT"


@pytest.mark.requires_full_data
def test_app_renders_safe_refusal_with_followup_suggestions(monkeypatch):
    app = _run_app("Nên mua cổ phiếu FPT không?", monkeypatch)
    markdown = "\n".join(node.value for node in app.markdown)
    assert "finrag-refusal-card" in markdown
    assert "UNSUPPORTED" in markdown
    suggestion_buttons = [btn for btn in app.button if "FPT" in btn.label and btn.key and btn.key.startswith("refusal_suggest_")]
    assert len(suggestion_buttons) >= 2
    # Regression for Bug #1: clicking follow-up chip must NOT raise StreamlitWidgetAlreadyInstantiatedError
    suggestion_buttons[0].click().run(timeout=30)
    assert not app.exception
    new_markdown = "\n".join(node.value for node in app.markdown)
    assert "VERIFIED" in new_markdown or "WARNING" in new_markdown


@pytest.mark.requires_full_data
def test_app_guided_builder_submit_and_live_sidebar_history(monkeypatch):
    """Regression for Bug #1 (Guided Query Builder submit) and Bug #2 (live sidebar history)."""
    app = _run_app("Biên lợi nhuận ròng FPT năm 2024", monkeypatch)
    # Bug #2: initial query must already appear in sidebar history on the very first run
    history_btns = [btn for btn in app.sidebar.button if btn.key and btn.key.startswith("hist_btn_")]
    assert len(history_btns) >= 1
    assert "Biên lợi nhuận ròng" in history_btns[0].label

    # Bug #1: switch to Guided Query Builder and submit cleanly without session_state widget crash
    app.session_state["_pending_query_mode"] = "Dựng câu hỏi có hướng dẫn"
    app.run(timeout=30)
    assert not app.exception
    submit_btn = next(btn for btn in app.button if btn.key == "gb_submit")
    submit_btn.click().run(timeout=30)
    assert not app.exception
    assert app.session_state["query_mode"] == "Hỏi tự do"


@pytest.mark.requires_full_data
def test_app_ocr_source_table_preview_toggle_loads_real_table(monkeypatch):
    app = _run_app("Doanh thu thuần FPT năm 2024", monkeypatch)
    ocr_toggle = next(t for t in app.toggle if t.key and t.key.startswith("ocr_toggle_"))
    ocr_toggle.set_value(True).run(timeout=30)
    assert not app.exception
    markdown = "\n".join(node.value for node in app.markdown)
    assert '<table class="finrag-ocr-table">' in markdown
    assert 'class="finrag-ocr-highlight"' in markdown


@pytest.mark.requires_full_data
def test_app_dark_mode_toggle_switches_theme_tokens(monkeypatch):
    app = _run_app("Biên lợi nhuận ròng FPT năm 2024", monkeypatch)
    dark_toggle = next(t for t in app.sidebar.toggle if t.key == "dark_mode")
    dark_toggle.set_value(True).run(timeout=30)
    assert not app.exception
    markdown = "\n".join(node.value for node in app.markdown)
    assert "--bg-base: #0B1120;" in markdown
    assert "--surface-card: #111827;" in markdown

