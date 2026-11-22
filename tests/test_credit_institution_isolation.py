"""Credit-institution facts are stored apart: no existing answer path can select them (phase 1)."""

import json
from pathlib import Path

import pandas as pd

from scripts.make_mini_fixture import build_mini_facts
from src.application.models import ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.schema import (
    SCHEMA_FAMILY_CIRCULAR_200,
    SCHEMA_FAMILY_CREDIT_INSTITUTION,
    FinancialFact,
)
from src.pipeline.prepare_data import run_pipeline
from src.pipeline.query import FinancialQuery
from src.retrieval.engine import FinancialFactRetriever

ANSWERED = (ResponseStatus.SUCCESS, ResponseStatus.WARNING)


def bank_total_assets(family: str) -> FinancialFact:
    """A fictional bank fact that collides with Circular 200 line 270 on purpose."""
    return FinancialFact(
        fact_id="ZQB_financial_statements_2024_consolidated_p9_t0_r37_c3",
        document_id="ZQB_financial_statements_2024_consolidated",
        ticker="ZQB",
        year=2024,
        statement_scope="consolidated",
        page=9,
        table_id="ZQB_financial_statements_2024_consolidated_p9_t0",
        row_id="ZQB_financial_statements_2024_consolidated_p9_t0_r37",
        line_code="270",
        original_label="TỔNG TÀI SẢN",
        value=1_839_613_198.0,
        unit="triệu VND",
        source_path="ZQB_financial_statements_2024_consolidated_extracted.txt",
        period_label="31/12/2024",
        statement_type="balance_sheet",
        unit_scale=1_000_000.0,
        unit_status="declared",
        report_year=2024,
        is_comparative=False,
        schema_family=family,
        bank_item="total_assets",
    )


def frame_with(family: str) -> pd.DataFrame:
    mini = build_mini_facts()
    mini["schema_family"] = SCHEMA_FAMILY_CIRCULAR_200
    return pd.concat([mini, pd.DataFrame([bank_total_assets(family).model_dump()])], ignore_index=True)


def app_over(tmp_path: Path, frame: pd.DataFrame) -> FinRAGApplication:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "facts.parquet"
    frame.to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path)


def test_retriever_never_returns_credit_institution_facts():
    retriever = FinancialFactRetriever(facts_df=frame_with(SCHEMA_FAMILY_CREDIT_INSTITUTION))
    query = FinancialQuery(ticker="ZQB", year=2024, statement_scope="consolidated", line_code="270")
    assert retriever.retrieve(query) == []
    assert "ZQB" not in retriever.tickers and "ZQX" in retriever.tickers


def test_retriever_without_the_new_column_keeps_every_fact():
    retriever = FinancialFactRetriever(facts_df=build_mini_facts())
    assert retriever.total_facts == len(build_mini_facts())


def test_bank_question_is_not_answered_from_a_credit_institution_fact(tmp_path):
    question = "Tổng tài sản của ZQB năm 2024"
    # The same fact typed as Circular 200 would be answered, so the schema family is what blocks it.
    assert app_over(tmp_path / "a", frame_with(SCHEMA_FAMILY_CIRCULAR_200)).ask(question).status in ANSWERED
    blocked = app_over(tmp_path / "b", frame_with(SCHEMA_FAMILY_CREDIT_INSTITUTION)).ask(question)
    assert blocked.status not in ANSWERED
    assert not blocked.evidence


def test_answers_for_other_companies_do_not_change(tmp_path):
    question = "Tổng tài sản ZQX năm 2024"
    with_bank = app_over(tmp_path / "a", frame_with(SCHEMA_FAMILY_CREDIT_INSTITUTION)).ask(question)
    mini = build_mini_facts()
    without_bank = app_over(tmp_path / "b", mini).ask(question)
    assert with_bank.status == without_bank.status
    assert with_bank.status in ANSWERED
    assert with_bank.calculation.value == without_bank.calculation.value
    assert [e.fact_id for e in with_bank.evidence] == [e.fact_id for e in without_bank.evidence]


BANK_REPORT = (
    "===== PAGE 1 =====\n"
    "Ngân hàng Thương mại Cổ phần Ngoại thương Việt Nam\n"
    "Mẫu B02/TCTD-HN\n"
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT\n"
    "tại ngày 31 tháng 12 năm 2015\n"
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>31/12/2015 Triệu VND</td><td>31/12/2014 Triệu VND (Trình bày lại)</td></tr>'
    '<tr><td>VI</td><td>Cho vay khách hàng</td><td></td><td>378.541.826</td><td>316.253.747</td></tr>'
    '<tr><td>1</td><td>Cho vay khách hàng</td><td>8</td><td>387.151.704</td><td>323.338.118</td></tr>'
    '<tr><td>2</td><td>Dự phòng rủi ro cho vay khách hàng</td><td>9</td><td>(8.609.878)</td><td>(7.084.371)</td></tr>'
    '<tr><td></td><td>TỔNG TÀI SẢN CÓ</td><td></td><td>674.394.640</td><td>576.995.651</td></tr>'
    "</table>\n"
)
CIRCULAR_200_REPORT = (
    "===== PAGE 1 =====\n"
    "Đơn vị tính: VND\n"
    "===== PAGE 2 =====\n"
    "<table>\n"
    "<tr><th>Chỉ tiêu</th><th>Mã số</th><th>Thuyết minh</th><th>Năm nay</th><th>Năm trước</th></tr>\n"
    "<tr><td>Doanh thu thuần</td><td>10</td><td>VI.1</td><td>500.000.000</td><td>400.000.000</td></tr>\n"
    "</table>\n"
)


def write_report(root: Path, ticker: str, year: int, folder: str, text: str) -> None:
    target = root / "financial_statements" / ticker / str(year) / folder
    target.mkdir(parents=True)
    (target / f"{folder}_extracted.txt").write_text(text, encoding="utf-8")


def test_pipeline_routes_bank_reports_to_the_credit_institution_extractor(tmp_path):
    dataset = tmp_path / "ViFinQA"
    write_report(dataset, "VCB", 2015, "VCB_financial_statements_2015_consolidated", BANK_REPORT)
    write_report(dataset, "TEST", 2022, "TEST_2022_consolidated", CIRCULAR_200_REPORT)
    out = tmp_path / "processed"
    summary = run_pipeline(dataset, out, tmp_path / "profile.json", repo_root=tmp_path, print_progress=False)

    facts = pd.read_parquet(out / "financial_facts.parquet")
    bank = facts[facts["schema_family"] == SCHEMA_FAMILY_CREDIT_INSTITUTION]
    other = facts[facts["schema_family"] == SCHEMA_FAMILY_CIRCULAR_200]
    assert set(bank["ticker"]) == {"VCB"} and set(other["ticker"]) == {"TEST"}
    assert len(other) == 2 and set(other["line_code"]) == {"10"}
    assert bank["line_code"].isna().all()
    totals = bank[bank["bank_item"] == "total_assets"]
    assert sorted(totals["value"]) == [576_995_651.0, 674_394_640.0]
    assert set(bank["bank_item"].dropna()) == {
        "customer_loans_net", "customer_loans_gross", "customer_loan_loss_provision", "total_assets"}
    assert summary["credit_institution_fact_count"] == len(bank)
    assert summary["extracted_fact_count"] == len(facts)
    documents = {
        record["document_id"]: record
        for record in map(json.loads, (out / "documents.jsonl").read_text(encoding="utf-8").splitlines())
    }
    assert documents["VCB_financial_statements_2015_consolidated"]["schema_family"] == SCHEMA_FAMILY_CREDIT_INSTITUTION
    assert documents["TEST_2022_consolidated"]["schema_family"] == SCHEMA_FAMILY_CIRCULAR_200
