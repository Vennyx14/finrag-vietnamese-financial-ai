"""Unit tests for read-only corpus explorer, OCR source table preview, and UI workbench helpers."""

from pathlib import Path

import pandas as pd
import pytest

from src.application.explorer import (
    CorpusSummaryDTO,
    SourceTablePreviewDTO,
    build_corpus_summary,
    load_source_table_preview,
    suggest_followup_queries,
)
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
from src.application.service import FinRAGApplication
from src.retrieval.engine import FinancialFactRetriever
from ui.components import (
    build_grounded_chart_data,
    build_guided_query,
    format_audit_markdown,
)


def _sample_mixed_facts_df() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "fact_id": "f_fpt_2024",
            "document_id": "FPT_2024_consolidated",
            "ticker": "FPT",
            "year": 2024,
            "statement_scope": "consolidated",
            "statement_type": "income_statement",
            "page": 13,
            "table_id": "FPT_2024_consolidated_p13_t0",
            "row_id": "FPT_2024_consolidated_p13_t0_r2",
            "line_code": "10",
            "original_label": "Doanh thu thuần",
            "canonical_metric": "net_revenue",
            "value": 62_848_794_351_367.0,
            "unit": "VND",
            "unit_scale": 1.0,
            "unit_status": "declared",
            "currency": "VND",
            "source_path": "data/external/ViFinQA/financial_statements/FPT/2024/FPT_2024_consolidated/FPT.txt",
            "period_label": "Năm 2024",
            "quality_flag": "",
            "schema_family": "circular_200",
        },
        {
            "fact_id": "f_fpt_2023_sep",
            "document_id": "FPT_2023_separate",
            "ticker": "FPT",
            "year": 2023,
            "statement_scope": "separate",
            "statement_type": "income_statement",
            "page": 10,
            "table_id": "FPT_2023_separate_p10_t0",
            "row_id": "FPT_2023_separate_p10_t0_r2",
            "line_code": "10",
            "original_label": "Doanh thu thuần",
            "canonical_metric": "net_revenue",
            "value": 5_000_000_000_000.0,
            "unit": "VND",
            "unit_scale": 1.0,
            "unit_status": "declared",
            "currency": "VND",
            "source_path": "data/external/ViFinQA/financial_statements/FPT/2023/FPT_2023_separate/FPT.txt",
            "period_label": "Năm 2023",
            "quality_flag": "",
            "schema_family": "circular_200",
        },
        {
            "fact_id": "f_vcb_2024",
            "document_id": "VCB_2024_consolidated",
            "ticker": "VCB",
            "year": 2024,
            "statement_scope": "consolidated",
            "statement_type": "balance_sheet",
            "page": 8,
            "table_id": "VCB_2024_consolidated_p8_t0",
            "row_id": "VCB_2024_consolidated_p8_t0_r1",
            "line_code": "",
            "original_label": "TỔNG TÀI SẢN CÓ",
            "canonical_metric": "",
            "value": 2_085_873_522.0,
            "unit": "triệu VND",
            "unit_scale": 1_000_000.0,
            "unit_status": "declared",
            "currency": "VND",
            "source_path": "data/external/ViFinQA/financial_statements/VCB/2024/VCB_2024_consolidated/VCB.txt",
            "period_label": "31/12/2024",
            "quality_flag": "",
            "schema_family": "credit_institution",
            "bank_item": "total_assets",
        },
        {
            "fact_id": "f_flagged_bad",
            "document_id": "FPT_2024_consolidated",
            "ticker": "FPT",
            "year": 2019,
            "statement_scope": "consolidated",
            "statement_type": "balance_sheet",
            "page": 9,
            "table_id": "FPT_2024_consolidated_p9_t0",
            "row_id": "FPT_2024_consolidated_p9_t0_r5",
            "line_code": "110",
            "original_label": "Tiền",
            "canonical_metric": "",
            "value": 999.0,
            "unit": "VND",
            "unit_scale": 1.0,
            "unit_status": "declared",
            "currency": "VND",
            "source_path": "data/external/ViFinQA/financial_statements/FPT/2024/FPT_2024_consolidated/FPT.txt",
            "period_label": "31/12/2019",
            "quality_flag": "glued_numeric_cell",
            "schema_family": "circular_200",
        },
    ])


def test_build_corpus_summary_with_corporate_and_bank_facts():
    retriever = FinancialFactRetriever(facts_df=_sample_mixed_facts_df())
    app = FinRAGApplication(retriever=retriever)
    summary = build_corpus_summary(app)

    assert isinstance(summary, CorpusSummaryDTO)
    assert summary.corporate_ticker_count == 1
    assert summary.bank_ticker_count == 1
    assert summary.total_ticker_count == 2
    assert summary.corporate_fact_count == 3
    assert summary.bank_fact_count == 1
    assert summary.total_fact_count == 4
    assert summary.layer3_enabled is False
    assert summary.year_min == 2023
    assert summary.year_max == 2024

    by_ticker = {t.ticker: t for t in summary.tickers}
    assert by_ticker["FPT"].schema_family == "circular_200"
    assert by_ticker["FPT"].years == [2023, 2024]  # flagged 2019 row excluded from answerable years
    assert set(by_ticker["FPT"].scopes) == {"consolidated", "separate"}
    assert by_ticker["VCB"].schema_family == "credit_institution"
    assert by_ticker["VCB"].years == [2024]

    categories = {m.category for m in summary.metrics}
    assert {"base_metric", "catalog_line", "bank_item"} <= categories
    assert sum(1 for m in summary.metrics if m.category == "bank_item") == 10


def test_build_corpus_summary_handles_empty_retriever():
    app = FinRAGApplication(parquet_path=Path("nonexistent_missing_parquet.parquet"))
    summary = build_corpus_summary(app)
    assert summary.total_ticker_count == 0
    assert summary.total_fact_count == 0
    assert summary.tickers == []
    assert len(summary.metrics) > 0


def test_load_source_table_preview_extracts_exact_row(tmp_path):
    rel_path = "data/external/ViFinQA/financial_statements/FPT/2024/FPT_2024_consolidated/FPT.txt"
    full_path = tmp_path / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(
        "===== PAGE 12 =====\n<table><tr><td>Skip</td></tr></table>\n"
        "===== PAGE 13 =====\n"
        "<table>"
        "<tr><th>Chỉ tiêu</th><th>Mã số</th><th>Năm 2024</th><th>Năm 2023</th></tr>"
        "<tr><td>Doanh thu bán hàng</td><td>01</td><td>62.900</td><td>52.700</td></tr>"
        "<tr><td>Doanh thu thuần</td><td>10</td><td>62.848</td><td>52.617</td></tr>"
        "</table>\n",
        encoding="utf-8",
    )

    ev = EvidenceDTO(
        fact_id="f1",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Doanh thu thuần",
        value=62848.0,
        formatted_value="62.848 đồng",
        page=13,
        table_id="FPT_2024_consolidated_p13_t0",
        row_id="FPT_2024_consolidated_p13_t0_r2",
        source_path=rel_path,
    )
    preview = load_source_table_preview(ev, repo_root=tmp_path)

    assert isinstance(preview, SourceTablePreviewDTO)
    assert preview.available is True
    assert preview.row_index == 2
    assert len(preview.rows) == 3
    assert preview.rows[2][0] == "Doanh thu thuần"
    assert preview.rows[2][1] == "10"


def test_load_source_table_preview_blocks_path_traversal_and_missing_file(tmp_path):
    secret = tmp_path / ".env"
    secret.write_text("SECRET_KEY=topsecret\n", encoding="utf-8")

    traversal_ev = EvidenceDTO(
        fact_id="f_bad",
        ticker="FPT",
        fiscal_year=2024,
        original_label="Secret",
        value=1.0,
        formatted_value="1",
        page=1,
        table_id="doc_p1_t0",
        row_id="doc_p1_t0_r0",
        source_path="data/../.env",
    )
    preview = load_source_table_preview(traversal_ev, repo_root=tmp_path)
    assert preview.available is False
    assert "topsecret" not in (preview.unavailable_reason or "")

    missing_ev = traversal_ev.model_copy(
        update={"source_path": "data/external/ViFinQA/does_not_exist.txt"}
    )
    missing_preview = load_source_table_preview(missing_ev, repo_root=tmp_path)
    assert missing_preview.available is False
    assert missing_preview.unavailable_reason


def test_suggest_followup_queries_adapts_to_corporate_and_bank_tickers():
    retriever = FinancialFactRetriever(facts_df=_sample_mixed_facts_df())
    summary = build_corpus_summary(FinRAGApplication(retriever=retriever))

    bank_refusal = FinRAGResponse(
        query="Doanh thu thuần VCB năm 2024",
        status=ResponseStatus.ERROR,
        error_category=ErrorCategory.USER_INPUT_ERROR,
        ticker="VCB",
        fiscal_year=2024,
        resolution=ResolutionDTO(status="unsupported", ticker="VCB", fiscal_year=2024),
    )
    bank_suggestions = suggest_followup_queries(bank_refusal, summary)
    assert len(bank_suggestions) >= 2
    assert all("VCB" in q for q in bank_suggestions)
    assert any("Tổng tài sản" in q or "Lợi nhuận sau thuế" in q for q in bank_suggestions)

    corp_refusal = FinRAGResponse(
        query="Nên mua cổ phiếu FPT không?",
        status=ResponseStatus.ERROR,
        error_category=ErrorCategory.USER_INPUT_ERROR,
        ticker="FPT",
        resolution=ResolutionDTO(status="unsupported", ticker="FPT"),
    )
    corp_suggestions = suggest_followup_queries(corp_refusal, summary)
    assert len(corp_suggestions) >= 2
    assert all("FPT" in q for q in corp_suggestions)


def test_build_grounded_chart_data_eligibility():
    single = [
        EvidenceDTO(
            fact_id="f1",
            ticker="FPT",
            fiscal_year=2024,
            original_label="Doanh thu thuần",
            value=62_848_000_000_000.0,
            formatted_value="62.848 tỷ đồng",
            unit="VND",
            unit_scale=1.0,
            unit_status="declared",
            page=13,
            table_id="t0",
            source_path="a.txt",
        )
    ]
    assert build_grounded_chart_data(single) is None

    multi_year = [
        single[0],
        single[0].model_copy(
            update={"fact_id": "f2", "fiscal_year": 2023, "value": 52_617_000_000_000.0}
        ),
    ]
    chart_payload = build_grounded_chart_data(multi_year)
    assert chart_payload is not None
    df, unit_label, axis_title = chart_payload
    assert len(df) == 2
    assert list(df["label"]) == ["2023", "2024"]
    assert unit_label == "tỷ đồng"
    assert axis_title == "Năm tài chính"

    # Mixed ticker comparison (same year)
    compare = [
        single[0],
        single[0].model_copy(
            update={"fact_id": "f3", "ticker": "VNM", "value": 61_782_000_000_000.0}
        ),
    ]
    cmp_payload = build_grounded_chart_data(compare)
    assert cmp_payload is not None
    cmp_df, _, cmp_axis = cmp_payload
    assert set(cmp_df["label"]) == {"FPT", "VNM"}
    assert cmp_axis == "Doanh nghiệp"

    # Unknown unit must not draw a misleading chart
    unknown_unit = [
        single[0].model_copy(update={"unit_status": "unknown"}),
        single[0].model_copy(update={"fact_id": "f4", "fiscal_year": 2023, "unit_status": "unknown"}),
    ]
    assert build_grounded_chart_data(unknown_unit) is None


def test_build_guided_query_formats_vietnamese_questions():
    assert build_guided_query(
        mode="single",
        ticker="FPT",
        metric_phrase="Doanh thu thuần",
        year=2024,
        scope="consolidated",
    ) == "Doanh thu thuần FPT năm 2024"
    assert build_guided_query(
        mode="single",
        ticker="FPT",
        metric_phrase="Doanh thu thuần",
        year=2024,
        scope="separate",
    ) == "Doanh thu thuần FPT năm 2024 riêng"
    assert build_guided_query(
        mode="compare",
        ticker="FPT",
        second_ticker="VNM",
        metric_phrase="Doanh thu thuần",
        year=2024,
        scope="consolidated",
    ) == "Công ty nào có doanh thu thuần cao hơn năm 2024, FPT hay VNM?"
    assert build_guided_query(
        mode="series",
        ticker="FPT",
        metric_phrase="Lợi nhuận gộp",
        year_start=2021,
        year_end=2024,
        series_op="max",
        scope="consolidated",
    ) == "Năm nào FPT có lợi nhuận gộp cao nhất từ năm 2021 đến năm 2024?"


def test_format_audit_markdown_complete_and_honest():
    resp = FinRAGResponse(
        query="Doanh thu thuần FPT năm 2024",
        status=ResponseStatus.SUCCESS,
        ticker="FPT",
        fiscal_year=2024,
        statement_scope="consolidated",
        calculation=CalculationDTO(
            metric="net_revenue",
            display_name="Doanh thu thuần",
            operation="identity",
            formula="net_revenue",
            value=62_848_794_351_367.0,
            formatted_value="62.848,79 tỷ đồng",
            raw_value_display="62.848.794.351.367 đồng",
            unit="VND",
        ),
        verification=VerificationDTO(
            status="VERIFIED",
            overall_pass=True,
            summary="All checks passed",
            checks=[
                VerificationCheckDTO(
                    name="numerical_oracle",
                    status="PASS",
                    severity="CRITICAL",
                    message="Recomputed match",
                )
            ],
        ),
        evidence=[
            EvidenceDTO(
                fact_id="f1",
                ticker="FPT",
                fiscal_year=2024,
                original_label="Doanh thu thuần",
                line_code="10",
                value=62_848_794_351_367.0,
                formatted_value="62.848.794.351.367 đồng",
                unit="VND",
                unit_scale=1.0,
                unit_status="declared",
                page=13,
                table_id="FPT_2024_p13_t0",
                row_id="FPT_2024_p13_t0_r2",
                source_path="data/external/ViFinQA/FPT.txt",
            )
        ],
        latency_ms=42.5,
        is_trusted=True,
    )
    md = format_audit_markdown(resp)
    assert "Doanh thu thuần FPT năm 2024" in md
    assert "62.848,79 tỷ đồng" in md
    assert "VERIFIED" in md
    assert "numerical_oracle" in md
    assert "FPT_2024_p13_t0" in md
    for forbidden in ("zero hallucination", "chính xác tuyệt đối", "thỏa mãn 100%", "audit-grade"):
        assert forbidden not in md.lower()
