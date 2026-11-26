"""Bank phase 2: the template planner answers ten bank items, with the bank's own identities first.

Owner decisions of 2026-11-19 and 2026-11-22 (and coordinator policies delegated by the owner):
- Ten answerable items (bank_item keys of src.ingestion.credit_institution); the other keys are
  read only for identity checks.
- No scope word = consolidated; "ngân hàng mẹ", "khối ngân hàng mẹ", "công ty mẹ", "riêng" = separate.
  EVF prints no scope: a question with no scope word reads its single report, with a shown note.
- Restatements: the latest report wins, with a warning (K22).
- Before an answer: total assets = total liabilities and equity (fallback total liabilities +
  equity); profit after tax = profit before tax - tax; net loans = gross loans - provision. A
  failure is REJECTED with no number; a check that cannot run is NOT_RUN with a warning.
- Provisions are compared and divided by size, with a shown note.
- New wordings for banks only; "tăng ... so với", "độ chênh lệch" and "tỷ trọng ... trong" for all.
- Bank items are not offered to the layer-3 LLM planner; its prompt does not change.

Synthetic values below are hand-chosen. Real-data values come from
data/processed/analysis/bank_phase2_count_2026-11-22.md (computed from the parquet by the
coordinator's counting run, not read from OCR pages and not an independent check).
"""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.make_mini_fixture import build_mini_facts
from src.application.models import ResponseStatus
from src.application.service import FinRAGApplication
from src.financial.program.bank import BANK_LINES, BANK_REFUSAL, is_bank_item
from src.financial.program.catalog import PLAN_ITEMS
from src.financial.program.llm_planner import SYSTEM_PROMPT, LLMPlanner
from src.financial.program.planner import plan_question
from src.financial.schema import SCHEMA_FAMILY_CIRCULAR_200, SCHEMA_FAMILY_CREDIT_INSTITUTION, FinancialFact
from src.ingestion.credit_institution import ANSWERABLE_BANK_ITEMS
from src.nlp.llm import MockProvider
from src.pipeline.query import extract_all_tickers, extract_statement_scope

REPO = Path(__file__).resolve().parent.parent
PARQUET_PATH = REPO / "data" / "processed" / "financial_facts.parquet"
QUESTIONS_PATH = REPO / "data" / "external" / "ViFinQA" / "questions" / "questions.jsonl"
DEV_IDS_PATH = REPO / ".codex" / "development_question_ids.json"
PROMPT_SHA256 = "39cbf8c1b4a9624524b60c02d3cddf5c25607ca1fe7b6a2c86536358394f4fc5"
ANSWERED = (ResponseStatus.SUCCESS, ResponseStatus.WARNING)
M = 1_000_000  # triệu VND


# ---------------------------------------------------------------------------
# A synthetic bank (VIB) with hand-chosen figures.
# ---------------------------------------------------------------------------

class Report:
    """Facts of one bank report: a balance sheet (page 8) and an income statement (page 9)."""

    def __init__(self, ticker: str, report_year: int, scope: str = "consolidated", convention="expenses_in_parentheses"):
        self.ticker, self.report_year, self.scope, self.convention = ticker, report_year, scope, convention
        self.doc = f"{ticker}_financial_statements_{report_year}_{scope}"
        self.facts = []

    def add(self, year, key, label, value, *, row, page=8, statement="balance_sheet", flag=None, signed=None,
            period=None):
        column = 2 if year == self.report_year else 3
        table = f"{self.doc}_p{page}_t0"
        income = statement == "income_statement"
        self.facts.append(FinancialFact(
            fact_id=f"{table}_r{row}_c{column}", document_id=self.doc, ticker=self.ticker, year=year,
            statement_scope=self.scope, page=page, table_id=table, row_id=f"{table}_r{row}", line_code=None,
            original_label=label, value=value, unit="triệu VND", source_path=f"{self.doc}_extracted.txt",
            period_label=period or (("Năm nay" if column == 2 else "Năm trước") if income
                                    else ("Số cuối năm" if column == 2 else "Số đầu năm")),
            statement_type=statement, unit_scale=float(M), quality_flag=flag, unit_status="declared",
            report_year=self.report_year, is_comparative=year != self.report_year,
            schema_family=SCHEMA_FAMILY_CREDIT_INSTITUTION, bank_item=key,
            sign_convention=self.convention if income else None,
            signed_value=signed if signed is not None else (value if key else None),
        ).model_dump())
        return self

    def balance(self, year, *, total=1000.0, resources=1000.0, liabilities=900.0, equity=100.0,
                gross=600.0, provision=-20.0, net=580.0, deposits=50.0, fixed=30.0, intangible=10.0):
        rows = [
            (1, "deposits_at_other_credit_institutions", "Tiền gửi tại các TCTD khác", deposits),
            (2, "customer_loans_net", "Cho vay khách hàng", net),
            (3, "customer_loans_gross", "Cho vay khách hàng", gross),
            (4, "customer_loan_loss_provision", "Dự phòng rủi ro cho vay khách hàng", provision),
            (5, "fixed_assets", "Tài sản cố định", fixed),
            (6, "intangible_fixed_assets", "Tài sản cố định vô hình", intangible),
            (7, "total_assets", "TỔNG TÀI SẢN", total),
            (8, "total_liabilities", "TỔNG NỢ PHẢI TRẢ", liabilities),
            (9, "total_equity", "TỔNG VỐN CHỦ SỞ HỮU", equity),
            (10, "total_liabilities_and_equity", "TỔNG NỢ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", resources),
        ]
        for row, key, label, value in rows:
            if value is not None:
                signed = -abs(value) if key == "customer_loan_loss_provision" else None
                self.add(year, key, label, value, row=row, signed=signed)
        return self

    def income(self, year, *, before_provision=300.0, provision=-100.0, before_tax=200.0, tax=-40.0, after=160.0,
               extra=None):
        sign = 1 if self.convention == "expenses_in_parentheses" else -1
        statement = {"statement": "income_statement", "page": 9}
        self.add(year, "profit_before_provision", "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng",
                 before_provision, row=1, **statement)
        self.add(year, "credit_provision_expense", "Chi phí dự phòng rủi ro tín dụng", provision, row=2,
                 signed=provision * sign, **statement)
        if extra is not None:
            self.add(year, None, "Các khoản xử lý theo đề án tái cấu trúc NH", extra, row=3, **statement)
        self.add(year, "profit_before_tax", "TỔNG LỢI NHUẬN TRƯỚC THUẾ", before_tax, row=4, **statement)
        self.add(year, "income_tax_expense", "Tổng chi phí thuế thu nhập doanh nghiệp", tax, row=5,
                 signed=tax * sign, **statement)
        self.add(year, "profit_after_tax", "LỢI NHUẬN SAU THUẾ", after, row=6, **statement)
        return self


def app_over(tmp_path: Path, *reports: Report, circular: bool = True, llm_planner=None) -> FinRAGApplication:
    frames = []
    if circular:
        mini = build_mini_facts()
        mini["schema_family"] = SCHEMA_FAMILY_CIRCULAR_200
        frames.append(mini)
    frames.append(pd.DataFrame([fact for report in reports for fact in report.facts]))
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "facts.parquet"
    pd.concat(frames, ignore_index=True).to_parquet(path, index=False)
    return FinRAGApplication(parquet_path=path, llm_planner=llm_planner)


def standard_vib(tmp_path: Path, **balance) -> FinRAGApplication:
    return app_over(tmp_path, Report("VIB", 2024).balance(2024, **balance).income(2024))


def check(response, prefix):
    found = [c for c in response.verification.checks if c.name.startswith(prefix)]
    assert found, [c.name for c in response.verification.checks]
    return found[0]


def items(question):
    program = plan_question(question)
    assert program is not None, question
    return [step.item for step in program.steps if step.op == "lookup"]


# ---------------------------------------------------------------------------
# Catalog, wording, scope and names.
# ---------------------------------------------------------------------------

def test_the_ten_bank_items_are_the_owner_list_and_not_offered_to_layer_3():
    assert {line.bank_item for line in BANK_LINES} == set(ANSWERABLE_BANK_ITEMS)
    assert len(BANK_LINES) == 10
    assert not any(is_bank_item(name) or is_bank_item(key) for name, key in PLAN_ITEMS.items())
    assert hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest() == PROMPT_SHA256


@pytest.mark.parametrize(
    "question, expected",
    [
        ("Tổng tài sản của VIB cuối năm 2024 là bao nhiêu triệu đồng?", ["bank_total_assets"]),
        ("Tổng dư nợ cho vay của VIB cuối năm 2024 là bao nhiêu?", ["bank_customer_loans_gross"]),
        ("Dư nợ cho vay khách hàng của VIB cuối năm 2024", ["bank_customer_loans_gross"]),
        ("Giá trị còn lại của tài sản vô hình của VIB cuối năm 2024", ["bank_intangible_fixed_assets"]),
        ("Trích lập dự phòng rủi ro tín dụng của VIB năm 2024", ["bank_credit_provision_expense"]),
        ("Chi phí dự phòng rủi ro tín dụng của VIB năm 2024", ["bank_credit_provision_expense"]),
        ("Dự phòng rủi ro của VIB cuối năm 2024", ["bank_loan_loss_provision"]),
        ("Số dư dự phòng rủi ro cho vay khách hàng của VIB cuối năm 2024", ["bank_loan_loss_provision"]),
        ("Lợi nhuận thuần của VIB năm 2024", ["bank_profit_after_tax"]),
        ("Lợi nhuận sau thuế của VIB năm 2024", ["bank_profit_after_tax"]),
        ("Tổng lợi nhuận trước thuế của VIB năm 2024", ["bank_profit_before_tax"]),
        ("Số dư tiền gửi tại các TCTD khác của VIB cuối năm 2024", ["bank_deposits_at_other_cis"]),
        ("Tài sản cố định của VIB cuối năm 2024", ["bank_fixed_assets"]),
        ("Tổng nợ phải trả của VIB cuối năm 2024", ["bank_total_liabilities"]),
        ("Tỷ lệ nợ trên tổng tài sản của VIB cuối năm 2024", ["bank_total_liabilities", "bank_total_assets"]),
        ("Tỷ lệ dự phòng rủi ro trên dư nợ cho vay khách hàng của VIB cuối năm 2024",
         ["bank_loan_loss_provision", "bank_customer_loans_gross"]),
    ],
)
def test_bank_wordings_name_bank_items(question, expected):
    assert items(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        # Look-alikes of development questions 609, 738/757, 771, 819, 928, 2, 317, 751, 754, 756.
        "Tổng tài sản, GTCG nhận thế chấp, cầm cố và chiết khấu, tái chiết khấu của ACB tăng bao nhiêu phần trăm từ cuối năm 2022 đến cuối năm 2025?",
        "Chênh lệch giá trị còn lại tài sản cố định hữu hình cuối năm 2024 của công ty mẹ CTG và công ty mẹ MBB là bao nhiêu triệu đồng?",
        "Chênh lệch chi phí trích lập dự phòng rủi ro cho vay khách hàng năm 2023 giữa công ty mẹ MBB và công ty mẹ CTG là bao nhiêu triệu đồng?",
        "Giá trị trung bình của chi phí trích lập dự phòng rủi ro tín dụng (cho vay khách hàng) năm 2024 ở mức công ty mẹ của MSB, BID và ABB là bao nhiêu, đơn vị tỷ đồng?",
        "OCB công ty mẹ có chi phí trích lập dự phòng cụ thể cho vay khách hàng lớn nhất vào năm nào trong các năm 2017, 2018, 2019 và 2025?",
        "Số dư cho vay khách hàng ngành Thương mại của công ty mẹ ACB cuối năm 2022 là bao nhiêu triệu đồng?",
        "Số dư cho vay khách hàng là tổ chức của NAB đến ngày 31/12/2022 là bao nhiêu triệu đồng?",
        "Dư nợ cho vay cá nhân cuối năm 2023 của OCB chênh lệch bao nhiêu triệu đồng so với NAB?",
        "Tính chênh lệch quy mô dư nợ cho vay khách hàng nội địa của công ty mẹ HDB so với công ty mẹ ABB vào năm 2021 theo đơn vị triệu đồng.",
        "Số dư cho vay ngắn hạn cho khách hàng của ACB vào cuối năm 2022 lớn hơn bao nhiêu triệu đồng so với HDB?",
        # Other look-alikes and items outside the list.
        "Cho vay khách hàng của VIB cuối năm 2024",
        "Dự phòng rủi ro chứng khoán sẵn sàng để bán của VIB cuối năm 2024",
        "Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng của VIB năm 2024",
        "Lợi nhuận thuần từ hoạt động dịch vụ của VIB năm 2024",
        "Lợi nhuận sau thuế chưa phân phối của VIB cuối năm 2024",
        "Tiền gửi của các TCTD khác của VIB cuối năm 2024",
        "Tổng nợ phải trả và vốn chủ sở hữu của VIB cuối năm 2024",
        "Nợ của VIB cuối năm 2024",
        "Chi phí dự phòng rủi ro của VIB năm 2024",
        "Dự phòng rủi ro tín dụng của VIB năm 2024",
        "Doanh thu thuần của VIB năm 2024",  # a Circular 200 item is not a bank item
        "Lãi cơ bản trên cổ phiếu của VIB năm 2024",
        # Question 104: a one-year "Tăng ..." stays refused (owner decision 2026-11-22).
        "Tăng lợi nhuận trước thuế của công ty mẹ MBB trong năm 2022 là bao nhiêu triệu đồng?",
        # A bank and a company of another form.
        "Chênh lệch tổng tài sản của VIB và FPT cuối năm 2024",
    ],
)
def test_bank_look_alikes_get_no_program(question):
    assert plan_question(question) is None


def test_bank_scope_words():
    assert extract_statement_scope("dự phòng rủi ro của ngân hàng mẹ Bắc Á") == "separate"
    assert extract_statement_scope("xét riêng khối ngân hàng mẹ, tổng tài sản của MBBank") == "separate"

    def scopes(question):
        return {step.statement_scope for step in plan_question(question).steps}

    assert scopes("Tổng tài sản của VIB cuối năm 2024") == {"consolidated"}
    assert scopes("Tổng tài sản của ngân hàng mẹ VIB cuối năm 2024") == {"separate"}
    assert scopes("Tính đến ngày 31/12/2023, xét riêng khối ngân hàng mẹ, tổng tài sản của MBBank lớn hơn Eximbank bao nhiêu triệu đồng?") == {"separate"}
    assert scopes("Tổng tài sản của công ty mẹ VIB cuối năm 2024") == {"separate"}
    assert scopes("Tổng tài sản hợp nhất của VIB cuối năm 2024") == {"consolidated"}


def test_unscoped_finance_company_reads_its_single_report_with_a_note():
    program = plan_question("Tổng tài sản của EVF cuối năm 2024")
    assert {step.statement_scope for step in program.steps} == {"other"}
    assert any("không ghi riêng/hợp nhất" in note for note in program.assumptions)
    assert {step.statement_scope for step in plan_question("Tổng tài sản hợp nhất của EVF cuối năm 2024").steps} == {"consolidated"}
    assert plan_question("Chênh lệch tổng tài sản của EVF và VIB cuối năm 2024") is None


@pytest.mark.parametrize(
    "text, tickers",
    [
        ("dự phòng rủi ro cho vay khách hàng của ngân hàng mẹ Bắc Á chênh lệch bao nhiêu so với Saigonbank?", ["BAB", "SGB"]),
        ("tổng tài sản của MBBank lớn hơn Eximbank bao nhiêu", ["MBB", "EIB"]),
        ("trạng thái tiền tệ của công ty mẹ Ngân hàng Quốc Dân năm 2024", ["NVB"]),
        ("Tổng tài sản của Ngân hàng TMCP Bắc Á năm 2024", ["BAB"]),
        ("khu vực bắc á năm 2024 của FPT", ["FPT"]),
    ],
)
def test_bank_short_names(text, tickers):
    assert extract_all_tickers(text) == tickers


# ---------------------------------------------------------------------------
# Answers over the synthetic bank.
# ---------------------------------------------------------------------------

def test_total_assets_is_answered_after_its_identity_passes(tmp_path):
    response = standard_vib(tmp_path).ask("Tổng tài sản của VIB cuối năm 2024 là bao nhiêu triệu đồng?")
    assert response.status == ResponseStatus.SUCCESS
    assert response.calculation.value == 1000 * M
    assert check(response, "bank_identity_total_assets").status == "PASS"
    assert [e.original_label for e in response.evidence] == ["TỔNG TÀI SẢN"]


def test_a_failing_balance_identity_rejects_with_no_number(tmp_path):
    response = standard_vib(tmp_path, resources=1001.5).ask("Tổng tài sản của VIB cuối năm 2024")
    assert response.status == ResponseStatus.REJECTED
    assert response.calculation is None and not response.evidence
    assert "không đưa ra con số" in response.error_message
    assert check(response, "bank_identity_total_assets").status == "FAIL"


def test_one_printed_unit_is_rounding(tmp_path):
    response = standard_vib(tmp_path, resources=1001.0).ask("Tổng tài sản của VIB cuối năm 2024")
    assert response.status == ResponseStatus.SUCCESS


def test_without_the_total_resources_row_liabilities_plus_equity_is_used(tmp_path):
    passing = standard_vib(tmp_path / "a", resources=None).ask("Tổng tài sản của VIB cuối năm 2024")
    assert passing.status == ResponseStatus.SUCCESS
    assert "Tổng nợ phải trả + Tổng vốn chủ sở hữu" in check(passing, "bank_identity_total_assets").message
    failing = standard_vib(tmp_path / "b", resources=None, equity=150.0).ask("Tổng tài sản của VIB cuối năm 2024")
    assert failing.status == ResponseStatus.REJECTED and failing.calculation is None


def test_an_identity_that_cannot_run_is_a_warning_not_a_pass(tmp_path):
    response = standard_vib(tmp_path, resources=None, liabilities=None).ask("Tài sản cố định của VIB cuối năm 2024")
    assert response.status == ResponseStatus.WARNING
    assert response.calculation.value == 30 * M
    identity = check(response, "bank_identity_total_assets")
    assert identity.status == "NOT_RUN"
    assert identity.message in response.verification.warnings
    assert identity.message.startswith("Chưa đối chiếu được")


def test_total_liabilities_must_add_up_with_equity(tmp_path):
    passing = standard_vib(tmp_path / "a").ask("Tổng nợ phải trả của VIB cuối năm 2024")
    assert passing.status == ResponseStatus.SUCCESS and passing.calculation.value == 900 * M
    # Total assets agree with the total resources row, but the liabilities row does not add up.
    failing = standard_vib(tmp_path / "b", liabilities=899.0 - 5).ask("Tổng nợ phải trả của VIB cuối năm 2024")
    assert failing.status == ResponseStatus.REJECTED and failing.calculation is None
    assert check(failing, "bank_identity_liabilities").status == "FAIL"


def test_loans_identity_guards_gross_loans_and_provision(tmp_path):
    passing = standard_vib(tmp_path / "a").ask("Tổng dư nợ cho vay của VIB cuối năm 2024")
    assert passing.status == ResponseStatus.WARNING  # the gross-loans note is shown
    assert passing.calculation.value == 600 * M
    assert check(passing, "bank_identity_loans").status == "PASS"
    assert any("số gộp" in note for note in passing.resolution.assumptions)
    failing = standard_vib(tmp_path / "b", net=570.0).ask("Dự phòng rủi ro cho vay khách hàng của VIB cuối năm 2024")
    assert failing.status == ResponseStatus.REJECTED and failing.calculation is None
    assert check(failing, "bank_identity_loans").status == "FAIL"


def test_profit_after_tax_identity_catches_a_shifted_tax_row(tmp_path):
    # EIB 2021 separate: OCR shifted the tax rows, so the profit-after-tax key holds the tax.
    report = Report("VIB", 2024).balance(2024).income(2024, after=40.0)
    response = app_over(tmp_path, report).ask("Lợi nhuận sau thuế của VIB năm 2024")
    assert response.status == ResponseStatus.REJECTED and response.calculation is None
    assert check(response, "bank_identity_profit_after_tax").status == "FAIL"
    good = app_over(tmp_path / "b", Report("VIB", 2024).balance(2024).income(2024)).ask("Lợi nhuận sau thuế của VIB năm 2024")
    assert good.status == ResponseStatus.SUCCESS and good.calculation.value == 160 * M


def test_provision_expense_identity_uses_rows_printed_beside_it(tmp_path):
    # NVB X.2: a restructuring row between the provision and profit before tax, printed positive
    # under the "expenses positive" convention: 300 - 60 - 40 = 200.
    report = Report("VIB", 2024, convention="expenses_positive").balance(2024).income(
        2024, before_provision=300.0, provision=60.0, extra=40.0, before_tax=200.0, tax=40.0, after=160.0)
    response = app_over(tmp_path, report).ask("Chi phí dự phòng rủi ro tín dụng của VIB năm 2024")
    assert response.status in ANSWERED
    assert response.calculation.value == 60 * M
    assert check(response, "bank_identity_provision").status == "PASS"
    assert check(response, "bank_identity_profit_after_tax").status == "PASS"
    broken = Report("VIB", 2024, convention="expenses_positive").balance(2024).income(
        2024, before_provision=300.0, provision=60.0, extra=None, before_tax=200.0, tax=40.0, after=160.0)
    rejected = app_over(tmp_path / "b", broken).ask("Chi phí dự phòng rủi ro tín dụng của VIB năm 2024")
    assert rejected.status == ResponseStatus.REJECTED and rejected.calculation is None


def test_provisions_are_read_by_size(tmp_path):
    report = Report("VIB", 2024).balance(2024, provision=-20.0).balance(
        2023, total=900.0, resources=900.0, liabilities=810.0, equity=90.0, gross=500.0, provision=-25.0, net=475.0
    ).income(2024)
    app = app_over(tmp_path, report)
    single = app.ask("Dự phòng rủi ro cho vay khách hàng của VIB cuối năm 2024")
    assert single.calculation.value == 20 * M
    assert any("theo độ lớn" in note for note in single.resolution.assumptions)
    highest = app.ask("Dự phòng rủi ro cho vay khách hàng lớn nhất của VIB trong các năm 2023 và 2024")
    assert highest.calculation.value == 25 * M and highest.calculation.answer_label == "2023"
    growth = app.ask("Tăng trưởng dự phòng rủi ro cho vay khách hàng của VIB năm 2024 so với năm 2023")
    assert growth.calculation.value == pytest.approx((20 - 25) / 25)
    ratio = app.ask("Tỷ lệ trích lập dự phòng rủi ro tín dụng trên lợi nhuận trước thuế của VIB năm 2024")
    assert ratio.calculation.value == pytest.approx(100 / 200)


def test_a_provision_reversal_is_not_read_as_an_expense(tmp_path):
    # The row adds to profit (printed positive under "expenses in parentheses"): 300 + 50 = 350.
    report = Report("VIB", 2024).balance(2024).income(2024, provision=50.0, before_tax=350.0, tax=-70.0, after=280.0)
    response = app_over(tmp_path, report).ask("Chi phí dự phòng rủi ro tín dụng của VIB năm 2024")
    assert response.status == ResponseStatus.ERROR and response.calculation is None
    assert "hoàn nhập" in response.error_message


def test_the_latest_report_wins_with_a_warning(tmp_path):
    older = Report("VIB", 2023).balance(2023, provision=-20.0, gross=600.0, net=580.0).income(2023)
    newer = Report("VIB", 2024).balance(2024, total=1100.0, resources=1100.0, liabilities=990.0, equity=110.0).balance(
        2023, provision=-22.0, gross=602.0, net=580.0).income(2024)
    response = app_over(tmp_path, older, newer).ask("Dự phòng rủi ro cho vay khách hàng của VIB cuối năm 2023")
    assert response.status == ResponseStatus.WARNING
    assert response.calculation.value == 22 * M
    assert response.evidence[0].report_year == 2024
    comparative = check(response, "bank_comparative")
    assert comparative.status == "WARNING" and "báo cáo mới nhất" in comparative.message


def test_two_values_in_the_latest_report_refuse(tmp_path):
    report = Report("VIB", 2024).balance(2024)
    report.add(2024, "total_assets", "TỔNG TÀI SẢN", 1200.0, row=17, page=10)
    response = app_over(tmp_path, report).ask("Tổng tài sản của VIB cuối năm 2024")
    assert response.status == ResponseStatus.ERROR and response.calculation is None


def test_a_flagged_fact_never_answers(tmp_path):
    report = Report("VIB", 2024)
    report.add(2024, "total_assets", "TỔNG TÀI SẢN", 1000.0, row=7, flag="duplicate_document")
    response = app_over(tmp_path, report).ask("Tổng tài sản của VIB cuối năm 2024")
    assert response.status == ResponseStatus.ERROR and response.calculation is None


def test_gold_deposit_row_counts_as_deposits_and_shows_its_wording(tmp_path):
    report = Report("VIB", 2024).balance(2024, deposits=None)
    report.add(2024, None, "1. Tiền, vàng gửi tại các TCTD khác", 45.0, row=11)
    report.add(2024, None, "III. Tiền, vàng gửi tại các TCTD khác và cho vay các TCTD khác", 70.0, row=12)
    response = app_over(tmp_path, report).ask("Tiền gửi tại các TCTD khác của VIB cuối năm 2024")
    assert response.status == ResponseStatus.WARNING
    assert response.calculation.value == 45 * M
    assert response.evidence[0].original_label == "1. Tiền, vàng gửi tại các TCTD khác"
    assert any("Tiền, vàng gửi" in warning for warning in response.verification.warnings)


def test_two_banks_difference_in_question_order(tmp_path):
    first = Report("VIB", 2024, scope="separate").balance(2024, total=1000.0, resources=1000.0)
    second = Report("ACB", 2024, scope="separate").balance(2024, total=700.0, resources=700.0, liabilities=600.0)
    response = app_over(tmp_path, first, second).ask(
        "Chênh lệch tổng tài sản cuối năm 2024 của công ty mẹ VIB và công ty mẹ ACB là bao nhiêu triệu đồng?")
    assert response.status in ANSWERED and response.calculation.value == 300 * M


def test_unscoped_finance_company_answer(tmp_path):
    report = Report("EVF", 2024, scope="other").balance(2024)
    response = app_over(tmp_path, report).ask("Tổng tài sản của EVF cuối năm 2024")
    assert response.status == ResponseStatus.WARNING and response.calculation.value == 1000 * M
    assert any("không ghi riêng/hợp nhất" in note for note in response.resolution.assumptions)


def test_banks_never_read_circular_200_lines(tmp_path):
    # A Circular 200 fact typed for a bank ticker (line 270) is never used for that bank.
    report = Report("VIB", 2024).balance(2024)
    mini = build_mini_facts()
    mini["schema_family"] = SCHEMA_FAMILY_CIRCULAR_200
    stray = mini[(mini["ticker"] == "ZQX") & (mini["line_code"] == "270")].head(1).copy()
    stray["ticker"] = "VIB"
    stray["fact_id"] = "VIB_stray_270"
    frame = pd.concat([mini, stray, pd.DataFrame(report.facts)], ignore_index=True)
    path = tmp_path / "facts.parquet"
    frame.to_parquet(path, index=False)
    response = FinRAGApplication(parquet_path=path).ask("Tổng tài sản của VIB cuối năm 2024")
    assert response.calculation.value == 1000 * M
    assert [e.fact_id for e in response.evidence] != ["VIB_stray_270"]
    assert all(e.line_code is None for e in response.evidence)


def test_unsupported_bank_question_gets_the_bank_refusal(tmp_path):
    response = standard_vib(tmp_path).ask("Chi phí lãi và các chi phí tương tự của VIB năm 2024")
    assert response.status == ResponseStatus.ERROR
    assert response.error_message == BANK_REFUSAL


def test_bank_questions_never_reach_layer_3(tmp_path):
    provider = MockProvider([])  # any call would fail the test
    report = Report("VIB", 2024).balance(2024).income(2024)
    app = app_over(tmp_path, report, llm_planner=LLMPlanner(provider))
    assert app.ask("Chi phí lãi của VIB năm 2024").status == ResponseStatus.ERROR
    assert app.ask("Tổng tài sản của VIB cuối năm 2024").status == ResponseStatus.SUCCESS
    assert provider.calls == []


def test_circular_200_answers_do_not_change(tmp_path):
    question = "Tổng tài sản ZQX năm 2024"
    with_bank = standard_vib(tmp_path / "a").ask(question)
    mini = build_mini_facts()
    (tmp_path / "b").mkdir()
    mini.to_parquet(tmp_path / "b" / "facts.parquet", index=False)
    without_bank = FinRAGApplication(parquet_path=tmp_path / "b" / "facts.parquet").ask(question)
    assert with_bank.status == without_bank.status
    assert with_bank.calculation.value == without_bank.calculation.value
    assert [e.fact_id for e in with_bank.evidence] == [e.fact_id for e in without_bank.evidence]
    assert [c.name for c in with_bank.verification.checks] == [c.name for c in without_bank.verification.checks]


# ---------------------------------------------------------------------------
# General wordings (all companies).
# ---------------------------------------------------------------------------

def final_op(question):
    program = plan_question(question)
    assert program is not None, question
    return program.step(program.final_step_id).op


def test_increase_compared_with_reads_growth_or_amount():
    assert final_op("Doanh thu thuần của ZQX năm 2024 tăng bao nhiêu % so với năm 2023?") == "pct_change"
    assert final_op("Doanh thu thuần của ZQX năm 2024 tăng bao nhiêu tỷ đồng so với năm 2023?") == "diff"
    assert plan_question("Doanh thu thuần của ZQX năm 2024 tăng bao nhiêu so với năm 2023?") is None
    assert plan_question("Doanh thu thuần của ZQX tăng bao nhiêu % trong năm 2024?") is None
    assert plan_question("Doanh thu thuần của ZQX năm 2024 tăng bao nhiêu % so với ZQY?") is None
    lookups = [s.year for s in plan_question("Doanh thu thuần của ZQX năm 2023 tăng bao nhiêu % so với năm 2024?").steps if s.op == "lookup"]
    assert lookups == [2024, 2023]  # the later year over the earlier, as for "tăng trưởng"


def test_do_chenh_lech_is_a_difference():
    assert final_op("Độ chênh lệch doanh thu thuần của ZQX giữa năm 2024 và năm 2023 là bao nhiêu?") == "diff"


def test_share_in_reads_a_ratio():
    program = plan_question("Tỷ trọng tài sản cố định vô hình trong tổng tài sản cố định của ZQX cuối năm 2024 là bao nhiêu %?")
    assert program.step(program.final_step_id).op == "ratio"
    assert [s.item for s in program.steps if s.op == "lookup"] == ["intangible_fixed_assets", "fixed_assets"]
    assert plan_question("Tài sản cố định vô hình và tài sản cố định của ZQX trong năm 2024") is None


# ---------------------------------------------------------------------------
# Real data: the development questions phase 2 was counted for.
# ---------------------------------------------------------------------------

# Development question ID -> (value in triệu VND or a ratio, answer label); from the count file.
EXPECTED = {
    11: 39_849_011, 33: 4_354_219, 40: 4_642_334, 44: 332_023_043, 64: 521_117_123, 82: 11_658_653,
    88: 80_394_022, 152: 31_500_625, 183: 25_352_217, 197: 877_765, 205: 8_563_053, 220: 1_740_391_368,
    235: 1_339_925, 242: 1_017_134, 272: 477_839_594, 329: 16_085_199, 647: 0.3746, 671: 0.5724,
    692: 0.0120, 694: 0.8153, 875: 547_263_169.25, 886: 4_270_530, 967: 40_469_060,
    780: 1_113_749, 783: 700_372_245, 753: 998_801,
}
REFUSED = (2, 104, 317, 609, 738, 751, 754, 756, 757, 771, 819, 928)


@pytest.fixture(scope="module")
def real():
    if not (PARQUET_PATH.exists() and QUESTIONS_PATH.exists() and DEV_IDS_PATH.exists()):
        pytest.skip("needs data/processed/financial_facts.parquet and the ViFinQA questions")
    frame = pd.read_parquet(PARQUET_PATH, columns=["schema_family"])
    if not (frame["schema_family"] == SCHEMA_FAMILY_CREDIT_INSTITUTION).any():
        pytest.skip("the parquet has no credit-institution facts (rebuild with scripts/prepare_data.py)")
    dev = set(json.loads(DEV_IDS_PATH.read_text(encoding="utf-8"))["ids"])
    questions = {}
    with QUESTIONS_PATH.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if int(row["id"]) in dev:  # development questions only; the sealed set is never read
                questions[int(row["id"])] = row["question"]
    return FinRAGApplication(parquet_path=PARQUET_PATH), questions


@pytest.mark.parametrize("question_id", sorted(EXPECTED))
def test_counted_development_questions_are_answered(real, question_id):
    app, questions = real
    response = app.ask(questions[question_id])
    assert response.status in ANSWERED, response.error_message
    value = response.calculation.value
    expected = EXPECTED[question_id]
    if response.calculation.unit == "VND":
        assert value / M == pytest.approx(expected, abs=0.01)
    else:
        assert value == pytest.approx(expected, abs=5e-5)


@pytest.mark.parametrize("question_id", REFUSED)
def test_look_alike_development_questions_stay_refused(real, question_id):
    app, questions = real
    response = app.ask(questions[question_id])
    assert response.status == ResponseStatus.ERROR and response.calculation is None


def test_eib_2021_separate_shifted_tax_rows_are_caught(real):
    # In EIB's 2021 separate report OCR shifted the tax rows, so its profit-after-tax key holds the
    # tax. The identity fails on that report; the answer for 2021 comes from the 2022 report (K22),
    # whose rows add up, and says that the reports differ.
    app, _ = real
    retriever = app.retriever
    facts = retriever.bank_facts("EIB", 2021, "separate")
    shifted = next(
        fact for fact in facts
        if fact.document_id == "EIB_financial_statements_2021_separate" and fact.bank_item == "profit_after_tax"
    )
    from src.financial.program.bank import bank_identity_checks
    identity = bank_identity_checks("#0", "bank_profit_after_tax", shifted, facts)
    assert [c.status for c in identity] == ["FAIL"]
    response = app.ask("Lợi nhuận sau thuế của công ty mẹ EIB năm 2021 là bao nhiêu triệu đồng?")
    assert response.status == ResponseStatus.WARNING
    assert response.evidence[0].report_year == 2022
    assert response.calculation.value == 1_021_083 * M
    assert check(response, "bank_comparative").status == "WARNING"


# ---------------------------------------------------------------------------
# Codex review round 1 (2026-11-26).
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "Tổng tài sản của VIB năm 2024 tăng trung bình bao nhiêu % so với năm 2021?",
        "Tổng tài sản của ZQX năm 2024 tăng trung bình bao nhiêu % so với năm 2021?",
        "Tổng tài sản của VIB năm 2024 tăng bình quân bao nhiêu triệu đồng so với năm 2021?",
    ],
)
def test_average_increase_compared_with_is_refused(question):
    # P4.5 policy: no average growth or difference; "tăng ... so với" must not bypass it.
    assert plan_question(question) is None


def test_average_increase_of_a_bank_is_not_answered(tmp_path):
    report = Report("VIB", 2024).balance(2024).balance(2021).income(2024)
    response = app_over(tmp_path, report).ask("Tổng tài sản của VIB năm 2024 tăng trung bình bao nhiêu % so với năm 2021?")
    assert response.status == ResponseStatus.ERROR and response.calculation is None


def test_conflicting_total_resources_rows_do_not_pass(tmp_path):
    # Assets 1,000; two total-resources rows 1,000 and 1,200; liabilities 900 + equity 100.
    report = Report("VIB", 2024).balance(2024)
    report.add(2024, "total_liabilities_and_equity", "TỔNG NỢ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", 1200.0, row=20, page=10)
    response = app_over(tmp_path, report).ask("Tổng tài sản của VIB cuối năm 2024")
    identity = check(response, "bank_identity_total_assets")
    assert identity.status != "PASS"
    assert response.status != ResponseStatus.SUCCESS
    assert "Không có dòng" not in identity.message


def test_unknown_unit_reference_rows_make_the_identity_not_run(tmp_path):
    report = Report("VIB", 2024).balance(2024)
    frame_facts = []
    for fact in report.facts:
        if fact["bank_item"] == "total_liabilities_and_equity":
            fact = {**fact, "unit": None, "unit_status": "unknown", "unit_scale": 1.0, "value": 1000.0 * M}
        frame_facts.append(fact)
    report.facts = frame_facts
    response = app_over(tmp_path, report).ask("Tổng tài sản của VIB cuối năm 2024")
    identity = check(response, "bank_identity_total_assets")
    assert identity.status == "NOT_RUN"
    assert identity.message in response.verification.warnings


def test_unknown_unit_duplicate_reference_row_is_not_run_not_a_conflict(tmp_path):
    # Two total-resources rows both print 1,000: one declared in millions, one with an unknown unit
    # (scale 1). Their normalized values differ only because the unit is unknown, so no conflict
    # can be established: NOT_RUN with a warning, not FAIL.
    report = Report("VIB", 2024).balance(2024)
    report.add(2024, "total_liabilities_and_equity", "TỔNG NỢ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", 1000.0, row=20, page=10)
    report.facts[-1] = {**report.facts[-1], "unit": None, "unit_status": "unknown", "unit_scale": 1.0}
    response = app_over(tmp_path, report).ask("Tổng tài sản của VIB cuối năm 2024")
    identity = check(response, "bank_identity_total_assets")
    assert identity.status == "NOT_RUN"
    assert identity.message in response.verification.warnings
