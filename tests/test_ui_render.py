"""Unit tests for FinRAG UI rendering and Impeccable component formatting (ui/theme.py)."""

import pytest

from src.application.models import (
    CalculationDTO,
    ErrorCategory,
    EvidenceDTO,
    FinRAGResponse,
    ResolutionDTO,
    ResponseStatus,
    VerificationCheckDTO,
    VerificationDTO,
)
from ui.theme import (
    _build_substituted_formula,
    _esc,
    _group_verification_checks,
    get_finrag_css,
    render_error_box,
    render_evidence_inspector,
    render_header,
    render_metric_display,
    render_pipeline_stepper,
    render_refusal_card,
    render_resolution_strip,
    render_verification_banner,
)


def test_esc_sanitization():
    """Verify that _esc safely escapes HTML characters."""
    assert _esc("<script>alert('xss')</script>") == "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;"
    assert _esc("FPT & HPG") == "FPT &amp; HPG"
    assert _esc(None) == ""
    assert _esc(123) == "123"


def test_css_tokens_defined():
    """Verify essential Impeccable tokens are in both Light and Dark CSS."""
    for dark in (False, True):
        css = get_finrag_css(dark_mode=dark)
        assert "--bg-base" in css
        assert "--surface-card" in css
        assert "--font-mono" in css
        assert "--verified-bg" in css
        assert "--warning-bg" in css
        assert "--rejected-bg" in css
        assert "tabular-nums" in css
    assert "#0B1120" in get_finrag_css(dark_mode=True)
    assert "#F8FAFC" in get_finrag_css(dark_mode=False)


def test_group_verification_checks():
    """Verify flat verification checks are categorized into 5 domain groups."""
    checks = [
        VerificationCheckDTO(name="numerical_oracle", status="PASS", severity="CRITICAL", message="Recomputed match"),
        VerificationCheckDTO(name="formula_integrity", status="PASS", severity="CRITICAL", message="Valid formula"),
        VerificationCheckDTO(name="result_year", status="PASS", severity="CRITICAL", message="Year matches"),
        VerificationCheckDTO(name="result_ticker", status="PASS", severity="CRITICAL", message="Ticker matches"),
        VerificationCheckDTO(name="provenance_1to1_count", status="PASS", severity="CRITICAL", message="Provenance complete"),
    ]
    groups = _group_verification_checks(checks)
    assert len(groups["Số học & Phép tính"]) == 1
    assert len(groups["Công thức & Quy chuẩn"]) == 1
    assert len(groups["Kỳ kế toán & Niên độ"]) == 1
    assert len(groups["Pháp nhân & Phạm vi"]) == 1
    assert len(groups["Xuất xứ & Đơn vị"]) == 1


def test_build_substituted_formula_ratio():
    """Verify formula trace substitutes actual operands for ratio."""
    calc = CalculationDTO(
        metric="net_margin",
        display_name="Biên lợi nhuận ròng",
        operation="ratio",
        formula="net_income / net_revenue",
        formatted_value="15.00%",
        raw_value_display="0.150000",
        unit="ratio",
    )
    ev1 = EvidenceDTO(
        fact_id="f1",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Lợi nhuận sau thuế",
        value=3_000_000_000,
        formatted_value="₫3.00B",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    ev2 = EvidenceDTO(
        fact_id="f2",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Doanh thu thuần",
        value=20_000_000_000,
        formatted_value="₫20.00B",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    res = _build_substituted_formula(calc, [ev1, ev2])
    assert "Lợi nhuận sau thuế" in res
    assert "₫3.00B" in res
    assert "Doanh thu thuần" in res
    assert "₫20.00B" in res
    assert "15.00%" in res


def test_build_substituted_formula_growth():
    """Verify formula trace substitutes actual operands for YoY growth."""
    calc = CalculationDTO(
        metric="revenue_growth",
        display_name="Tăng trưởng doanh thu thuần",
        operation="yoy_growth",
        formula="(curr - prior) / prior",
        formatted_value="+20.00%",
        raw_value_display="0.200000",
        unit="percentage",
    )
    ev_curr = EvidenceDTO(
        fact_id="f1",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Doanh thu thuần 2024",
        value=60_000_000_000_000,
        formatted_value="₫60.00T",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    ev_prior = EvidenceDTO(
        fact_id="f2",
        ticker="FPT",
        fiscal_year=2023,
        original_label="Doanh thu thuần 2023",
        value=50_000_000_000_000,
        formatted_value="₫50.00T",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    res = _build_substituted_formula(calc, [ev_curr, ev_prior])
    assert "₫60.00T" in res
    assert "₫50.00T" in res
    assert "+20.00%" in res


def test_renderers_do_not_crash(monkeypatch):
    """Smoke test ensuring all render functions execute without error."""
    # Mock streamlit markdown calls to verify they run cleanly
    executed_markdowns = []
    import streamlit as st
    monkeypatch.setattr(st, "markdown", lambda text, **kwargs: executed_markdowns.append(text))

    render_header()
    assert len(executed_markdowns) >= 1

    resp = FinRAGResponse(
        query="Biên lợi nhuận ròng FPT năm 2024",
        status=ResponseStatus.SUCCESS,
        ticker="FPT",
        fiscal_year=2024,
        statement_scope="consolidated",
        resolution=ResolutionDTO(
            status="resolved",
            ticker="FPT",
            fiscal_year=2024,
            metric="net_margin",
            assumptions=["Mặc định báo cáo hợp nhất"],
        ),
        latency_ms=15.2,
        is_trusted=True,
    )
    render_pipeline_stepper(resp)
    render_resolution_strip(resp.resolution, resp.ticker, resp.fiscal_year, statement_scope=resp.statement_scope)

    calc = CalculationDTO(
        metric="net_revenue",
        display_name="Doanh thu thuần",
        operation="identity",
        formula="net_revenue",
        formatted_value="₫62.85T",
        raw_value_display="62,848,794,351,367 VND",
        unit="VND",
    )
    render_metric_display(calc, "FPT", fiscal_year=2024)

    verif = VerificationDTO(
        status="VERIFIED",
        overall_pass=True,
        summary="All checks passed",
        checks=[
            VerificationCheckDTO(name="numerical_oracle", status="PASS", severity="CRITICAL", message="OK"),
        ],
    )
    render_verification_banner(verif)

    render_refusal_card(resp)
    render_error_box(ErrorCategory.USER_INPUT_ERROR, "Chưa nhập mã CK")


def test_tier_renderers_smoke(monkeypatch):
    """Smoke test ensuring all 5 tier render functions execute without error."""
    executed_markdowns = []
    import streamlit as st
    monkeypatch.setattr(st, "markdown", lambda text, **kwargs: executed_markdowns.append(text))

    from ui.theme import (
        render_showcase_banner,
        render_tier_1_resolution,
        render_tier_2_calculation,
        render_tier_3_verification,
        render_tier_4_evidence,
        render_tier_5_audit,
    )

    render_showcase_banner("Biên lợi nhuận ròng FPT năm 2024")

    res_dto = ResolutionDTO(
        status="resolved",
        ticker="FPT",
        fiscal_year=2024,
        metric="net_margin",
        assumptions=["Mặc định báo cáo hợp nhất"],
    )
    render_tier_1_resolution(res_dto, ticker="FPT", fiscal_year=2024, statement_scope="consolidated")

    calc = CalculationDTO(
        metric="net_margin",
        display_name="Biên lợi nhuận ròng",
        operation="ratio",
        formula="net_income / net_revenue",
        formatted_value="15.00%",
        raw_value_display="0.150000",
        unit="ratio",
    )
    ev = EvidenceDTO(
        fact_id="f1",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Lợi nhuận sau thuế",
        value=3_000_000_000,
        formatted_value="₫3.00B",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    render_tier_2_calculation(calc, "FPT", fiscal_year=2024, evidence=[ev, ev])

    verif = VerificationDTO(
        status="VERIFIED",
        overall_pass=True,
        summary="All checks passed",
        checks=[
            VerificationCheckDTO(name="numerical_oracle", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="metric_registration", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="result_year", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="result_ticker", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="provenance_1to1_count", status="PASS", severity="CRITICAL", message="OK"),
        ],
    )
    render_tier_3_verification(verif)
    render_tier_4_evidence([ev], latency_ms=12.5)

    resp = FinRAGResponse(
        query="Biên lợi nhuận ròng FPT năm 2024",
        status=ResponseStatus.SUCCESS,
        ticker="FPT",
        fiscal_year=2024,
        statement_scope="consolidated",
        calculation=calc,
        verification=verif,
        evidence=[ev],
        resolution=res_dto,
        latency_ms=12.5,
        is_trusted=True,
    )
    render_tier_5_audit(resp)
    assert len(executed_markdowns) >= 6



def test_ui_text_claims_no_more_than_the_checks(monkeypatch):
    """K40: the UI must not call a value exact or the checks fully satisfied (AGENTS.md Section 9)."""
    rendered = []
    import streamlit as st
    monkeypatch.setattr(st, "markdown", lambda text, **kwargs: rendered.append(text))
    from ui.theme import render_tier_2_calculation, render_tier_3_verification

    calc = CalculationDTO(
        metric="net_margin",
        display_name="Biên lợi nhuận ròng",
        operation="ratio",
        formula="net_income / net_revenue",
        formatted_value="15.00%",
        raw_value_display="0.150000",
        unit="ratio",
    )
    ev = EvidenceDTO(
        fact_id="f1",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Lợi nhuận sau thuế",
        value=3_000_000_000,
        formatted_value="₫3.00B",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    render_tier_2_calculation(calc, "FPT", fiscal_year=2024, evidence=[ev, ev])
    check = VerificationCheckDTO(name="numerical_oracle", status="PASS", severity="CRITICAL", message="OK")
    for status in ("VERIFIED", "WARNING"):
        render_tier_3_verification(VerificationDTO(status=status, overall_pass=True, summary="", checks=[check]))
    html = "\n".join(rendered)

    for overclaim in ("chính xác tuyệt đối", "thỏa mãn 100%", "phép tính số học chính xác"):
        assert overclaim not in html
    assert "Giá trị đầy đủ" in html
    assert "đều đạt" in html
    assert "Không có kiểm tra quan trọng nào thất bại" in html


def _has_commonmark_indented_code_block(markdown_text: str) -> bool:
    """Detect lines with 4+ leading spaces after a blank line (CommonMark <pre><code> trigger)."""
    lines = markdown_text.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("    ") and line.strip():
            if idx == 0 or not lines[idx - 1].strip():
                return True
    return False


def test_rendered_html_never_triggers_commonmark_code_block(monkeypatch):
    """Regression: multiline HTML passed to st.markdown must never become <pre><code> blocks."""
    rendered = []
    import streamlit as st
    monkeypatch.setattr(st, "markdown", lambda text, **kwargs: rendered.append(text))

    from ui.theme import (
        planner_label_html,
        render_header,
        render_refusal_card,
        render_showcase_banner,
        render_tier_1_resolution,
        render_tier_2_calculation,
        render_tier_3_verification,
        render_tier_4_evidence,
        render_tier_5_audit,
    )

    render_header()
    render_showcase_banner("Biên lợi nhuận ròng FPT năm 2024")

    res_dto = ResolutionDTO(
        status="resolved",
        ticker="FPT",
        fiscal_year=2024,
        metric="net_margin",
        assumptions=[],
    )
    render_tier_1_resolution(res_dto, ticker="FPT", fiscal_year=2024, statement_scope="consolidated")

    calc = CalculationDTO(
        metric="net_margin",
        display_name="Biên lợi nhuận ròng",
        operation="ratio",
        formula="net_income / net_revenue",
        formatted_value="15,00%",
        raw_value_display="0,15 (tỷ số)",
        unit="ratio",
        answer_label=None,  # Empty _selection_html previously left a blank line before indented <div>
    )
    ev = EvidenceDTO(
        fact_id="f1",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Lợi nhuận sau thuế",
        value=3_000_000_000,
        formatted_value="3.000.000.000 đồng",
        page=10,
        table_id="T1",
        source_path="fpt.txt",
    )
    render_tier_2_calculation(calc, "FPT", fiscal_year=2024, evidence=[ev, ev])

    verif_verified = VerificationDTO(
        status="VERIFIED",
        overall_pass=True,
        summary="OK",
        warnings=[],  # Empty warnings_html previously left a blank line before indented grid
        checks=[
            VerificationCheckDTO(name="numerical_oracle", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="result_year", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="independent_scope_parse", status="NOT_RUN", severity="INFO", message="Not run"),
        ],
    )
    render_tier_3_verification(verif_verified)
    render_tier_4_evidence([ev], latency_ms=12.5)

    resp = FinRAGResponse(
        query="Nên mua cổ phiếu FPT không?",
        status=ResponseStatus.ERROR,
        error_category=ErrorCategory.USER_INPUT_ERROR,
        error_message="Ngoài phạm vi hỗ trợ.",
        resolution=ResolutionDTO(status="unsupported"),
    )
    render_refusal_card(resp)
    render_tier_5_audit(resp)

    for block in rendered:
        assert not _has_commonmark_indented_code_block(block), f"Indented code block risk:\n{block}"


def test_group_badges_distinguish_pass_with_not_run_from_all_not_run():
    """Groups with PASS + NOT_RUN (zero FAIL/WARN) should show PASS with explicit not-run count."""
    from ui.theme import _render_check_groups_html

    groups = {
        "Kỳ kế toán & Niên độ": [
            VerificationCheckDTO(name="result_year", status="PASS", severity="CRITICAL", message="OK"),
            VerificationCheckDTO(name="comparative_check", status="NOT_RUN", severity="INFO", message="N/A"),
        ],
        "Pháp nhân & Phạm vi": [
            VerificationCheckDTO(name="independent_scope_parse", status="NOT_RUN", severity="INFO", message="N/A"),
        ],
        "Công thức & Quy chuẩn": [
            VerificationCheckDTO(name="methodology", status="WARNING", severity="WARNING", message="Warn"),
        ],
    }
    html = _render_check_groups_html(groups)
    assert "1/1 chạy đạt" in html
    assert "1 không áp dụng" in html
    assert "✓ PASS" in html
    assert "– NOT RUN" in html
    assert "⚠ WARN" in html


def test_tier1_localizes_base_metrics_and_handles_unsupported_cleanly(monkeypatch):
    """Tier 1 shows Vietnamese metric names and neutral dashes on unsupported refusals."""
    rendered = []
    import streamlit as st
    monkeypatch.setattr(st, "markdown", lambda text, **kwargs: rendered.append(text))
    from ui.theme import render_tier_1_resolution

    render_tier_1_resolution(
        ResolutionDTO(status="resolved", ticker="FPT", fiscal_year=2024, metric="net_margin"),
        ticker="FPT",
        fiscal_year=2024,
        statement_scope="consolidated",
    )
    assert "Biên lợi nhuận ròng" in rendered[-1]

    rendered.clear()
    render_tier_1_resolution(
        ResolutionDTO(status="unsupported", ticker=None, fiscal_year=None, metric=None),
        ticker=None,
        fiscal_year=None,
        statement_scope=None,
    )
    out = rendered[-1]
    assert "—" in out
    assert ">Chỉ tiêu chuẩn<" not in out
    assert "Báo cáo Hợp nhất" not in out


def test_tier5_uses_semantic_trust_badge_instead_of_python_bool(monkeypatch):
    rendered = []
    import streamlit as st
    monkeypatch.setattr(st, "markdown", lambda text, **kwargs: rendered.append(text))
    from ui.theme import render_tier_5_audit

    resp = FinRAGResponse(
        query="Doanh thu thuần FPT năm 2024",
        status=ResponseStatus.SUCCESS,
        is_trusted=True,
        latency_ms=10.0,
    )
    render_tier_5_audit(resp)
    assert "Độ tin cậy: <strong>True</strong>" not in rendered[0]

