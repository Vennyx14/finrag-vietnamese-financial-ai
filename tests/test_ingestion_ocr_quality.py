"""Regression fixtures reduced from ViFinQA OCR tables."""

import pytest

from src.financial.schema import DocumentRecord
from src.ingestion.fact_extractor import extract_facts_from_table
from src.ingestion.table_parser import create_table_record


def extract(document_id, page, rows, page_text=""):
    ticker, _, _, year, scope = document_id.split("_")
    doc = DocumentRecord(
        document_id=document_id,
        ticker=ticker,
        year=int(year),
        statement_scope=scope,
        source_path=f"{document_id}_extracted.txt",
        filename=f"{document_id}_extracted.txt",
    )
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    record = create_table_record(f"<table>{body}</table>", document_id, page, 0)
    return extract_facts_from_table(record, doc, page_text)


def test_glued_aaa_cash_amounts_keep_their_ids_and_are_flagged():
    doc = "AAA_financial_statements_2020_consolidated"
    label = "I. Tiền và các khoản tương đương tiền"
    facts = extract(doc, 8, [
        ["Másố", "TÀI SẢN", "Thuyếtminh", "Số cuối năm", "Số đầu năm"],
        ["100", "A. TÀI SẢN NGẮN HẠN", "", "6.411.916.687.959", "5.198.924.469.322"],
        ["110", label, "5", "963.717.122.052237.314.356.418726.402.765.634",
         "291.674.680.985233.349.201.53558.325.479.450"],
        ["111", "1. Tiền"],
        ["112", "2. Các khoản tương đương tiền"],
    ], "Đơn vị tính: VND")

    assert [fact.quality_flag for fact in facts[:2]] == [None, None]
    glued = [fact for fact in facts if fact.line_code == "110"]
    assert [(fact.fact_id, fact.original_label, fact.quality_flag) for fact in glued] == [
        (f"{doc}_p8_t0_r2_c3", label, "glued_numeric_cell"),
        (f"{doc}_p8_t0_r2_c4", label, "glued_numeric_cell"),
    ]


def test_acv_undated_restatement_note_does_not_supply_current_year_values():
    facts = extract("ACV_financial_statements_2019_consolidated", 62, [
        ["TÀI SẢN", "Mã số", "Số đã trình bày VND", "Số trình bày lại VND", "Thay đổi VND"],
        ["Phải thu ngắn hạn của khách hàng", "131", "2.488.058.007.978", "2.490.721.586.665", "2.663.578.687"],
    ])

    assert len(facts) == 3
    assert {fact.quality_flag for fact in facts} == {"restatement_column"}


def test_hbc_restatement_difference_is_not_the_subtotal():
    facts = extract("HBC_financial_statements_2023_consolidated", 71, [
        ["", "Másố", "Số liệu trên báo cáoltai chính hợp nhấtnăm trước", "Số liệu điều chỉnh lại", "Chênh lệch", "Ghi chú"],
        ["VND", "VND", "VND", ""],
        ["- Tổng cộng nguồn vốn", "440", "15.594.229.851.530", "18.313.899.251.149", "2.719.669.399.619", ""],
    ])

    difference = next(fact for fact in facts if fact.period_label == "Chênh lệch")
    assert difference.value == 2_719_669_399_619
    assert difference.quality_flag == "restatement_column"


def test_vic_collapsed_restatement_header_cannot_supply_amounts():
    facts = extract("VIC_financial_statements_2019_consolidated", 85, [
        ["Mãsố", "CHỈ TIÊU", "Cho năm tài chínhkết thúc ngày 31tháng 12 năm 2018(Đã được trình bày trước đây)", "Đơn vị tính: triệu VND"],
        ["Trình bày lại", "Cho năm tài chínhkết thúc ngày 31tháng 12 năm 2018(Được trình bày lại)"],
        ["BÁO CÁO KẾT QUẢ HOATĐỘNG KINH DOANH HỢP NHẤT"],
        ["60", "Lợi nhuận sau thuế TNDN", "6.190.882", "47.011", "6.237.893"],
    ])

    assert [fact.value for fact in facts] == [6_190_882, 47_011]
    assert {fact.quality_flag for fact in facts} == {"restatement_column"}


def test_dated_face_statement_restatement_remains_usable():
    facts = extract("SAM_financial_statements_2016_consolidated", 6, [
        ["TÀI SẢN", "Mã số", "Thuyết minh", "Số cuối năm", "Số đầu năm (Trình bày lại)"],
        ["Phải thu dài hạn khác", "216", "", "155.000.000", "86.124.500"],
    ])

    assert [(fact.year, fact.quality_flag) for fact in facts] == [(2016, None), (2015, None)]


def test_dnh_mixed_grouping_in_whole_dong_is_quarantined():
    facts = extract("DNH_financial_statements_2022_separate", 6, [
        ["", "Mã số", "Thuyết minh", "31/12/2022 VND", "1/1/2022 VND"],
        ["Tài sản ngắn hạn(100 = 110 +120 + 130 + 140 + 150)", "100", "", "2.203.999.726,947", "2.137.668.391.590"],
    ])

    assert [fact.quality_flag for fact in facts] == ["ambiguous_numeric_cell", None]


def test_nlg_rows_displaced_by_a_glued_cell_are_flagged_without_reassigning_ids():
    doc = "NLG_financial_statements_2020_consolidated"
    facts = extract(doc, 12, [
        ["Mã số", "CHỈ TIÊU", "Thuyết minh", "Năm nay", "Năm trước"],
        ["02", "Khấu hao và hao mòn", "13, 14,15, 18", "22.943.495.450(864.348.250)", "20.702.761.878931.858.784"],
        ["03", "(Hoàn nhập dự phòng) dự phòng", "", "(868.358.935.875)", "(611.450.895.542)"],
        ["05", "Lãi từ hoạt động đầu tư", "", "53.384.618.909", "19.740.490.753"],
        ["06", "Chi phí lãi vay", "33", "", ""],
        ["08", "Lợi nhuận từ hoạt động kinh doanh trước thay đổi vốn lưu động", "", "221.943.768.219", "656.201.051.960"],
    ], "VND")

    displaced = [fact for fact in facts if fact.line_code in {"03", "05"}]
    assert [fact.fact_id for fact in displaced] == [f"{doc}_p12_t0_r{r}_c{c}" for r in (2, 3) for c in (3, 4)]
    assert {fact.quality_flag for fact in displaced} == {"displaced_numeric_cell"}
    assert [fact.quality_flag for fact in facts if fact.line_code == "08"] == [None, None]


def test_dxg_row_shift_is_flagged_in_the_column_with_a_glued_cell():
    facts = extract("DXG_financial_statements_2018_separate", 11, [
        ["Mã số", "CHỈ TIÊU", "Thuyết minh", "Năm nay", "Năm trước"],
        ["02", "Điều chỉnh cho các khoản:Khẩu hao và hao mòntài sản cố định vàbất động sản đầu tư",
         "12, 13, 14", "4.658.486.409", "3.730.942.538(5.070.346.019)"],
        ["03", "Hoàn nhập dự phòng", "", "(711.312.566.827)", "(273.811.508.991)"],
        ["05", "Lãi từ hoạt động đầu tư", "", "166.513.685.089", "48.666.058.021"],
        ["06", "Chi phí đi vay", "27", "", ""],
    ])

    displaced = [fact for fact in facts if fact.line_code in {"03", "05"}]
    assert [fact.quality_flag for fact in displaced] == [None, "displaced_numeric_cell"] * 2


@pytest.mark.parametrize("page_text", ["", "BẢO CẢO LƯU CHUYÊN TIỀN TỆ HỢP NHẤT\nMÃU B 03-DN/HN"])
def test_aaa_cash_flow_overlapping_codes_follow_their_statement(page_text):
    facts = extract("AAA_financial_statements_2015_consolidated", 10, [
        ["CHỈ TIÊU", "Mã số", "Năm 2015", "Năm 2014"],
        ["1. Lợi nhuận kế toán trước thuế", "01", "50.614.922.554"],
        ["(Tăng)/Giảm hàng tồn kho", "10", "(76.664.467.661)"],
        ["Lưu chuyển tiền thuần từ hoạt động kinh doanh", "20", "(73.349.077.150)"],
        ["Lưu chuyển tiền thuần từ hoạt động đầu tư", "30", "(244.369.183.676)"],
        ["Lưu chuyển tiền thuần từ hoạt động tài chính", "40", "450.835.453.981"],
        ["Lưu chuyển tiền thuần trong năm", "50", "133.117.193.155"],
        ["Tiền và tương đương tiền cuối năm", "70", "470.061.718.120"],
    ], page_text)

    assert {fact.line_code for fact in facts} == {"01", "10", "20", "30", "40", "50", "70"}
    assert {fact.statement_type for fact in facts} == {"cash_flow"}


def test_aaa_income_and_eps_keep_their_statement_type():
    facts = extract("AAA_financial_statements_2015_consolidated", 9, [
        ["CHỈ TIÊU", "Mã số", "Năm 2015", "Năm 2014"],
        ["5. Lợi nhuận góp về bán hàng và cung cấp dịch vụ", "20", "189.807.791.166"],
        ["Lợi nhuận thuần từ hoạt động kinh doanh", "30", "48.754.415.156"],
        ["Lợi nhuận khác", "40", "1.860.507.398"],
        ["Tổng lợi nhuận kế toán trước thuế", "50", "50.614.922.554"],
        ["Lãi cơ bản trên cổ phiếu", "70", "642"],
    ], "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH\nMẫu B02-DN/HN")

    assert {fact.line_code for fact in facts} == {"20", "30", "40", "50", "70"}
    assert {fact.statement_type for fact in facts} == {"income_statement"}


def test_gas_cash_flow_continuation_can_use_its_heading_without_anchor_rows():
    facts = extract("GAS_financial_statements_2018_consolidated", 11, [
        ["CHỈ TIÊU", "Mã số", "Năm nay", "Năm trước"],
        ["2. Tiền thu từ đi vay", "33", "2.524.747.821.473"],
    ], "BÁO CÁO LƯU CHUYÊN TIÊN TÊ HỢP NHẤT (Tiếp theo)\nĐơn vị: VND")

    assert [fact.statement_type for fact in facts] == ["cash_flow"]


def test_hag_income_layout_overrules_the_conflicting_cash_flow_heading():
    facts = extract("HAG_financial_statements_2017_separate", 10, [
        ["Mã số", "KHOẢN MỤC", "Thuyết minh", "Năm nay", "Năm trước"],
        ["10", "1. Doanh thu thuần về bán hàng và cung cấp dịch vụ", "22.1", "223.540.379"],
        ["11", "2. Giá vốn hàng bán và dịch vụ cung cấp", "23", "(191.205.673)"],
        ["30", "8. Lỗ thuần từ hoạt động kinh doanh", "", "(465.047.319)"],
        ["51", "13. Chi phí thuế TNDN hiện hành", "26", "(912.141)"],
    ], "B03-DN\nBÁO CÁO LƯU CHUYÊN TIỀN TỆ TỔNG HỢP\nNgàn VND")

    assert {fact.statement_type for fact in facts} == {"income_statement"}
