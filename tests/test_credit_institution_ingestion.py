"""Credit-institution (bank) face statements, read from fixtures reduced from ViFinQA OCR pages.

Each fixture keeps the heading lines of a real page and a subset of its ``<tr>``
rows copied verbatim; the source report and page are named above each fixture.
Because rows were dropped, row indexes in fact IDs differ from the full page.
"""

import math
from pathlib import Path

import pytest

from src.financial.schema import (
    SCHEMA_FAMILY_CIRCULAR_200,
    SCHEMA_FAMILY_CREDIT_INSTITUTION,
    DocumentRecord,
    FinancialFact,
)
from src.ingestion.credit_institution import (
    ColumnPeriod,
    column_period,
    extract_credit_institution_facts,
    is_credit_institution,
    mark_duplicate_documents,
)
from src.ingestion.loader import extract_table_blocks, parse_report_metadata_from_path
from src.ingestion.table_parser import create_table_record


def document(document_id: str) -> DocumentRecord:
    ticker, year = document_id.split("_")[0], document_id.split("_")[3]
    path = Path("data/external/ViFinQA/financial_statements") / ticker / year / document_id / f"{document_id}_extracted.txt"
    return DocumentRecord(**parse_report_metadata_from_path(path))


def extract(document_id: str, pages: dict):
    doc = document(document_id)
    page_list = sorted(pages.items())
    tables = {
        number: [create_table_record(raw, doc.document_id, number, index)
                 for index, raw in enumerate(extract_table_blocks(text))]
        for number, text in page_list
    }
    return extract_credit_institution_facts(doc, page_list, tables)


def page(*parts: str) -> str:
    return "\n".join(parts) + "\n"


def keyed(facts):
    return {(fact.bank_item, fact.year): fact for fact in facts if fact.bank_item}


def labelled(facts, label):
    return [fact for fact in facts if fact.original_label == label]


# VCB_financial_statements_2015_consolidated, pages 8, 9 and 10 (balance sheet, code + label layout).
VCB_2015_P8 = page(
    "Ngân hàng Thương mại Cổ phần Ngoại thương Việt Nam",
    "Mẫu B02/TCTD-HN",
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT",
    "tại ngày 31 tháng 12 năm 2015",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>31/12/2015 Triệu VND</td><td>31/12/2014 Triệu VND (Trình bày lại)</td></tr>'
    '<tr><td>A</td><td>TÀI SẢN</td><td></td><td></td><td></td></tr>'
    '<tr><td>III</td><td>Tiền gửi tại và cho vay các tổ chức tín dụng khác</td><td>6</td><td>131.527.373</td><td>146.076.521</td></tr>'
    '<tr><td>1</td><td>Tiền gửi tại các tổ chức tín dụng khác</td><td></td><td>92.587.537</td><td>88.909.474</td></tr>'
    '<tr><td>2</td><td>Cho vay các tổ chức tín dụng khác</td><td></td><td>38.939.836</td><td>57.189.924</td></tr>'
    '<tr><td>3</td><td>Dự phòng rủi ro</td><td></td><td>-</td><td>(22.877)</td></tr>'
    '<tr><td>VI</td><td>Cho vay khách hàng</td><td></td><td>378.541.826</td><td>316.253.747</td></tr>'
    '<tr><td>1</td><td>Cho vay khách hàng</td><td>8</td><td>387.151.704</td><td>323.338.118</td></tr>'
    '<tr><td>2</td><td>Dự phòng rủi ro cho vay khách hàng</td><td>9</td><td>(8.609.878)</td><td>(7.084.371)</td></tr>'
    '<tr><td>X</td><td>Tài sản cố định</td><td></td><td>5.039.473</td><td>4.464.529</td></tr>'
    '<tr><td>2</td><td>Tài sản cố định vô hình</td><td>13</td><td>1.653.851</td><td>1.635.525</td></tr>'
    '<tr><td></td><td>TỔNG TÀI SẢN CÓ</td><td></td><td>674.394.640</td><td>576.995.651</td></tr>'
    "</table>",
)
VCB_2015_P9 = page(
    "Ngân hàng Thương mại Cổ phần Ngoại thương Việt Nam",
    "Mẫu B02/TCTD-HN",
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT",
    "tại ngày 31 tháng 12 năm 2015 (tiếp theo)",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>31/12/2015Triệu VND</td><td>31/12/2014Triệu VND(Trình bày lại)</td></tr>'
    '<tr><td>B</td><td>NỘ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU</td><td></td><td></td><td></td></tr>'
    '<tr><td>II</td><td>Tiền gửi và vay các tổ chức tín dụng khác</td><td>16</td><td>72.135.381</td><td>43.237.798</td></tr>'
    '<tr><td>1</td><td>Tiền gửi của các tổ chức tín dụng khác</td><td></td><td>51.743.682</td><td>33.697.181</td></tr>'
    '<tr><td>2</td><td>Vay các tổ chức tín dụng khác</td><td></td><td>20.391.699</td><td>9.540.617</td></tr>'
    '<tr><td>III</td><td>Tiền gửi của khách hàng</td><td>17</td><td>500.528.267</td><td>422.203.780</td></tr>'
    '<tr><td></td><td>TỔNG NỘ PHẢI TRẢ</td><td></td><td>629.222.298</td><td>533.522.888</td></tr>'
    '<tr><td></td><td>TỔNG VỐN CHỦ SỞ HỮU</td><td>21(a)</td><td>45.172.342</td><td>43.472.763</td></tr>'
    '<tr><td></td><td>TỔNG NỘ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU</td><td></td><td>674.394.640</td><td>576.995.651</td></tr>'
    "</table>",
)
VCB_2015_P10 = page(
    "Ngân hàng Thương mại Cổ phần Ngoại thương Việt Nam",
    "Mẫu B02/TCTD-HN",
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT",
    "tại ngày 31 tháng 12 năm 2015 (tiếp theo)",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>31/12/2015Triệu VND</td><td>31/12/2014Triệu VND(Trình bày lại)</td></tr>'
    '<tr><td>STT</td><td colspan="4">CÁC CHỈ TIÊU NGOÀI BẢNG CÂN ĐỐI KẾ TOÁN</td></tr>'
    '<tr><td>1</td><td>Bảo lãnh vay vốn</td><td></td><td>74.143</td><td>150.024</td></tr>'
    "</table>",
)
# Same report, pages 11 and 12 (income statement over two pages, expenses in parentheses).
VCB_2015_P11 = page(
    "Ngân hàng Thương mại Cổ phần Ngoại thương Việt Nam",
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KÌNH DOANH HỢP NHẤT cho năm tài chính kết thúc ngày 31 tháng 12 năm 2015",
    "Mẫu B03/TCTD-HN",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>Năm kết thúc 31/12/2015 Triệu VND</td><td>Năm kết thúc 31/12/2014 Triệu VND (Trình bày lại)</td></tr>'
    '<tr><td>1</td><td>Thu nhập lãi và các khoản thu nhập tương tự</td><td>22</td><td>31.360.729</td><td>28.222.389</td></tr>'
    '<tr><td>2</td><td>Chi phí lãi và các chi phí tương tự</td><td>23</td><td>(15.907.697)</td><td>(16.213.598)</td></tr>'
    '<tr><td>I</td><td>Thu nhập lãi thuần</td><td></td><td>15.453.032</td><td>12.008.791</td></tr>'
    '<tr><td>VIII</td><td>CHI PHÍ HOẠT ĐỘNG</td><td>30</td><td>(8.306.249)</td><td>(6.849.726)</td></tr>'
    '<tr><td>IX</td><td>Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng</td><td></td><td>12.895.548</td><td>10.435.512</td></tr>'
    '<tr><td>X</td><td>Chi phí dự phòng rủi ro tín dụng</td><td>31</td><td>(6.068.091)</td><td>(4.591.445)</td></tr>'
    '<tr><td>XI</td><td>TỔNG LỢI NHUẬN TRƯỚC THUÊ</td><td></td><td>6.827.457</td><td>5.844.067</td></tr>'
    "</table>",
)
VCB_2015_P12 = page(
    "Ngân hàng Thương mại Cổ phần Ngoại thương Việt Nam",
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KÍNH DOANH HỢP NHẤT cho năm tài chính kết thúc ngày 31 tháng 12 năm 2015 (tiếp theo)",
    "Mâu B03/TCTD-HN",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>Năm kết thúc 31/12/2015 Triệu VND</td><td>Năm kết thúc 31/12/2014 Triệu VND (Trình bày lại)</td></tr>'
    '<tr><td>XII</td><td>Chi phí thuế thu nhập doanh nghiệp</td><td></td><td>(1.495.390)</td><td>(1.258.357)</td></tr>'
    '<tr><td>XIII</td><td>LỢI NHUẬN SAU THUẾ</td><td></td><td>5.332.067</td><td>4.585.710</td></tr>'
    '<tr><td>XV</td><td>Lãi cơ bản trên cổ phiếu (VND)</td><td>21(c)</td><td>1.626</td><td>1.533</td></tr>'
    "</table>",
)
VCB_2015 = "VCB_financial_statements_2015_consolidated"


def test_credit_institution_tickers_are_the_22_banks_and_evf():
    assert is_credit_institution("VCB") and is_credit_institution("evf")
    assert not is_credit_institution("SSI") and not is_credit_institution("BVH")


def test_code_and_label_layout_keys_the_allowlisted_rows():
    facts = extract(VCB_2015, {8: VCB_2015_P8}).facts
    items = keyed(facts)

    assert items[("deposits_at_other_credit_institutions", 2015)].value == 92_587_537
    assert items[("customer_loans_net", 2015)].value == 378_541_826
    assert items[("customer_loans_gross", 2015)].value == 387_151_704
    assert items[("customer_loan_loss_provision", 2015)].value == -8_609_878
    assert items[("fixed_assets", 2015)].value == 5_039_473
    assert items[("intangible_fixed_assets", 2015)].value == 1_653_851
    total = items[("total_assets", 2014)]
    assert total.value == 576_995_651 and total.is_comparative and total.report_year == 2015
    assert "Trình bày lại" in total.period_label

    gross = items[("customer_loans_gross", 2015)]
    assert gross.fact_id == f"{VCB_2015}_p8_t0_r7_c3"
    assert (gross.line_code, gross.printed_code, gross.original_label) == (None, "1", "Cho vay khách hàng")
    assert items[("customer_loans_net", 2015)].printed_code == "VI"
    assert (gross.statement_type, gross.schema_family) == ("balance_sheet", SCHEMA_FAMILY_CREDIT_INSTITUTION)
    assert (gross.unit, gross.unit_scale, gross.unit_status) == ("triệu VND", 1_000_000.0, "declared")
    # The section heading and the interbank provision are read but carry no key.
    assert all(fact.bank_item is None for fact in labelled(facts, "Tiền gửi tại và cho vay các tổ chức tín dụng khác"))
    assert all(fact.bank_item is None for fact in labelled(facts, "Dự phòng rủi ro"))


def test_signed_value_makes_the_loan_provision_a_deduction_without_changing_value():
    items = keyed(extract(VCB_2015, {8: VCB_2015_P8}).facts)
    provision = items[("customer_loan_loss_provision", 2015)]
    assert (provision.value, provision.signed_value, provision.raw_value_str) == (-8_609_878, -8_609_878, "(8.609.878)")
    net, gross = items[("customer_loans_net", 2015)], items[("customer_loans_gross", 2015)]
    assert net.signed_value == gross.signed_value + provision.signed_value


def test_deposits_of_other_banks_are_not_deposits_at_other_banks():
    facts = extract(VCB_2015, {8: VCB_2015_P8, 9: VCB_2015_P9}).facts
    items = keyed(facts)
    assert all(fact.bank_item is None for fact in labelled(facts, "Tiền gửi của các tổ chức tín dụng khác"))
    assert items[("deposits_at_other_credit_institutions", 2015)].value == 92_587_537
    assert items[("customer_deposits", 2015)].value == 500_528_267
    assert items[("total_liabilities", 2015)].value == 629_222_298  # printed "TỔNG NỘ PHẢI TRẢ"
    assert items[("total_equity", 2015)].value == 45_172_342
    assert items[("total_liabilities_and_equity", 2015)].value == 674_394_640


def test_balance_sheet_ends_at_its_grand_total():
    facts = extract(VCB_2015, {8: VCB_2015_P8, 9: VCB_2015_P9, 10: VCB_2015_P10}).facts
    assert facts and all(fact.page in (8, 9) for fact in facts)


def test_income_statement_over_two_pages_with_expenses_in_parentheses():
    facts = extract(VCB_2015, {11: VCB_2015_P11, 12: VCB_2015_P12}).facts
    items = keyed(facts)
    assert {fact.sign_convention for fact in facts} == {"expenses_in_parentheses"}
    assert items[("interest_income", 2015)].value == 31_360_729
    expense = items[("interest_expense", 2015)]
    assert (expense.value, expense.signed_value) == (-15_907_697, -15_907_697)
    assert items[("net_interest_income", 2015)].value == 15_453_032
    assert items[("profit_before_provision", 2015)].value == 12_895_548
    assert items[("credit_provision_expense", 2015)].signed_value == -6_068_091
    assert items[("profit_before_tax", 2015)].value == 6_827_457  # printed "TRƯỚC THUÊ"
    assert items[("income_tax_expense", 2014)].signed_value == -1_258_357
    assert items[("profit_after_tax", 2015)].page == 12
    eps = labelled(facts, "Lãi cơ bản trên cổ phiếu (VND)")
    assert [(fact.value, fact.unit, fact.unit_scale) for fact in eps] == [(1626, "VND", 1.0), (1533, "VND", 1.0)]
    assert all(fact.bank_item is None for fact in eps)


# MBB_financial_statements_2024_separate, pages 10 and 13 (label first, no code column).
MBB_2024_P10 = page(
    "Ngân hàng Thương mại Cổ phần Quân đội",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH RIÊNG",
    "tại ngày 31 tháng 12 năm 2024",
    "B02/TCTD",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>31/12/2024 triệu đồng</td><td>31/12/2023 triệu đồng</td></tr>'
    '<tr><td colspan="4">TÀI SẢN</td></tr>'
    '<tr><td>Tiền gửi và cho vay các tổ chức tín dụng khác</td><td>7</td><td>72.305.188</td><td>45.785.808</td></tr>'
    '<tr><td>Tiền gửi tại các tổ chức tín dụng khác</td><td></td><td>69.423.256</td><td>43.816.386</td></tr>'
    '<tr><td>Cho vay các tổ chức tín dụng khác</td><td></td><td>2.881.932</td><td>1.969.422</td></tr>'
    '<tr><td>Cho vay khách hàng</td><td></td><td>724.673.270</td><td>568.479.542</td></tr>'
    '<tr><td>Cho vay khách hàng</td><td>10</td><td>734.594.094</td><td>577.862.946</td></tr>'
    '<tr><td>Dự phòng rủi ro cho vay khách hàng</td><td>11</td><td>(9.920.824)</td><td>(9.383.404)</td></tr>'
    '<tr><td>TỔNG TÀI SẢN</td><td></td><td>1.067.158.251</td><td>902.044.947</td></tr>'
    "</table>",
)
MBB_2024_P13 = page(
    "Ngân hàng Thương mại Cổ phần Quân đội",
    "B03/TCTD",
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG RIÊNG",
    "cho năm kết thúc ngày 31 tháng 12 năm 2024",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Năm 2024 triệu đồng</td><td>Năm 2023 triệu đồng</td></tr>'
    '<tr><td>Thu nhập lãi và các khoản thu nhập tương tự Chi phí lãi và các chi phí tương tự</td><td></td><td>61.597.454(27.295.019)</td><td>61.922.957(29.972.397)</td></tr>'
    '<tr><td>Thu nhập lãi thuần</td><td>27</td><td>34.302.435</td><td>31.950.560</td></tr>'
    '<tr><td>CHI PHÍ HOẠT ĐỘNG</td><td>34</td><td>(13.163.942)</td><td>(11.390.384)</td></tr>'
    '<tr><td>Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng</td><td></td><td>34.130.765</td><td>27.682.690</td></tr>'
    '<tr><td>Chi phí dự phòng rủi ro tín dụng</td><td>35</td><td>(6.491.449)</td><td>(2.994.687)</td></tr>'
    '<tr><td>TỔNG LỢI NHUẬN TRƯỚC THUẾ</td><td></td><td>27.639.316</td><td>24.688.003</td></tr>'
    '<tr><td>Chi phí thuế thu nhập doanh nghiệp</td><td></td><td>(5.443.952)</td><td>(4.857.460)</td></tr>'
    '<tr><td>LỢI NHUẬN SAU THUẾ</td><td></td><td>22.195.364</td><td>19.830.543</td></tr>'
    "</table>",
)
MBB_2024 = "MBB_financial_statements_2024_separate"


def test_label_first_layout_has_no_printed_codes():
    facts = extract(MBB_2024, {10: MBB_2024_P10}).facts
    items = keyed(facts)
    assert items[("customer_loans_gross", 2024)].value == 734_594_094
    assert items[("deposits_at_other_credit_institutions", 2023)].value == 43_816_386
    assert items[("total_assets", 2024)].value == 1_067_158_251
    assert {fact.printed_code for fact in facts} == {None}
    assert items[("total_assets", 2024)].fact_id == f"{MBB_2024}_p10_t0_r8_c2"


def test_glued_cells_are_flagged_unread_and_never_keyed():
    facts = extract(MBB_2024, {13: MBB_2024_P13}).facts
    glued = labelled(facts, "Thu nhập lãi và các khoản thu nhập tương tự Chi phí lãi và các chi phí tương tự")
    assert [fact.raw_value_str for fact in glued] == ["61.597.454(27.295.019)", "61.922.957(29.972.397)"]
    assert all(math.isnan(fact.value) and fact.quality_flag == "glued_numeric_cell" for fact in glued)
    assert all(fact.bank_item is None and fact.signed_value is None for fact in glued)
    items = keyed(facts)
    assert items[("income_tax_expense", 2024)].value == -5_443_952
    assert items[("profit_after_tax", 2024)].value == 22_195_364
    # The operating-expense row alone sets the sign convention when interest expense is unreadable.
    assert items[("credit_provision_expense", 2024)].signed_value == -6_491_449


# NVB_financial_statements_2022_consolidated, pages 9 and 13 (codes inside labels, opening-date column,
# expenses printed as positive numbers).
NVB_2022_P9 = page(
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN QUỐC DÂN",
    "Mẫu số: B02/TCTD-HN",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH HỢP NHẤT",
    "Tại ngày 31 tháng 12 năm 2022",
    "Đơn vị tính: Triệu đồng Việt Nam",
    "<table>"
    '<tr><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>31/12/2022</td><td>01/01/2022</td></tr>'
    '<tr><td colspan="4">A. TÀI SẢN</td></tr>'
    '<tr><td>III. Tiền gửi và cho vay các TCTD khác</td><td>V.03</td><td>11.658.654</td><td>3.201.164</td></tr>'
    '<tr><td>1. Tiền gửi tại các TCTD khác</td><td></td><td>11.658.654</td><td>3.064.610</td></tr>'
    '<tr><td>VI. Cho vay khách hàng</td><td></td><td>46.762.611</td><td>40.923.404</td></tr>'
    '<tr><td>1. Cho vay khách hàng</td><td>V.04.1</td><td>47.722.273</td><td>41.615.019</td></tr>'
    '<tr><td>2. Dự phòng rủi ro cho vay khách hàng</td><td>V.04.2</td><td>(959.662)</td><td>(691.615)</td></tr>'
    "</table>",
)
NVB_2022_P13 = page(
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN QUỐC DÂN",
    "Mẫu số: B03/TCTD-HN",
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG HỢP NHẤT",
    "Năm tài chính kết thúc ngày 31 tháng 12 năm 2022",
    "Đơn vị tính: Triệu đồng Việt Nam",
    "<table>"
    '<tr><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>Năm 2022</td><td>Năm 2021</td></tr>'
    '<tr><td>1. Thu nhập lãi và các khoản thu nhập tương tự</td><td>VI.16</td><td>4.763.294</td><td>5.542.515</td></tr>'
    '<tr><td>2. Chi phí lãi và các chi phí tương tự</td><td>VI.17</td><td>3.831.517</td><td>4.283.296</td></tr>'
    '<tr><td>I. Thu nhập lãi thuần</td><td></td><td>931.777</td><td>1.259.219</td></tr>'
    '<tr><td>VIII. Chi phí hoạt động</td><td>VI.22</td><td>1.027.681</td><td>950.593</td></tr>'
    '<tr><td>IX. Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng</td><td></td><td>309.313</td><td>751.514</td></tr>'
    '<tr><td>X.1 Chi phí dự phòng rủi ro tín dụng</td><td></td><td>268.075</td><td>243.057</td></tr>'
    '<tr><td>X.2 Các khoản xử lý theo phương án cơ cấu lại NH</td><td></td><td>40.000</td><td>506.147</td></tr>'
    '<tr><td>XI. Tổng lợi nhuận trước thuế</td><td></td><td>1.238</td><td>2.310</td></tr>'
    '<tr><td>XII. Chi phí thuế Thu nhập doanh nghiệp</td><td>VI.23</td><td>1.230</td><td>910</td></tr>'
    '<tr><td>XIII. Lợi nhuận sau thuế Thu nhập doanh nghiệp</td><td></td><td>8</td><td>1.400</td></tr>'
    '<tr><td>XV. Lãi cơ bản trên cổ phiếu (VNĐ/1 cổ phiếu)</td><td>VI.15.2</td><td>0,02</td><td>3</td></tr>'
    "</table>",
)
NVB_2022 = "NVB_financial_statements_2022_consolidated"


def test_codes_printed_inside_labels_are_split_off_without_changing_the_label():
    facts = extract(NVB_2022, {9: NVB_2022_P9}).facts
    items = keyed(facts)
    net = items[("customer_loans_net", 2022)]
    assert (net.printed_code, net.original_label, net.value) == ("VI", "VI. Cho vay khách hàng", 46_762_611)
    assert items[("customer_loans_gross", 2022)].printed_code == "1"
    assert items[("deposits_at_other_credit_institutions", 2022)].value == 11_658_654
    assert (net.unit, net.unit_scale) == ("triệu VND", 1_000_000.0)


def test_opening_date_column_is_the_previous_year_end():
    items = keyed(extract(NVB_2022, {9: NVB_2022_P9}).facts)
    opening = items[("customer_loans_gross", 2021)]
    assert (opening.value, opening.period_label, opening.is_comparative) == (41_615_019, "01/01/2022", True)
    assert ("customer_loans_gross", 2022) in items and ("customer_loans_gross", 2023) not in items


@pytest.mark.parametrize("header", [
    "Số đầu năm 2024", "Số đầu năm 2024 Triệu đồng", "Đầu năm 2024", "01/01/2024", "Số dư đầu kỳ 2024",
    "Số dư đầu năm 2024 VND", "Số đầu năm", "Đầu năm", "Số dư đầu kỳ", "Số đầu năm (Trình bày lại)",
])
def test_opening_wording_is_the_previous_year_end_with_or_without_a_year(header):
    assert column_period(header, "balance_sheet", 2024) == ColumnPeriod(2023, "opening")


@pytest.mark.parametrize("header", ["Số cuối năm 2024", "31/12/2024", "Số cuối năm", "Cuối năm 2024 Triệu đồng"])
def test_closing_wording_is_the_report_year_end(header):
    assert column_period(header, "balance_sheet", 2024) == ColumnPeriod(2024, "closing")


@pytest.mark.parametrize("header", [
    "Số cuối năm Số đầu năm 2024",
    "Số cuối năm 31/12/2024 Số đầu năm 01/01/2024",
    "Số cuối năm 31/12/2024 Số đầu năm",
])
def test_a_title_naming_both_the_opening_and_the_closing_balance_has_no_period(header):
    assert column_period(header, "balance_sheet", 2024) == ColumnPeriod(None, "unknown")


@pytest.mark.parametrize("header, expected", [
    ("Số đầu năm 2024 (31/12/2023)", ColumnPeriod(2023, "opening")),
    ("Số đầu năm (31/12/2023)", ColumnPeriod(2023, "opening")),
    ("Số đầu năm 2024 (ngày 31 tháng 12 năm 2023)", ColumnPeriod(2023, "opening")),
    ("Số đầu năm 01/01/2024", ColumnPeriod(2023, "opening")),
    ("Số cuối năm 31/12/2024", ColumnPeriod(2024, "closing")),
    ("Ngày 31 tháng 12năm 2023Triệu đồng", ColumnPeriod(2023, "closing")),
    ("Tại ngày 31.12.2024Triệu đồng", ColumnPeriod(2024, "closing")),
])
def test_an_explicit_date_sets_the_year_of_an_opening_or_closing_title(header, expected):
    assert column_period(header, "balance_sheet", 2024) == expected


@pytest.mark.parametrize("header", [
    "Số đầu năm 2024 (31/12/2022)",
    "Số đầu năm 2024 (01/01/2023)",
    "Số cuối năm 2024 (31/12/2023)",
    "31/12/2023 01/01/2023",
])
def test_a_date_that_disagrees_with_the_title_year_has_no_period(header):
    assert column_period(header, "balance_sheet", 2024) == ColumnPeriod(None, "unknown")


# ABB_financial_statements_2020_consolidated, page 9: real rows; the column titles, printed there as
# "Số cuối năm Triệu đồng" and "Số đầu năm Triệu đồng", are given a year (constructed) as other reports print them.
ABB_2020_P9_YEARS = page(
    "Ngân hàng Thương mại Cổ phần An Bình",
    "BẢNG CẦN ĐỐI KẾ TOẢN HỢP NHẤT",
    "ngày 31 tháng 12 năm 2020",
    "B02/TCTD-HN",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Số cuối năm 2020 Triệu đồng</td><td>Số đầu năm 2020 Triệu đồng</td></tr>'
    '<tr><td colspan="4">TÀI SẢN</td></tr>'
    '<tr><td>Tiền gửi tại các TCTD khác</td><td>7.1</td><td>24.886.890</td><td>9.706.163</td></tr>'
    '<tr><td>Cho vay khách hàng</td><td></td><td>62.588.033</td><td>56.070.111</td></tr>'
    '<tr><td>Cho vay khách hàng</td><td>10</td><td>63.293.151</td><td>56.802.965</td></tr>'
    '<tr><td>Dự phòng rủi ro cho vay khách hàng</td><td>12</td><td>(705.118)</td><td>(732.854)</td></tr>'
    "</table>",
)


def test_opening_column_with_a_year_is_the_previous_year_end():
    items = keyed(extract("ABB_financial_statements_2020_consolidated", {9: ABB_2020_P9_YEARS}).facts)
    closing = items[("deposits_at_other_credit_institutions", 2020)]
    opening = items[("deposits_at_other_credit_institutions", 2019)]
    assert (closing.value, closing.is_comparative) == (24_886_890, False)
    assert (opening.value, opening.is_comparative, opening.period_label) == (
        9_706_163, True, "Số đầu năm 2020 Triệu đồng")
    assert items[("customer_loans_gross", 2019)].value == 56_802_965


def test_expenses_printed_positive_get_a_negative_signed_value():
    facts = extract(NVB_2022, {13: NVB_2022_P13}).facts
    items = keyed(facts)
    assert {fact.sign_convention for fact in facts} == {"expenses_positive"}
    expense = items[("interest_expense", 2022)]
    assert (expense.value, expense.signed_value) == (3_831_517, -3_831_517)
    provision = items[("credit_provision_expense", 2022)]
    assert (provision.printed_code, provision.signed_value) == ("X.1", -268_075)
    assert items[("income_tax_expense", 2022)].signed_value == -1_230
    assert items[("profit_after_tax", 2022)].value == 8
    assert all(fact.bank_item is None for fact in labelled(facts, "X.2 Các khoản xử lý theo phương án cơ cấu lại NH"))
    eps = labelled(facts, "XV. Lãi cơ bản trên cổ phiếu (VNĐ/1 cổ phiếu)")
    assert [(fact.value, fact.unit, fact.unit_scale) for fact in eps] == [(0.02, "VND", 1.0), (3.0, "VND", 1.0)]


# OCB_financial_statements_2024_separate, page 10 (amounts in full đồng).
OCB_2024_P10 = page(
    "Ngân hàng Thương mại Cổ phần Phương Đông",
    "BÁO CẢO TÌNH HÌNH TÀI CHÍNH RIÊNG",
    "tại ngày 31 tháng 12 năm 2024",
    "B02/TCTD",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Số cuối năm VND</td><td>Số đầu năm VND</td></tr>'
    '<tr><td colspan="4">TÀI SẢN</td></tr>'
    '<tr><td>Tiền gửi tại các TCTD khác</td><td>7.1</td><td>38.922.550.757.631</td><td>32.303.914.945.061</td></tr>'
    '<tr><td>Cho vay khách hàng</td><td></td><td>168.295.145.827.686</td><td>144.704.316.896.607</td></tr>'
    '<tr><td>Cho vay khách hàng</td><td>9</td><td>170.844.469.638.663</td><td>147.206.466.215.571</td></tr>'
    '<tr><td>Dự phòng rủi ro cho vay khách hàng</td><td>10</td><td>(2.549.323.810.977)</td><td>(2.502.149.318.964)</td></tr>'
    "</table>",
)


def test_full_dong_unit_and_closing_balance_words():
    items = keyed(extract("OCB_financial_statements_2024_separate", {10: OCB_2024_P10}).facts)
    deposits = items[("deposits_at_other_credit_institutions", 2024)]
    assert (deposits.value, deposits.unit, deposits.unit_scale) == (38_922_550_757_631, "VND", 1.0)
    assert items[("customer_loans_gross", 2023)].value == 147_206_466_215_571  # "Số đầu năm"


# ACB_financial_statements_2017_consolidated, pages 7 and 9 (two header rows; off-balance-sheet heading).
ACB_2017_P7 = page(
    "NGÂN HÀNG THƯƠNG MẠI CÓ PHẦN Á CHÂU",
    "Mẫu B02/TCTD-HN",
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT",
    "<table>"
    '<tr><td rowspan="2" colspan="2"></td><td rowspan="2">Thuyết minh</td><td colspan="2">Tại ngày</td></tr>'
    '<tr><td>31.12.2017 Triệu VND</td><td>31.12.2016 Triệu VND</td></tr>'
    '<tr><td>A</td><td>TÀI SẢN</td><td></td><td></td><td></td></tr>'
    '<tr><td>VI</td><td>Cho vay khách hàng</td><td></td><td>196.668.756</td><td>161.604.426</td></tr>'
    '<tr><td>1</td><td>Cho vay khách hàng</td><td>9</td><td>198.513.394</td><td>163.401.221</td></tr>'
    '<tr><td>2</td><td>Dự phòng rủi ro cho vay khách hàng</td><td>9.7</td><td>(1.844.638)</td><td>(1.796.795)</td></tr>'
    '<tr><td></td><td>TỔNG TÀI SẢN</td><td></td><td>284.316.123</td><td>233.680.877</td></tr>'
    "</table>",
)
ACB_2017_P9 = page(
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN Á CHÂU",
    "Mẫu B02/TCTD-HN",
    "BÀNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT (tiếp theo)",
    "CÁC CHỈ TIÊU NGOÀI BÀNG CÂN ĐỐI KẾ TOÁN",
    "<table>"
    '<tr><td rowspan="2" colspan="2"></td><td rowspan="2">Thuyết minh</td><td colspan="2">Tại ngày</td></tr>'
    '<tr><td>31.12.2017 Triệu VND</td><td>31.12.2016 Triệu VND</td></tr>'
    '<tr><td>1</td><td>Bảo lãnh vay vốn</td><td>38.1</td><td>47.071</td><td>60.862</td></tr>'
    "</table>",
)


def test_two_header_rows_and_off_balance_sheet_heading():
    facts = extract("ACB_financial_statements_2017_consolidated", {7: ACB_2017_P7, 9: ACB_2017_P9}).facts
    items = keyed(facts)
    assert items[("customer_loans_gross", 2017)].value == 198_513_394
    assert items[("total_assets", 2016)].value == 233_680_877
    assert items[("total_assets", 2017)].period_label == "Tại ngày 31.12.2017 Triệu VND"
    assert all(fact.page == 7 for fact in facts)


# SHB_financial_statements_2016_separate, pages 9 and 10 (the total is repeated at the top of page 10).
SHB_2016_P9 = page(
    "Ngân hàng Thương mại Cổ phần Sài Gòn - Hà Nội",
    "Báo cáo kết quả hoạt động kinh doanh riêng cho năm kết",
    "thúc ngày 31 tháng 12 năm 2016",
    "Mâu B03/TCTD",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>2016Triệu VND</td><td>2015Triệu VND</td></tr>'
    '<tr><td>IX</td><td>Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng</td><td></td><td>2.327.245</td><td>1.858.541</td></tr>'
    '<tr><td>X</td><td>Chi phí dự phòng rủi ro tín dụng</td><td>29</td><td>(1.250.527)</td><td>(842.126)</td></tr>'
    '<tr><td>XI</td><td>Tổng lợi nhuận trước thuế</td><td></td><td>1.076.718</td><td>1.016.415</td></tr>'
    "</table>",
)
SHB_2016_P10 = page(
    "Ngân hàng Thương mại Cổ phần Sài Gòn - Hà Nội",
    "Báo cáo kết quả hoạt động kinh doanh riêng cho năm kết thúc",
    "ngày 31 tháng 12 năm 2016 (tiếp theo)",
    "Mẫu B03/TCTD",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>2016Triệu VND</td><td>2015Triệu VND</td></tr>'
    '<tr><td>XI</td><td>Tổng lợi nhuận trước thuế</td><td></td><td>1.076.718</td><td>1.016.415</td></tr>'
    '<tr><td>XII</td><td>Chi phí thuế thu nhập doanh nghiệp</td><td>30</td><td>(214.927)</td><td>(221.771)</td></tr>'
    '<tr><td>XIII</td><td>Lợi nhuận sau thuế</td><td></td><td>861.791</td><td>794.644</td></tr>'
    "</table>",
)


def test_total_repeated_at_the_top_of_the_next_page_is_keyed_once():
    doc = "SHB_financial_statements_2016_separate"
    facts = extract(doc, {9: SHB_2016_P9, 10: SHB_2016_P10}).facts
    totals = labelled(facts, "Tổng lợi nhuận trước thuế")
    assert [(fact.page, fact.bank_item, fact.quality_flag) for fact in totals] == [
        (9, "profit_before_tax", None), (9, "profit_before_tax", None),
        (10, None, "carried_forward_row"), (10, None, "carried_forward_row"),
    ]
    assert keyed(facts)[("profit_after_tax", 2016)].value == 861_791


# KLB_financial_statements_2017_consolidated, pages 9 and 10 (total marked as brought forward).
KLB_2017_P9 = page(
    "Ngân hàng Thương mại Cổ phần Kiên Long 40 – 42 – 44 Phạm Hồng Thái, Phường Vĩnh Thanh Vân Thành phố Rạch Giá, Tỉnh Kiên Giang, Việt Nam Báo cáo kết quả hoạt động kinh doanh hợp nhất cho năm kết thúc ngày 31 tháng 12 năm 2017",
    "Mẫu B03/TCTD-HN",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>2017 Triệu VND</td><td>2016 Triệu VND</td></tr>'
    '<tr><td>IX</td><td>Lợi nhuận thuần từ hoạt động kinh doanh trước chi phí dự phòng rủi ro tín dụng</td><td></td><td>320.951</td><td>243.665</td></tr>'
    '<tr><td>X</td><td>Chi phí dự phòng rủi ro tín dụng</td><td>28</td><td>(68.757)</td><td>(92.029)</td></tr>'
    '<tr><td>XI</td><td>Tổng lợi nhuận trước thuế (mang sang trang sau)</td><td></td><td>252.194</td><td>151.636</td></tr>'
    "</table>",
)
KLB_2017_P10 = page(
    "Ngân hàng Thương mại Cổ phần Kiên Long 40 – 42 – 44 Phạm Hồng Thái, Phường Vĩnh Thanh Vân Thành phố Rạch Giá, Tỉnh Kiên Giang, Việt Nam Báo cáo kết quả hoạt động kinh doanh hợp nhất cho năm kết thúc ngày 31 tháng 12 năm 2017 (tiếp theo)",
    "Mẫu B03/TCTD-HN",
    "<table>"
    '<tr><td colspan="2"></td><td>Thuyết minh</td><td>2017Triệu VND</td><td>2016Triệu VND</td></tr>'
    '<tr><td>XI</td><td>Tổng lợi nhuận trước thuế(mang sang từ trang trước)</td><td></td><td>252.194</td><td>151.636</td></tr>'
    '<tr><td>XII</td><td>Chi phí thuế thu nhập doanh nghiệp</td><td>29</td><td>(50.501)</td><td>(30.646)</td></tr>'
    '<tr><td>XIII</td><td>Lợi nhuận sau thuế</td><td></td><td>201.693</td><td>120.990</td></tr>'
    "</table>",
)


def test_total_brought_forward_from_the_previous_page_is_flagged():
    facts = extract("KLB_financial_statements_2017_consolidated", {9: KLB_2017_P9, 10: KLB_2017_P10}).facts
    brought = labelled(facts, "Tổng lợi nhuận trước thuế(mang sang từ trang trước)")
    assert {(fact.bank_item, fact.quality_flag) for fact in brought} == {(None, "carried_forward_row")}
    items = keyed(facts)
    assert items[("profit_before_tax", 2017)].page == 9
    assert items[("income_tax_expense", 2017)].value == -50_501


# HDB_financial_statements_2023_separate_1, page 7 (fourth-quarter interim report, Thông tư 27/2021).
HDB_2023_INTERIM_P7 = page(
    "Ngân hàng TMCP Phát triển Thành phố Hồ Chí Minh",
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG RIÊNG",
    "Cho giai đoạn từ ngày 01.01.2023 đến ngày 31.12.2023",
    "Mẫu số B03a/TCTD",
    "<table>"
    '<tr><td rowspan="2"></td><td rowspan="2">Thuyết minh</td><td colspan="2">Quý 4</td><td colspan="2">Lũy kế từ đầu năm đến cuối quý này</td></tr>'
    '<tr><td>Kỳ nàyTriệu đồng</td><td>Kỳ trướcTriệu đồng</td><td>Kỳ nàyTriệu đồng</td><td>Kỳ trướcTriệu đồng</td></tr>'
    '<tr><td>Thu nhập lãi và các khoản thu nhập tương tự</td><td>VI.14</td><td>14.108.261</td><td>8.498.364</td><td>47.040.720</td><td>28.273.920</td></tr>'
    '<tr><td>Chi phí lãi và các khoản chi phí tương tự</td><td>VI.15</td><td>(7.870.774)</td><td>(4 734 152)</td><td>(29 735.917)</td><td>(14 892 577)</td></tr>'
    '<tr><td>Thu nhập lãi thuần</td><td></td><td>6.237.487</td><td>3.764.212</td><td>17.304.803</td><td>13.381.343</td></tr>'
    "</table>",
)


def test_quarterly_interim_report_is_flagged_and_keeps_its_periods():
    extraction = extract("HDB_financial_statements_2023_separate_1", {7: HDB_2023_INTERIM_P7})
    assert extraction.interim
    facts = extraction.facts
    assert facts and {fact.quality_flag for fact in facts} == {"interim_report"}
    expense = labelled(facts, "Chi phí lãi và các khoản chi phí tương tự")
    assert [(fact.year, fact.raw_value_str) for fact in expense] == [
        (2023, "(7.870.774)"), (2022, "(4 734 152)"), (2023, "(29 735.917)"), (2022, "(14 892 577)"),
    ]
    assert expense[1].value == -4_734_152  # thousands separated by spaces
    assert math.isnan(expense[2].value)    # spaces and a dot mixed: not read


# VPB_financial_statements_2023, page 9 (the file name names no scope; the page says "RIÊNG").
VPB_2023_P9 = page(
    "Ngân hàng Thương mại Cổ phần Việt Nam Thịnh Vương",
    "B02/TCTD",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH RIÊNG",
    "tại ngày 31 tháng 12 năm 2023",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Ngày 31 tháng 12 năm 2023 Triệu đồng</td><td>Ngày 31 tháng 12 năm 2022 Triệu đồng</td></tr>'
    '<tr><td colspan="4">TÀI SẢN</td></tr>'
    '<tr><td>Tiền gửi tại các TCTD khác</td><td>7.1</td><td>96.334.542</td><td>53.885.009</td></tr>'
    "</table>",
)


def test_scope_is_read_from_the_statements_when_the_file_name_has_none():
    extraction = extract("VPB_financial_statements_2023", {9: VPB_2023_P9})
    assert document("VPB_financial_statements_2023").statement_scope == "other"
    assert (extraction.document.statement_scope, extraction.document.scope_source) == ("separate", "content")
    assert extraction.document.schema_family == SCHEMA_FAMILY_CREDIT_INSTITUTION
    assert {fact.statement_scope for fact in extraction.facts} == {"separate"}
    assert keyed(extraction.facts)[("deposits_at_other_credit_institutions", 2023)].value == 96_334_542


def test_scope_from_the_file_name_is_kept_when_the_statements_agree():
    extraction = extract(VCB_2015, {8: VCB_2015_P8})
    assert (extraction.document.statement_scope, extraction.document.scope_source) == ("consolidated", "file_name")
    assert {fact.quality_flag for fact in extraction.facts} == {None}


# Constructed: the VPB 2023 p9 title "... RIÊNG" under the consolidated form code "B02/TCTD-HN",
# in a file named consolidated. (No bank report in the corpus prints two scopes today.)
VPB_2023_P9_TWO_SCOPES = VPB_2023_P9.replace("B02/TCTD\n", "B02/TCTD-HN\n")


def test_pages_that_print_two_scopes_flag_every_fact_and_keep_the_file_scope():
    assert "B02/TCTD-HN" in VPB_2023_P9_TWO_SCOPES
    extraction = extract("VPB_financial_statements_2023_consolidated", {9: VPB_2023_P9_TWO_SCOPES})
    assert (extraction.document.statement_scope, extraction.document.scope_source) == ("consolidated", "file_name")
    assert extraction.facts and {fact.quality_flag for fact in extraction.facts} == {"scope_conflict"}
    assert extraction.diagnostics.get("scope_conflict") == 1


def test_pages_that_print_two_scopes_leave_a_file_without_scope_unresolved():
    extraction = extract("VPB_financial_statements_2023", {9: VPB_2023_P9_TWO_SCOPES})
    assert (extraction.document.statement_scope, extraction.document.scope_source) == ("other", "file_name")
    assert extraction.facts and {fact.quality_flag for fact in extraction.facts} == {"scope_conflict"}
    assert {fact.statement_scope for fact in extraction.facts} == {"other"}


# NVB_financial_statements_2023_consolidated, pages 10, 11 and 12 (page 12 misreads "Triệu" as "Trên").
NVB_2023_HEAD = (
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN QUỐC DÂN",
    "Mẫu số: B02/TCTD-HN",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH HỢP NHẤT",
    "Tại ngày 31 tháng 12 năm 2023",
)
NVB_2023_P10 = page(*NVB_2023_HEAD, "Đơn vị tính: Triệu đồng Việt Nam",
    "<table>"
    '<tr><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>31/12/2023</td><td>01/01/2023</td></tr>'
    '<tr><td>IX. Tài sản cố định</td><td></td><td>785.746</td><td>743.115</td></tr>'
    "</table>",
)
NVB_2023_P11 = page(*NVB_2023_HEAD, "Đơn vị tính: Triệu đồng Việt Nam",
    "<table>"
    '<tr><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>31/12/2023</td><td>01/01/2023</td></tr>'
    '<tr><td>II. Tiền gửi và vay các TCTD khác</td><td>V.10</td><td>9.030.301</td><td>8.517.244</td></tr>'
    "</table>",
)
NVB_2023_P12 = page(*NVB_2023_HEAD, "Đơn vị tính: Trên đồng Việt Nam",
    "<table>"
    '<tr><td>CHÌ TIÊU</td><td>Thuyếtmính</td><td>31/12/2023</td><td>01/01/2023</td></tr>'
    '<tr><td>VIII. Vốn và các quỹ</td><td>V.15</td><td>5.094.672</td><td>5.764.228</td></tr>'
    "</table>",
)


def test_a_page_whose_unit_disagrees_with_the_report_is_flagged():
    facts = extract("NVB_financial_statements_2023_consolidated",
                    {10: NVB_2023_P10, 11: NVB_2023_P11, 12: NVB_2023_P12}).facts
    flags = {fact.page: fact.quality_flag for fact in facts}
    assert flags == {10: None, 11: None, 12: "unit_conflict"}
    assert {fact.unit for fact in facts if fact.page != 12} == {"triệu VND"}


# Constructed from NVB 2023 consolidated p12: its first row stays under the misread unit line and
# the next real rows of the same table are moved to a following page that prints no unit line, as
# a continued statement page does. (In the corpus no table inherits a conflicting unit today.)
NVB_2023_P13_CONTINUED = page(
    "<table>"
    '<tr><td>1 Vốn cua TCTD</td><td></td><td>5.571.911</td><td>5.571.911</td></tr>'
    '<tr><td>2 Quỹ của TCTD</td><td></td><td>157.516</td><td>157.516</td></tr>'
    "</table>",
)


def test_a_table_that_inherits_a_conflicting_unit_is_flagged_too():
    facts = extract("NVB_financial_statements_2023_consolidated",
                    {10: NVB_2023_P10, 11: NVB_2023_P11, 12: NVB_2023_P12, 13: NVB_2023_P13_CONTINUED}).facts
    continued = [fact for fact in facts if fact.page == 13]
    assert continued and {(fact.unit, fact.unit_status) for fact in continued} == {("VND", "inferred")}
    assert {fact.page: fact.quality_flag for fact in facts} == {
        10: None, 11: None, 12: "unit_conflict", 13: "unit_conflict"}


# Constructed from NVB 2023 consolidated p12: the unit is printed in its column titles instead of a
# unit line, and two following pages continue its table without titles, so they inherit those titles.
NVB_2023_P12_UNIT_IN_TITLES = page(*NVB_2023_HEAD,
    "<table>"
    '<tr><td>CHÌ TIÊU</td><td>Thuyếtmính</td><td>31/12/2023 VND</td><td>01/01/2023 VND</td></tr>'
    '<tr><td>VIII. Vốn và các quỹ</td><td>V.15</td><td>5.094.672</td><td>5.764.228</td></tr>'
    "</table>",
)
NVB_2023_P14_CONTINUED = page(
    "<table>"
    '<tr><td>5 Lợi nhuận chưa phân phối</td><td></td><td>(634.755)</td><td>34.801</td></tr>'
    "</table>",
)


def test_titles_inherited_by_continued_tables_do_not_vote_for_their_unit():
    pages = {10: NVB_2023_P10, 11: NVB_2023_P11, 12: NVB_2023_P12_UNIT_IN_TITLES,
             13: NVB_2023_P13_CONTINUED, 14: NVB_2023_P14_CONTINUED}
    facts = extract("NVB_financial_statements_2023_consolidated", pages).facts
    assert {fact.page: fact.unit for fact in facts} == {
        10: "triệu VND", 11: "triệu VND", 12: "VND", 13: "VND", 14: "VND"}
    assert {fact.page: fact.quality_flag for fact in facts} == {
        10: None, 11: None, 12: "unit_conflict", 13: "unit_conflict", 14: "unit_conflict"}


# VIB_financial_statements_2018_consolidated, page 8 (English column titles).
VIB_2018_P8 = page(
    "Ngân hàng Thương mại Cổ phần Quốc tế Việt Nam",
    "B02/TCTD-HN",
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẮT (tiếp theo)",
    "tại ngày 31 tháng 12 năm 2018",
    "<table>"
    '<tr><td></td><td>Notes</td><td>31/12/2018VND million</td><td>31/12/2017VND million</td></tr>'
    '<tr><td colspan="4">TÀI SẢN</td></tr>'
    '<tr><td>Tiền gửi tại các TCTD khác</td><td>7.1</td><td>7.723.631</td><td>9.389.716</td></tr>'
    "</table>",
)


def test_english_million_title_is_millions_of_dong():
    deposits = keyed(extract("VIB_financial_statements_2018_consolidated", {8: VIB_2018_P8}).facts)[
        ("deposits_at_other_credit_institutions", 2018)]
    assert (deposits.value, deposits.unit, deposits.unit_scale) == (7_723_631, "triệu VND", 1_000_000.0)


# KLB_financial_statements_2018_consolidated, page 8 (column titles printed as a table of their own).
KLB_2018_P8 = page(
    "Ngân hàng Thương mại Cổ phần Kiên Long",
    "Băng cân đối kế toán hợp nhất tại ngày 31 tháng 12 năm",
    "2018 (tiêp theo)",
    "Mẫu B02/TCTD-HN",
    "<table>"
    '<tr><td>Thuyết</td><td>31/12/2018</td><td>31/12/2017</td></tr>'
    '<tr><td>minh</td><td>Triệu VND</td><td>Triệu VND</td></tr>'
    "</table>",
    "B NỘ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU",
    "NỘ PHẢI TRẢ",
    "<table>"
    '<tr><td>III</td><td>Tiền gửi của khách hàng</td><td>20</td><td>29.206.157</td><td>26.124.192</td></tr>'
    "</table>",
)


def test_column_titles_printed_as_their_own_table_apply_to_the_next_table():
    items = keyed(extract("KLB_financial_statements_2018_consolidated", {8: KLB_2018_P8}).facts)
    deposits = items[("customer_deposits", 2017)]
    assert (deposits.value, deposits.unit, deposits.printed_code) == (26_124_192, "triệu VND", "III")
    assert deposits.fact_id == "KLB_financial_statements_2018_consolidated_p8_t1_r0_c4"


# MSB_financial_statements_2016_separate, page 8 (header cells span an empty row).
MSB_2016_P8 = page(
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN HÀNG HẢI VIỆT NAM",
    "Bảng cân đối kế toán riêng tại ngày 31 tháng 12 năm 2016 (tiếp theo)",
    "Mẫu B02/TCTD",
    "<table>"
    '<tr><td rowspan="2" colspan="2"></td><td rowspan="2">Thuyết minh</td><td rowspan="2">31/12/2016Triệu VND</td><td rowspan="2">31/12/2015Triệu VND</td></tr>'
    "<tr></tr>"
    '<tr><td colspan="5">VỐN CHỦ SỞ HỮU</td></tr>'
    '<tr><td>VIII</td><td>Vốn và các quỹ</td><td></td><td></td><td></td></tr>'
    '<tr><td>1</td><td>Vốn của TCTD</td><td>23</td><td>11.879.878</td><td>12.035.628</td></tr>'
    '<tr><td></td><td>TỔNG VỐN CHỦ SỞ HỮU</td><td>23</td><td>13.576.485</td><td>13.587.336</td></tr>'
    '<tr><td></td><td>TỔNG NỘ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU</td><td></td><td>92.293.871</td><td>104.779.489</td></tr>'
    "</table>",
)


def test_header_cells_spanning_an_empty_row_keep_the_columns_aligned():
    facts = extract("MSB_financial_statements_2016_separate", {8: MSB_2016_P8}).facts
    items = keyed(facts)
    assert items[("total_equity", 2016)].value == 13_576_485
    assert items[("total_liabilities_and_equity", 2015)].value == 104_779_489
    capital = labelled(facts, "Vốn của TCTD")
    assert [(fact.year, fact.value, fact.fact_id[-5:]) for fact in capital] == [
        (2016, 11_879_878, "r3_c3"), (2015, 12_035_628, "r3_c4"),
    ]


# STB_financial_statements_2016_separate, pages 12 and 13 (the cash-flow heading sits inside a table).
STB_2016_P12 = page(
    "Ngân hàng Thương mại Cổ phần Sài Gòn Thương Tín",
    "BÁO CÁO KẾT QUẢ HOAT ĐỘNG KINH DOANH RIÊNG",
    "cho năm tài chính kết thúc ngày 31 tháng 12 năm 2016",
    "B03/TCTD",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Năm nay Triệu đồng</td><td>Năm trước Triệu đồng</td></tr>'
    '<tr><td>Thu nhập lãi và các khoản thu nhập tương tự</td><td>24</td><td>17.446.566</td><td>15.436.555</td></tr>'
    '<tr><td>Chi phí lãi và các chi phí tương tự</td><td>25</td><td>(13.715.943)</td><td>(9.201.103)</td></tr>'
    "</table>",
)
STB_2016_P13 = page(
    "Ngân hàng Thương mại Cổ phần Sài Gòn Thương Tín",
    "<table>"
    '<tr><td>BÁO CÁO LƯU CHUYÊN TIÊN TỆ RIÊNGcho năm tài chính kết thúc ngày 31 tháng 12 năm 2016</td><td>B04/TCTD</td></tr>'
    "</table>",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Năm nay Triệu đồng</td><td>Năm trước Triệu đồng</td></tr>'
    '<tr><td>Thu nhập lãi và các khoản thu nhập tương tự nhận được</td><td></td><td>17.385.567</td><td>15.215.160</td></tr>'
    "</table>",
)


def test_cash_flow_heading_inside_a_table_ends_the_income_statement():
    facts = extract("STB_financial_statements_2016_separate", {12: STB_2016_P12, 13: STB_2016_P13}).facts
    assert {fact.page for fact in facts} == {12}
    items = keyed(facts)
    assert items[("interest_income", 2016)].value == 17_446_566  # "Năm nay"
    assert items[("interest_expense", 2015)].value == -9_201_103  # "Năm trước"


# EIB_financial_statements_2025_consolidated, page 8 (section III and its sub-row 1 share a label).
EIB_2025_P8 = page(
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN XUẤT NHẬP KHẦU VIỆT NAM",
    "MÃU B02/TCTD-HN",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH HỢP NHẤT",
    "Tại ngày 31 tháng 12 năm 2025",
    "Đơn vị: Triệu VND",
    "<table>"
    '<tr><td>STT</td><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>Số cuối năm</td><td>Số đầu năm</td></tr>'
    '<tr><td>A.</td><td>TÀI SẢN</td><td></td><td></td><td></td></tr>'
    '<tr><td>III.</td><td>Tiền gửi tại các TCTD khác</td><td>7</td><td>42.348.308</td><td>29.829.638</td></tr>'
    '<tr><td>1.</td><td>Tiền gửi tại các TCTD khác</td><td></td><td>42.348.308</td><td>29.829.638</td></tr>'
    "</table>",
)


def test_section_and_its_sub_row_with_one_label_key_the_sub_row():
    facts = extract("EIB_financial_statements_2025_consolidated", {8: EIB_2025_P8}).facts
    deposits = [fact for fact in facts if fact.original_label == "Tiền gửi tại các TCTD khác"]
    assert [(fact.printed_code, fact.bank_item) for fact in deposits] == [
        ("III", None), ("III", None), ("1", "deposits_at_other_credit_institutions"), ("1", "deposits_at_other_credit_institutions"),
    ]
    assert keyed(facts)[("deposits_at_other_credit_institutions", 2024)].value == 29_829_638


# SGB_financial_statements_2020_separate, page 8 (a gross-loan cell lost a digit: "14.669.51").
SGB_2020_P8 = page(
    "NGÂN HÀNG TMCP SÀI GÒN CÔNG THƯƠNG",
    "Mẫu số: B02/TCTD",
    "BẢNG CÂN ĐỐI KẾ TOÁN RIÊNG",
    "Ngày 31 tháng 12 năm 2020",
    "<table>"
    '<tr><td rowspan="2">A - TÀI SẢN</td><td rowspan="2">Thuyết minh</td><td rowspan="2">Số cuối năm</td><td>Đơn vị tính: triệu VND</td></tr>'
    '<tr><td>Số đầu năm</td></tr>'
    '<tr><td>VI. Cho vay khách hàng</td><td></td><td>15.330.785</td><td>14.442.297</td></tr>'
    '<tr><td>1. Cho vay khách hàng</td><td>V.5</td><td>15.447.550</td><td>14.669.51</td></tr>'
    '<tr><td>2. Dự phòng rủi ro cho vay khách hàng</td><td>V.6</td><td>(116.765)</td><td>(116.765)</td></tr>'
    "</table>",
)


def test_broken_digit_groups_are_flagged_and_the_clean_column_confirms_the_loans():
    facts = extract("SGB_financial_statements_2020_separate", {8: SGB_2020_P8}).facts
    items = keyed(facts)
    broken = items[("customer_loans_gross", 2019)]
    assert (broken.raw_value_str, broken.quality_flag) == ("14.669.51", "malformed_numeric_cell")
    assert math.isnan(broken.value)
    assert items[("customer_loans_gross", 2020)].value == 15_447_550
    assert items[("customer_loans_net", 2020)].unit == "triệu VND"


# KLB_financial_statements_2019_consolidated, page 8 (older wording that includes gold deposits).
KLB_2019_P8 = page(
    "NGÂN HÀNG TMCP KIÊN LONG",
    "BÁO CÁO TÀI CHÍNH HỢP NHẤT",
    "Cho năm tài chính kết thúc ngày 31 tháng 12 năm 2019",
    "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT",
    "Ngày 31 tháng 12 năm 2019",
    "<table>"
    '<tr><td>A - TÀI SẢN</td><td>Thuyết minh</td><td>Số cuối năm</td><td>Số đầu năm</td></tr>'
    '<tr><td>III. Tiền, vàng gửi tại các TCTD khác và cho vay các TCTD khác</td><td></td><td>9.877.201</td><td>5.399.327</td></tr>'
    '<tr><td>1. Tiền, vàng gửi tại các TCTD khác</td><td>V.3</td><td>9.877.201</td><td>5.399.327</td></tr>'
    "</table>",
)


def test_a_wording_outside_the_allowlist_is_read_but_not_keyed():
    facts = extract("KLB_financial_statements_2019_consolidated", {8: KLB_2019_P8}).facts
    gold = labelled(facts, "1. Tiền, vàng gửi tại các TCTD khác")
    assert [(fact.year, fact.value, fact.printed_code) for fact in gold] == [(2019, 9_877_201, "1"), (2018, 5_399_327, "1")]
    assert all(fact.bank_item is None for fact in facts)


def test_restated_comparative_column_is_kept_with_its_own_report():
    items = keyed(extract(VCB_2015, {8: VCB_2015_P8}).facts)
    restated = items[("total_assets", 2014)]
    assert (restated.report_year, restated.document_id, restated.quality_flag) == (2015, VCB_2015, None)
    assert restated.period_label == "31/12/2014 Triệu VND (Trình bày lại)"


# OCB_financial_statements_2022_separate_1, page 9 (OCR "TÀL"; prior-year cells lost a digit or a parenthesis).
OCB_2022_P9 = page(
    "Ngân hàng Thương mại Cổ phần Phương Đông",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH RIÊNG",
    "tại ngày 31 tháng 12 năm 2022",
    "B02/TCTD",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Số dư cuối năm VND</td><td>Số dư đầu năm VND</td></tr>'
    '<tr><td>Khẩu hao tài sản cố định</td><td></td><td>(460.705.313.163)</td><td>(415.756.704.107</td></tr>'
    '<tr><td>TỔNG TÀL SẢN</td><td></td><td>194.017.855.735.649</td><td>184.514.659.423.62</td></tr>'
    "</table>",
)


def test_listed_ocr_variant_is_keyed_and_broken_cells_are_not_read():
    facts = extract("OCB_financial_statements_2022_separate_1", {9: OCB_2022_P9}).facts
    totals = labelled(facts, "TỔNG TÀL SẢN")
    assert [(fact.year, fact.bank_item, fact.quality_flag) for fact in totals] == [
        (2022, "total_assets", None), (2021, "total_assets", "malformed_numeric_cell"),
    ]
    assert totals[0].value == 194_017_855_735_649 and math.isnan(totals[1].value)
    depreciation = labelled(facts, "Khẩu hao tài sản cố định")
    assert [fact.quality_flag for fact in depreciation] == [None, "malformed_numeric_cell"]


# ABB_financial_statements_2022_consolidated, page 11 (the EPS cell reads "030141223.442").
ABB_2022_P11 = page(
    "Ngân hàng Thương mại Cổ phần An Bình",
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG HỢP NHẤT",
    "Cho năm tài chính kết thúc ngày 31 tháng 12 năm 2022",
    "B03/TCTD-HN",
    "<table>"
    '<tr><td></td><td>Thuyết minh</td><td>Năm nay Triệu đồng</td><td>Năm trước Triệu đồng</td></tr>'
    '<tr><td>LỢI NHUẬN SAU THUẾ</td><td></td><td>1.356.730</td><td>1.559.978</td></tr>'
    '<tr><td>Lãi cơ bản trên cổ phiếu (đồng/cổ phiếu)</td><td>25</td><td>030141223.442</td><td>1.954</td></tr>'
    "</table>",
)


def test_amount_whose_first_digit_group_is_too_long_is_flagged_unread():
    facts = labelled(extract("ABB_financial_statements_2022_consolidated", {11: ABB_2022_P11}).facts,
                     "Lãi cơ bản trên cổ phiếu (đồng/cổ phiếu)")
    assert [(fact.year, fact.quality_flag, fact.raw_value_str) for fact in facts] == [
        (2022, "malformed_numeric_cell", "030141223.442"), (2021, None, "1.954"),
    ]
    assert math.isnan(facts[0].value) and facts[1].value == 1954


# NVB_financial_statements_2023_separate, page 9 (the gross-loan row cannot be read).
NVB_2023_SEP_P9 = page(
    "NGÂN HÀNG THƯƠNG MẠI CÓ PHẦN QUỐC DÂN",
    "BÁO CÁO TÌNH HÌNH TÀI CHÍNH",
    "Mẫu số: B02/TCTD",
    "Tại ngày 31 tháng 12 năm 2023",
    "Đơn vị tính: Triệu đồng Việt Nam",
    "<table>"
    '<tr><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>31/12/2023</td><td>01/01/2023</td></tr>'
    '<tr><td>VI. Cho vay khách hàng</td><td></td><td>54.266.164</td><td>46.762.611</td></tr>'
    '<tr><td>1 Cho vay khách hàng</td><td>V.04</td><td>55.344 259</td><td>47.722 273</td></tr>'
    '<tr><td>2 Dư phòng rủi ro cho vay khách hàng</td><td>V.05</td><td>(1.078.095)</td><td>(959 662)</td></tr>'
    "</table>",
)


def test_net_and_gross_loans_stay_unkeyed_when_the_identity_cannot_be_checked():
    facts = extract("NVB_financial_statements_2023_separate", {9: NVB_2023_SEP_P9}).facts
    loans = [fact for fact in facts if "Cho vay khách hàng" in fact.original_label]
    assert loans and all(fact.bank_item is None for fact in loans)
    assert {fact.quality_flag for fact in loans if fact.original_label.startswith("1 ")} == {"malformed_numeric_cell"}
    provision = keyed(facts)[("customer_loan_loss_provision", 2022)]
    assert (provision.value, provision.raw_value_str) == (-959_662, "(959 662)")


# NVB_financial_statements_2015_separate and NVB_financial_statements_2016_separate, page 8:
# the bank reports in đồng in 2015 and in millions of đồng from 2016.
NVB_2015_SEP_P8 = page(
    "NGÂN HÀNG THƯƠNG MẠI CÓ PHẦN QUỐC DÂN",
    "Mẫu số: B02/TCTD",
    "BẢNG CÂN ĐỐI KẾ TOÁN",
    "Tại ngày 31 tháng 12 năm 2015",
    "Đơn vị tính: Đồng Việt Nam",
    "<table>"
    '<tr><td>CHỈ TIÊU</td><td>Thuyết minh</td><td>31/12/2015</td><td>01/01/2015</td></tr>'
    '<tr><td>1. Tài sản cố định hữu hình</td><td>V.08</td><td>231.116.079.872</td><td>219.087.515.726</td></tr>'
    "</table>",
)
NVB_2016_SEP_P8 = page(
    "NGÂN HÀNG THƯƠNG MẠI CỔ PHẦN QUỐC DÂN",
    "Mẫu số: B02/TCTD",
    "BẢNG CÂN ĐỐI KẾ TOÁN",
    "Tại ngày 31 tháng 12 năm 2016",
    "Đơn vị tính: Triệu đồng Việt Nam",
    "<table>"
    '<tr><td>CHÍ TIÊU</td><td>Thuyết minh</td><td>31/12/2016</td><td>01/01/2016</td></tr>'
    '<tr><td>1. Tài sản cố định hữu hình</td><td>V.08</td><td>237.611</td><td>231.116</td></tr>'
    "</table>",
)


def test_unit_change_between_years_is_read_from_each_report():
    label_2015, label_2016 = "1. Tài sản cố định hữu hình", "1. Tài sản cố định hữu hình"
    in_2015 = labelled(extract("NVB_financial_statements_2015_separate", {8: NVB_2015_SEP_P8}).facts, label_2015)
    in_2016 = labelled(extract("NVB_financial_statements_2016_separate", {8: NVB_2016_SEP_P8}).facts, label_2016)
    own = next(fact for fact in in_2015 if fact.year == 2015)
    restated = next(fact for fact in in_2016 if fact.year == 2015)
    assert (own.unit, own.unit_scale, restated.unit, restated.unit_scale) == ("VND", 1.0, "triệu VND", 1_000_000.0)
    assert abs(own.value * own.unit_scale - restated.value * restated.unit_scale) < 1_000_000


def test_second_copy_of_a_report_is_flagged_as_a_duplicate():
    first = extract("HDB_financial_statements_2022_separate_1", {8: OCB_2024_P10})
    second = extract("HDB_financial_statements_2022_separate_2", {8: OCB_2024_P10})
    interim = extract("HDB_financial_statements_2023_separate_1", {7: HDB_2023_INTERIM_P7})
    flagged = mark_duplicate_documents([first, second, interim])
    by_doc = {}
    for fact in flagged:
        by_doc.setdefault(fact.document_id, set()).add(fact.quality_flag)
    assert by_doc["HDB_financial_statements_2022_separate_1"] == {None}
    assert by_doc["HDB_financial_statements_2022_separate_2"] == {"duplicate_document"}
    assert by_doc["HDB_financial_statements_2023_separate_1"] == {"interim_report"}
    kept = [fact for fact in flagged if fact.document_id.endswith("_2")]
    assert [fact.value for fact in kept] == [fact.value for fact in second.facts]  # values untouched


def test_new_fact_and_document_fields_default_to_circular_200():
    fact = FinancialFact(
        fact_id="DOC1_p1_t0_r1_c3", document_id="DOC1", ticker="FPT", year=2024,
        statement_scope="consolidated", page=1, table_id="DOC1_p1_t0", row_id="DOC1_p1_t0_r1",
        line_code="10", original_label="Doanh thu thuần", value=1.0, source_path="x.txt",
    )
    assert fact.schema_family == SCHEMA_FAMILY_CIRCULAR_200
    assert (fact.printed_code, fact.bank_item, fact.sign_convention, fact.signed_value, fact.raw_value_str) == (
        None, None, None, None, None)
    doc = document("FPT_financial_statements_2024_consolidated")
    assert (doc.schema_family, doc.scope_source) == (SCHEMA_FAMILY_CIRCULAR_200, "file_name")
