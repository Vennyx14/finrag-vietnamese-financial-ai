"""P5.4: the independent gold-answer calculator for the sealed-holdout labels.

Every label and report page here is synthetic (tests/holdout_fakes.py); no sealed
question, sealed ID or label file is read.
"""

from decimal import Decimal, localcontext
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import scripts.compute_holdout_answers as calc
from tests.holdout_fakes import (
    SOURCE_PATH,
    constant,
    identity_label,
    operand,
    refusal_label,
    value_label,
    write_labels,
    write_report,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def root(tmp_path):
    write_report(tmp_path)
    return tmp_path


def computed(label, root):
    check = calc.check_label(label, root)
    assert check.errors == [], check.errors
    return check


def codes(check):
    return {code for code, _ in check.errors}


# --- Independence -----------------------------------------------------------------------------


def test_imports_nothing_from_src():
    code = (
        "import sys; import scripts.compute_holdout_answers; "
        "print([m for m in sys.modules if m == 'src' or m.startswith('src.')])"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]"


def test_bank_list_matches_the_ingestion_list():
    import src.financial.schema  # noqa: F401  (import order of tests/test_credit_institution_ingestion.py)
    from src.ingestion.credit_institution import CREDIT_INSTITUTION_TICKERS

    assert calc.CREDIT_INSTITUTION_TICKERS == CREDIT_INSTITUTION_TICKERS


# --- Printed numbers and units ----------------------------------------------------------------


@pytest.mark.parametrize(
    "printed, value",
    [
        ("2.998.867.342.581", Decimal("2998867342581")),
        ("(1.234)", Decimal("-1234")),
        ("-17,08", Decimal("-17.08")),
        ("− 450", Decimal("-450")),
        ("1.234,5", Decimal("1234.5")),
        ("0", Decimal("0")),
        ("12345", Decimal("12345")),
    ],
)
def test_vietnamese_printed_numbers(printed, value):
    assert calc.parse_printed_number(printed)[0] == value


def test_english_separators_need_an_explicit_format():
    assert calc.parse_printed_number("1,234,567.5", "en")[0] == Decimal("1234567.5")
    with pytest.raises(calc.LabelError):
        calc.parse_printed_number("1,234,567.5")


def test_a_lone_comma_with_three_digits_is_flagged():
    value, notes = calc.parse_printed_number("414,721")
    assert value == Decimal("414.721") and "single_separator_three_digits" in notes
    assert calc.parse_printed_number("150.000")[1] == []


@pytest.mark.parametrize("printed", ["-", "", "—", "963.717.122.052237.314.356.418", "1.23.456", "12a"])
def test_cells_without_a_clean_number_are_refused(printed):
    with pytest.raises(calc.LabelError):
        calc.parse_printed_number(printed)


@pytest.mark.parametrize(
    "printed, scale",
    [
        ("VND", 1),
        ("đồng", 1),
        ("Ngàn VNĐ", 10**3),
        ("nghìn đồng", 10**3),
        ("Triệu VND", 10**6),
        ("triệu đồng", 10**6),
        ("tỉ đồng", 10**9),
        ("Tỷ VND", 10**9),
    ],
)
def test_money_units(printed, scale):
    assert calc.printed_unit(printed) == ("money", Decimal(scale))


def test_other_units_and_unknown_units():
    assert calc.printed_unit("VND/cổ phiếu")[0] == "money_per_share"
    assert calc.printed_unit("đồng / cổ phiếu")[0] == "money_per_share"
    assert calc.printed_unit("cổ phiếu")[0] == "shares"
    assert calc.printed_unit("%") == ("percent", Decimal("0.01"))
    with pytest.raises(calc.LabelError):
        calc.printed_unit("Đơn vị tính: USD")


# --- Single facts and unit scaling ------------------------------------------------------------


def test_amount_in_full_dong_converted_to_ty(root):
    check = computed(identity_label(101), root)
    assert check.computed["gold_value_exact"] == "2998.867342581"
    assert check.computed["gold_value"] == pytest.approx(2998.867342581)
    assert check.computed["answer_kind"] == "amount"
    assert check.operand_values["assets_2024"] == {
        "normalized_value": "2998867342581", "multiplier": "1", "dimension": "VND",
    }


def test_amount_printed_in_millions_is_scaled(root):
    check = computed(identity_label(102, "revenue_2024", "VND"), root)
    assert check.computed["gold_value_exact"] == "500000000000"
    check = computed(identity_label(103, "revenue_2024", "triệu đồng"), root)
    assert check.computed["gold_value_exact"] == "500000"


def test_question_type_and_company_group_are_computed(root):
    label = identity_label(104, question="Tỷ suất lợi nhuận của AAA năm 2024 là bao nhiêu?")
    check = computed(label, root)
    assert check.computed["question_type"] == "ratio_delta"
    assert check.computed["company_group"] == "non_bank"
    assert calc.company_group(["VCB"]) == "bank"
    assert calc.company_group(["VCB", "FPT"]) == "mixed"
    assert calc.company_group([]) == "none"


def test_per_share_amount_keeps_dong_and_needs_a_per_share_unit(root):
    check = computed(identity_label(105, "eps_2024", "đồng/cổ phiếu"), root)
    assert check.computed["gold_value_exact"] == "1234"
    assert check.computed["answer_kind"] == "per_share"
    check = calc.check_label(identity_label(106, "eps_2024", "VND"), root)
    assert "gold_unit_kind" in codes(check)


def test_multiplier_written_by_hand_is_checked(root):
    label = value_label(107, [operand("revenue_2024", multiplier=1000)],
                        [{"id": "a", "op": "identity", "args": ["revenue_2024"]}], "VND")
    assert "multiplier_mismatch" in codes(calc.check_label(label, root))


def test_bad_multiplier_or_number_format_is_an_error_not_a_crash(root):
    label = identity_label(109)
    label["operands"][0]["multiplier"] = "một triệu"
    assert "multiplier_mismatch" in codes(calc.check_label(label, root))
    label = identity_label(109)
    label["operands"][0]["number_format"] = "fr"
    assert "bad_number_format" in codes(calc.check_label(label, root))
    label["operands"][0].update(reading="2998867342581", reading_note="a reading must not hide a bad format")
    assert "bad_number_format" in codes(calc.check_label(label, root))


def test_row_cells_compare_in_one_unicode_form(root):
    import unicodedata

    label = identity_label(109)
    label["operands"][0]["row_cells"] = [unicodedata.normalize("NFD", c) for c in label["operands"][0]["row_cells"]]
    assert calc.check_label(label, root).ok


def test_unit_must_suit_the_operand_kind(root):
    label = identity_label(108)
    label["operands"][0]["printed_unit"] = "%"
    assert "unit_kind_mismatch" in codes(calc.check_label(label, root))


# --- Signs, growth and ratios -----------------------------------------------------------------


def test_growth_in_percent(root):
    label = value_label(
        110,
        [operand("revenue_2024"), operand("revenue_2023")],
        [{"id": "g", "op": "pct_change", "args": ["revenue_2024", "revenue_2023"]}],
        "percentage",
    )
    check = computed(label, root)
    assert check.computed["gold_value_exact"] == "25"
    assert check.computed["answer_kind"] == "growth"


def test_parenthesised_loss_and_growth_over_a_negative_base(root):
    label = value_label(
        111,
        [operand("profit_2024"), operand("profit_2023")],
        [{"id": "g", "op": "pct_change", "args": ["profit_2024", "profit_2023"]}],
        "percentage",
    )
    check = computed(label, root)
    assert check.computed["gold_value_exact"] == "850"  # (150.000 - (-20.000)) / |-20.000|
    assert "negative_base" in {code for code, _ in check.warnings}
    difference = value_label(
        112,
        [operand("profit_2024"), operand("profit_2023")],
        [{"id": "d", "op": "difference", "args": ["profit_2023", "profit_2024"]}],
        "tỷ đồng",
    )
    assert computed(difference, root).computed["gold_value_exact"] == "-170"


def test_expense_magnitude_with_abs(root):
    label = value_label(113, [operand("profit_2023")], [{"id": "m", "op": "abs", "args": ["profit_2023"]}], "triệu đồng")
    assert computed(label, root).computed["gold_value_exact"] == "20000"


def test_ratio_in_percent_and_ratio_of_amounts_printed_in_different_units(root):
    label = value_label(
        114,
        [operand("profit_2024"), operand("equity_close")],
        [{"id": "roe", "op": "ratio", "args": ["profit_2024", "equity_close"]}],
        "percentage",
    )
    check = computed(label, root)
    assert check.computed["gold_value_exact"] == "12.5"  # 150.000 triệu / 1.200.000.000.000 đồng
    assert check.computed["answer_kind"] == "ratio"


def test_difference_of_two_ratios_is_in_percentage_points(root):
    operands = [operand("margin_2024"), operand("margin_2023")]
    program = [{"id": "d", "op": "difference", "args": ["margin_2024", "margin_2023"]}]
    check = computed(value_label(115, operands, program, "percentage_points"), root)
    assert check.computed["gold_value_exact"] == "1.58"
    assert check.computed["answer_kind"] == "ratio_difference"
    refused = calc.check_label(value_label(116, operands, program, "percentage"), root)
    assert "gold_unit_kind" in codes(refused)
    assert "K30" in " ".join(message for _, message in refused.errors)


def test_amounts_and_per_share_values_do_not_mix(root):
    label = value_label(
        117,
        [operand("revenue_2024"), operand("eps_2024")],
        [{"id": "s", "op": "sum", "args": ["revenue_2024", "eps_2024"]}],
        "VND",
    )
    assert "dimension_mismatch" in codes(calc.check_label(label, root))


def test_zero_denominator_is_refused(root):
    label = value_label(
        118,
        [operand("revenue_2024"), constant("zero", "0")],
        [{"id": "r", "op": "ratio", "args": ["revenue_2024", "zero"]}],
        "VND",
    )
    assert "zero_division" in codes(calc.check_label(label, root))


def test_division_by_a_number_from_the_question(root):
    label = value_label(
        119,
        [operand("revenue_2024"), constant("quarters", "4")],
        [{"id": "r", "op": "ratio", "args": ["revenue_2024", "quarters"]}],
        "tỷ đồng",
    )
    assert computed(label, root).computed["gold_value_exact"] == "125"


# --- Aggregates and selections ----------------------------------------------------------------


@pytest.mark.parametrize(
    "op, exact",
    [("sum", "900"), ("mean", "450"), ("max", "500"), ("min", "400"), ("median", "450")],
)
def test_aggregates(root, op, exact):
    label = value_label(
        120,
        [operand("revenue_2024"), operand("revenue_2023")],
        [{"id": "a", "op": op, "args": ["revenue_2024", "revenue_2023"]}],
        "tỷ đồng",
    )
    assert computed(label, root).computed["gold_value_exact"] == exact


def test_median_of_an_odd_series(root):
    label = value_label(
        121,
        [operand("revenue_2024"), operand("revenue_2023"), operand("profit_2024")],
        [{"id": "m", "op": "median", "args": ["revenue_2024", "revenue_2023", "profit_2024"]}],
        "tỷ đồng",
    )
    assert computed(label, root).computed["gold_value_exact"] == "400"


def test_compound_growth(root):
    label = value_label(
        122,
        [operand("revenue_2023"), operand("revenue_2024")],
        [{"id": "c", "op": "cagr", "args": ["revenue_2023", "revenue_2024"], "periods": 2}],
        "ratio",
    )
    exact = Decimal(computed(label, root).computed["gold_value_exact"])
    with localcontext() as ctx:
        ctx.prec = 50
        expected = Decimal("1.25").sqrt() - 1  # (500.000 / 400.000) ** (1/2) - 1
    assert abs(exact - expected) < Decimal("1e-38")


YEARS = {"2024": ["2024", "năm 2024"], "2023": ["2023", "năm 2023"]}


def test_argmax_names_the_winner_and_needs_its_spellings(root):
    operands = [operand("revenue_2024"), operand("revenue_2023")]
    program = [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_2023"], "labels": ["2024", "2023"]}]
    missing = calc.check_label(value_label(123, operands, program, "tỷ đồng"), root)
    assert "missing_field" in codes(missing)
    label = value_label(124, operands, program, "tỷ đồng", answer_label_spellings=YEARS)
    check = computed(label, root)
    assert check.computed["gold_answer_label"] == "2024"
    assert check.computed["gold_value_exact"] == "500"
    assert check.computed["accepted_answers"] == [{"reading": "gold", "value_exact": "500", "labels": ["2024", "năm 2024"]}]
    argmin = value_label(125, operands, [dict(program[0], op="argmin")], "tỷ đồng", answer_label_spellings=YEARS)
    assert computed(argmin, root).computed["gold_answer_label"] == "2023"


def test_spellings_must_cover_the_winner_and_name_it(root):
    operands = [operand("revenue_2024"), operand("revenue_2023")]
    program = [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_2023"], "labels": ["2024", "2023"]}]
    for spellings in ({"2023": ["2023"]}, {"2024": ["năm 2024"]}, {"2024": "2024"}):
        label = value_label(126, operands, program, "tỷ đồng", answer_label_spellings=spellings)
        assert "bad_spellings" in codes(calc.check_label(label, root))


def test_the_flat_accepted_label_list_is_no_longer_read(root):
    operands = [operand("revenue_2024"), operand("revenue_2023")]
    program = [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_2023"], "labels": ["2024", "2023"]}]
    label = value_label(129, operands, program, "tỷ đồng", answer_label_spellings=YEARS, accepted_answer_labels=["2024"])
    assert "renamed_field" in codes(calc.check_label(label, root))


def test_a_tie_has_no_single_winner(root):
    operands = [operand("revenue_2024"), dict(operand("revenue_2024"), name="revenue_copy")]
    program = [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_copy"], "labels": ["A", "B"]}]
    label = value_label(127, operands, program, "tỷ đồng", answer_label_spellings={"A": ["A"], "B": ["B"]})
    assert "tie" in codes(calc.check_label(label, root))


def ambiguous_selection(qid, **overrides):
    """Readings (2024, 500 tỷ) by the main program and (2023, 400 tỷ) by the alternative (review finding 7)."""
    operands = [operand("revenue_2024"), operand("revenue_2023")]
    pick = {"args": ["revenue_2024", "revenue_2023"], "labels": ["2024", "2023"]}
    return value_label(qid, operands, [dict(pick, id="w", op="argmax")], "tỷ đồng", ground_truth_status="AMBIGUOUS",
                       alternative_programs={"LOWEST": [dict(pick, id="w", op="argmin")]},
                       answer_label_spellings=YEARS, **overrides)


def test_an_ambiguous_selection_keeps_each_value_with_its_name(root):
    check = computed(ambiguous_selection(128), root)
    assert check.computed["alternatives"] == {"LOWEST": "400"}
    assert check.computed["accepted_answers"] == [
        {"reading": "gold", "value_exact": "500", "labels": ["2024", "năm 2024"]},
        {"reading": "LOWEST", "value_exact": "400", "labels": ["2023", "năm 2023"]},
    ]


def test_a_selection_with_a_plain_alternative_is_refused(root):
    label = ambiguous_selection(129)
    label["alternative_programs"] = {"MAX_ONLY": [{"id": "m", "op": "max", "args": ["revenue_2024", "revenue_2023"]}]}
    assert "selection_mismatch" in codes(calc.check_label(label, root))


def test_steps_can_build_on_earlier_steps(root):
    label = value_label(
        128,
        [operand("profit_2024"), operand("equity_close"), operand("equity_open")],
        [
            {"id": "avg_equity", "op": "mean", "args": ["equity_close", "equity_open"]},
            {"id": "roe", "op": "ratio", "args": ["profit_2024", "avg_equity"]},
        ],
        "ratio",
    )
    assert computed(label, root).computed["gold_value_exact"].startswith("0.13636363636363636363")


def test_unknown_operation_or_forward_reference_is_refused(root):
    label = identity_label(129)
    label["program"] = [{"id": "x", "op": "eval", "args": ["assets_2024"]}]
    assert "bad_step" in codes(calc.check_label(label, root))
    label["program"] = [{"id": "x", "op": "identity", "args": ["later"]}, {"id": "later", "op": "identity", "args": ["assets_2024"]}]
    assert "bad_step" in codes(calc.check_label(label, root))


# --- Ambiguous labels -------------------------------------------------------------------------


def test_alternatives_are_computed_not_typed(root):
    label = value_label(
        130,
        [operand("profit_2024"), operand("equity_close"), operand("equity_open")],
        [{"id": "roe", "op": "ratio", "args": ["profit_2024", "equity_close"]}],
        "percentage",
        ground_truth_status="AMBIGUOUS",
        alternative_programs={
            "ROE_AVERAGE_EQUITY": [
                {"id": "avg", "op": "mean", "args": ["equity_close", "equity_open"]},
                {"id": "roe", "op": "ratio", "args": ["profit_2024", "avg"]},
            ]
        },
    )
    check = computed(label, root)
    assert check.computed["gold_value_exact"] == "12.5"
    assert check.computed["alternatives"]["ROE_AVERAGE_EQUITY"].startswith("13.636363636")


def test_alternatives_need_an_ambiguous_label_and_ambiguous_needs_alternatives(root):
    label = identity_label(131, ground_truth_status="AMBIGUOUS")
    assert "missing_field" in codes(calc.check_label(label, root))
    label = identity_label(132, alternative_programs={"X": [{"id": "x", "op": "identity", "args": ["assets_2024"]}]})
    assert "alternatives_not_ambiguous" in codes(calc.check_label(label, root))


# --- The cited cell is re-read ----------------------------------------------------------------


def test_a_value_that_is_not_in_the_cited_cell_is_refused(root):
    label = identity_label(140)
    label["operands"][0]["printed_value"] = "2.998.867.342.518"
    label["operands"][0]["row_cells"][3] = "2.998.867.342.518"
    assert "cell_mismatch" in codes(calc.check_label(label, root))


def test_row_cells_must_match_the_page(root):
    label = identity_label(141)
    label["operands"][0]["row_cells"][0] = "TỔNG TÀI SẢN"
    assert "row_cells_mismatch" in codes(calc.check_label(label, root))


@pytest.mark.parametrize(
    "change, code",
    [
        ({"page": 9}, "page_not_found"),
        ({"table": 3}, "table_not_found"),
        ({"row": 40}, "row_not_found"),
        ({"column_index": 9}, "column_not_found"),
    ],
)
def test_missing_locations_are_refused(root, change, code):
    label = identity_label(142)
    label["operands"][0].update(change)
    assert code in codes(calc.check_label(label, root))


def test_source_file_and_path_must_agree_with_the_operand(root, tmp_path):
    assert "source_missing" in codes(calc.check_label(identity_label(143), tmp_path / "elsewhere"))
    label = identity_label(144)
    label["operands"][0]["ticker"] = "BBB"
    assert "source_mismatch" in codes(calc.check_label(label, root))
    label = identity_label(145)
    label["operands"][0]["scope"] = "separate"
    assert "scope_mismatch" in codes(calc.check_label(label, root))
    label = identity_label(146)
    label["operands"][0]["source_path"] = "data/processed/financial_facts.parquet"
    assert "bad_source_path" in codes(calc.check_label(label, root))


def test_glued_cell_needs_a_reading_whose_digits_are_printed(root):
    plain = value_label(147, [operand("cash_glued")], [{"id": "a", "op": "identity", "args": ["cash_glued"]}], "VND")
    assert "unreadable_number" in codes(calc.check_label(plain, root))
    read = value_label(
        148,
        [operand("cash_glued", reading="963717122052", reading_note="first of two glued amounts; next year's report agrees")],
        [{"id": "a", "op": "identity", "args": ["cash_glued"]}],
        "VND",
    )
    check = computed(read, root)
    assert check.computed["gold_value_exact"] == "963717122052"
    assert "manual_reading" in {code for code, _ in check.warnings}
    wrong = value_label(
        149,
        [operand("cash_glued", reading="963717122099", reading_note="typo")],
        [{"id": "a", "op": "identity", "args": ["cash_glued"]}],
        "VND",
    )
    assert "reading_not_printed" in codes(calc.check_label(wrong, root))
    negative = value_label(
        150,
        [operand("cash_glued", reading="-963717122052", reading_note="sign")],
        [{"id": "a", "op": "identity", "args": ["cash_glued"]}],
        "VND",
    )
    assert "reading_sign" in codes(calc.check_label(negative, root))


def test_a_reading_cannot_override_a_clean_number(root):
    label = identity_label(151)
    label["operands"][0].update(reading="2998867342580", reading_note="disagree")
    assert "reading_disagrees" in codes(calc.check_label(label, root))


# --- Label rules ------------------------------------------------------------------------------


def test_refusal_labels_carry_no_value(root):
    assert calc.check_label(refusal_label(160, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED"), root).ok
    assert calc.check_label(refusal_label(161, "NOT_IN_CORPUS", "REFUSE_INSUFFICIENT_EVIDENCE"), root).ok
    assert calc.check_label(refusal_label(162, "UNDERSPECIFIED", "REFUSE_AMBIGUOUS"), root).ok
    with_value = refusal_label(163, "NOT_IN_CORPUS", "REFUSE_INSUFFICIENT_EVIDENCE", gold_value=1.0)
    assert "value_on_refusal" in codes(calc.check_label(with_value, root))
    wrong_kind = refusal_label(164, "OUT_OF_SCOPE", "REFUSE_INSUFFICIENT_EVIDENCE")
    assert "status_behaviour" in codes(calc.check_label(wrong_kind, root))
    no_reason = refusal_label(165, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED", refusal_reason="")
    assert "missing_field" in codes(calc.check_label(no_reason, root))


def test_out_of_scope_schema_item_may_be_a_refusal_with_a_value(root):
    label = identity_label(166, expected_system_behavior="REFUSE_UNSUPPORTED", refusal_reason="insurer-only line")
    assert computed(label, root).computed["gold_value_exact"] == "2998.867342581"


def test_label_bookkeeping_fields(root):
    assert "bad_case_id" in codes(calc.check_label(identity_label(167, case_id="HV1_0001"), root))
    assert "bad_label_origin" in codes(calc.check_label(identity_label(168, label_origin="post_hoc"), root))
    assert "bad_split" in codes(calc.check_label(identity_label(169, split="dev"), root))
    assert "missing_field" in codes(calc.check_label(identity_label(170, label_confidence="uncertain"), root))
    assert calc.check_label(identity_label(171, label_confidence="uncertain", uncertainty_note="two readings"), root).ok
    assert "bad_tickers" in codes(calc.check_label(identity_label(172, tickers=["aaa"]), root))


def test_tolerance_has_a_ceiling(root):
    loose = identity_label(173, numeric_tolerance={"rel_tol": 1e-4, "abs_tol": 0.01})
    assert "bad_tolerance" in codes(calc.check_label(loose, root))
    tight = identity_label(174, numeric_tolerance={"rel_tol": 1e-9, "abs_tol": 0.0})
    assert calc.check_label(tight, root).ok
    assert computed(identity_label(175), root).computed["numeric_tolerance"] == calc.DEFAULT_TOLERANCE


# --- Hand values ------------------------------------------------------------------------------


def test_hand_values_exact_rounded_and_mismatching(root):
    exact = computed(identity_label(180, gold_value_exact="2998.867342581"), root)
    assert exact.hand["gold"] == "exact"
    rounded = computed(identity_label(181, gold_value=2999.0), root)
    assert rounded.hand["gold"] == "rounded"
    assert "hand_value_rounded" in {code for code, _ in rounded.warnings}
    wrong = calc.check_label(identity_label(182, gold_value=2.998867342581), root)  # a scale slip
    assert wrong.hand["gold"] == "mismatch" and "gold_mismatch" in codes(wrong)


def test_hand_answer_label_and_kind_are_compared(root):
    operands = [operand("revenue_2024"), operand("revenue_2023")]
    program = [{"id": "w", "op": "argmax", "args": ["revenue_2024", "revenue_2023"], "labels": ["2024", "2023"]}]
    label = value_label(183, operands, program, "tỷ đồng", answer_label_spellings=YEARS, gold_answer_label="2023")
    assert "answer_label_mismatch" in codes(calc.check_label(label, root))
    assert "answer_kind_mismatch" in codes(calc.check_label(identity_label(184, answer_kind="ratio"), root))


# --- Frozen labels and the command line -------------------------------------------------------


def test_filled_label_passes_the_frozen_check_and_edits_are_caught(root):
    label = identity_label(190)
    check = computed(label, root)
    filled = calc.filled_label(label, check)
    assert calc.check_frozen(filled, root).ok
    assert filled["operands"][0]["normalized_value"] == "2998867342581"
    assert "not_filled" in codes(calc.check_frozen(label, root))
    edited = dict(filled, gold_value_exact="2998.867342580", gold_value=2998.86734258)
    assert not calc.check_frozen(edited, root).ok


def test_frozen_refusal_label(root):
    label = refusal_label(191, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED")
    filled = calc.filled_label(label, calc.check_label(label, root))
    assert calc.check_frozen(filled, root).ok
    assert "value_on_refusal" in codes(calc.check_frozen(dict(filled, numeric_tolerance=calc.DEFAULT_TOLERANCE), root))


SEAL_ROWS = """| Record | Value |
|---|---|
| Code freeze commit | {commit} |
| Facts parquet SHA-256 | not recorded yet |
| Labels file SHA-256 | {labels} |
"""
FREEZE = f"`{'a' * 40}`"


class Protected:
    """A git checkout whose data/processed/ is ignored, as in the repository."""

    def __init__(self, repo):
        self.repo = repo
        self.holdout = repo / "data" / "processed" / "holdout"
        self.labels = self.holdout / "holdout_v1_labels.jsonl"
        self.seal = repo / "docs" / "holdout_v1_seal.md"

    def write_seal(self, commit=FREEZE, labels="not recorded yet"):
        self.seal.write_text(SEAL_ROWS.format(commit=commit, labels=labels), encoding="utf-8")

    def run(self, *extra, labels=None):
        argv = ["--labels", str(labels or self.labels), "--source-root", str(self.repo), "--seal-doc", str(self.seal)]
        return calc.main(argv + list(extra))


@pytest.fixture
def protected(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / ".gitignore").write_text("data/processed/**\ndata/external/**\n", encoding="utf-8")
    write_report(repo)
    p = Protected(repo)
    p.holdout.mkdir(parents=True)
    p.seal.parent.mkdir()
    p.write_seal()
    monkeypatch.setattr(calc, "HOLDOUT_DIR", p.holdout)
    monkeypatch.setattr(calc, "GIT_CWD", repo, raising=False)
    return p


def test_command_line_prints_counts_only_and_writes_the_report(protected, capsys):
    secret = "Câu hỏi niêm phong giả định số 777 của AAA năm 2024 là bao nhiêu?"
    write_labels(protected.labels, [
        identity_label(777, question=secret),
        identity_label(778, gold_value=1.0),  # mismatch
        refusal_label(779, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED"),
    ])
    code = protected.run()
    out = capsys.readouterr().out
    assert code == 1
    assert "777" not in out and "HV1_" not in out and "niêm phong" not in out
    counts = json.loads(out.splitlines()[0])
    assert counts["labels"] == 3 and counts["with_errors"] == 1 and counts["error:gold_mismatch"] == 1
    report = json.loads((protected.holdout / "holdout_v1_labels.check.json").read_text(encoding="utf-8"))
    assert [entry["case_id"] for entry in report["labels"]] == ["HV1_0777", "HV1_0778", "HV1_0779"]


def test_write_fills_fields_only_when_every_label_is_clean(protected, capsys):
    write_labels(protected.labels, [identity_label(780), identity_label(781, gold_value=1.0)])
    before = protected.labels.read_text(encoding="utf-8")
    assert protected.run("--write") == 1
    assert protected.labels.read_text(encoding="utf-8") == before
    write_labels(protected.labels, [identity_label(780), refusal_label(782, "OUT_OF_SCOPE", "REFUSE_UNSUPPORTED")])
    assert protected.run("--write") == 0
    labels = calc.load_labels(protected.labels)
    assert all(calc.check_frozen(label, protected.repo).ok for label in labels)
    capsys.readouterr()


# --- Where the calculator may write (review finding 1) ----------------------------------------


def files_in(repo):
    return sorted(str(p.relative_to(repo)) for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts)


def refused_cli(protected, capsys, *extra, labels=None):
    before = files_in(protected.repo.parent)
    code = protected.run(*extra, labels=labels)
    err = capsys.readouterr().err
    assert code == 2, err
    assert files_in(protected.repo.parent) == before
    return err


def test_report_outside_the_holdout_folder_is_refused(protected, capsys):
    write_labels(protected.labels, [identity_label(790)])
    for target in (protected.repo / "docs" / "leak.check.json", protected.repo.parent / "leak.check.json"):
        assert "data/processed/holdout" in refused_cli(protected, capsys, "--report", str(target))
        assert not target.exists()


def test_report_never_overwrites_an_input(protected, capsys):
    write_labels(protected.labels, [identity_label(791)])
    before = protected.labels.read_text(encoding="utf-8")
    refused_cli(protected, capsys, "--report", str(protected.labels))
    sealed_ids = protected.holdout / "holdout_v1_ids.json"
    sealed_ids.write_text('{"ids": [1]}', encoding="utf-8")
    refused_cli(protected, capsys, "--report", str(sealed_ids))
    assert protected.labels.read_text(encoding="utf-8") == before
    assert sealed_ids.read_text(encoding="utf-8") == '{"ids": [1]}'


def test_report_through_a_relative_detour_is_resolved(protected, capsys):
    write_labels(protected.labels, [identity_label(792)])
    detour = protected.holdout / ".." / ".." / ".." / "docs" / "leak.check.json"
    refused_cli(protected, capsys, "--report", str(detour))
    assert not (protected.repo / "docs" / "leak.check.json").exists()


def test_report_that_git_tracks_is_refused(protected, capsys):
    write_labels(protected.labels, [identity_label(793)])
    tracked = protected.holdout / "old.check.json"
    tracked.write_text("{}", encoding="utf-8")
    subprocess.run(["git", "add", "-f", str(tracked)], cwd=protected.repo, check=True)
    assert "tracks" in refused_cli(protected, capsys, "--report", str(tracked))
    assert tracked.read_text(encoding="utf-8") == "{}"


def test_report_that_git_would_not_ignore_is_refused(protected, capsys):
    (protected.repo / ".gitignore").write_text("data/external/**\n", encoding="utf-8")
    write_labels(protected.labels, [identity_label(794)])
    assert "ignore" in refused_cli(protected, capsys)


def make_symlink(link, target):
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks unavailable")


def make_junction(link, target):
    created = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if created.returncode != 0:
        pytest.skip("Windows junction creation unavailable: " + created.stderr.strip())


def test_report_given_with_a_dotdot_detour_inside_the_folder_is_refused(protected, capsys):
    # Codex round 2: the check must apply to the path as given, not only to its resolved form.
    write_labels(protected.labels, [identity_label(801)])
    (protected.holdout / "sub").mkdir()
    detour = protected.holdout / "sub" / ".." / "x.check.json"
    assert "canonical" in refused_cli(protected, capsys, "--report", str(detour))
    assert not (protected.holdout / "x.check.json").exists()


def test_report_through_a_tracked_symlink_is_refused(protected, capsys):
    write_labels(protected.labels, [identity_label(802)])
    link = protected.repo / "docs" / "review.check.json"
    make_symlink(link, protected.holdout / "x.check.json")
    subprocess.run(["git", "add", str(link)], cwd=protected.repo, check=True)
    refused_cli(protected, capsys, "--report", str(link))
    assert link.is_symlink() and not (protected.holdout / "x.check.json").exists()
    assert sorted(p.name for p in (protected.repo / "docs").iterdir()) == ["holdout_v1_seal.md", "review.check.json"]


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions require Windows")
def test_report_inside_a_junction_is_refused(protected, capsys):
    write_labels(protected.labels, [identity_label(803)])
    linked = protected.repo / "docs" / "linked"
    make_junction(linked, protected.holdout)
    assert "canonical" in refused_cli(protected, capsys, "--report", str(linked / "x.check.json"))
    assert not (protected.holdout / "x.check.json").exists()


def test_write_refuses_labels_given_through_a_detour(protected, capsys):
    write_labels(protected.labels, [identity_label(804)])
    (protected.holdout / "sub").mkdir()
    detour = protected.holdout / "sub" / ".." / protected.labels.name
    before = protected.labels.read_text(encoding="utf-8")
    refused_cli(protected, capsys, "--write", "--report", str(protected.holdout / "x.check.json"), labels=detour)
    assert protected.labels.read_text(encoding="utf-8") == before


def test_canonical_paths_pass_and_links_are_named(protected, tmp_path):
    assert calc.canonical_problem(protected.holdout / "x.check.json", protected.repo) is None
    assert "canonical" in calc.canonical_problem(protected.holdout / "a" / ".." / "x.check.json", protected.repo)


def test_write_needs_labels_inside_the_protected_folder(protected, capsys):
    outside = protected.repo / "docs" / "labels.jsonl"
    write_labels(outside, [identity_label(795)])
    before = outside.read_text(encoding="utf-8")
    refused_cli(protected, capsys, "--write", "--report", str(protected.holdout / "x.check.json"), labels=outside)
    assert outside.read_text(encoding="utf-8") == before


# --- When --write may change the labels (review finding 2) ------------------------------------


def test_write_refuses_once_the_labels_hash_is_recorded(protected, capsys):
    write_labels(protected.labels, [identity_label(783)])
    protected.write_seal(labels=f"`{'b' * 64}`")
    before = protected.labels.read_text(encoding="utf-8")
    assert "frozen" in refused_cli(protected, capsys, "--write")
    assert protected.labels.read_text(encoding="utf-8") == before


def test_write_refuses_without_the_seal_doc(protected, capsys):
    write_labels(protected.labels, [identity_label(784)])
    protected.seal.unlink()
    assert "seal doc" in refused_cli(protected, capsys, "--write")


@pytest.mark.parametrize(
    "seal_text",
    [
        SEAL_ROWS.format(commit=FREEZE, labels="not recorded yet") + "| Labels file SHA-256 | not recorded yet |\n",
        SEAL_ROWS.format(commit=FREEZE, labels="not recorded yet") + f"| Labels file SHA-256 | `{'c' * 64}` |\n",
        SEAL_ROWS.format(commit=FREEZE, labels=f"`{'c' * 64}`") + f"| Labels file SHA-256 | `{'c' * 64}` |\n",
        SEAL_ROWS.format(commit=FREEZE, labels="pending"),
        "| Record | Value |\n|---|---|\n| Code freeze commit | " + FREEZE + " |\n",
    ],
    ids=["repeated-row", "repeated-with-hash", "repeated-hash", "malformed-value", "missing-row"],
)
def test_write_refuses_a_missing_or_ambiguous_labels_record(protected, capsys, seal_text):
    write_labels(protected.labels, [identity_label(785)])
    protected.seal.write_text(seal_text, encoding="utf-8")
    before = protected.labels.read_text(encoding="utf-8")
    refused_cli(protected, capsys, "--write")
    assert protected.labels.read_text(encoding="utf-8") == before


def test_write_waits_for_the_code_freeze_record(protected, capsys):
    write_labels(protected.labels, [identity_label(786)])
    protected.write_seal(commit="not recorded yet")
    assert "freeze" in refused_cli(protected, capsys, "--write")


# --- File errors never print a path (review finding 6) ----------------------------------------


def corrupt_report_file(root):
    path = root / SOURCE_PATH
    path.write_bytes(path.read_bytes() + b"\n===== PAGE 9 =====\n\xff\xfe\xfa bad bytes")
    return path


def test_an_undecodable_source_page_is_an_error_code(root):
    corrupt_report_file(root)
    check = calc.check_label(identity_label(196), root)
    assert "source_unreadable" in codes(check)
    assert "UnicodeDecodeError" in " ".join(message for _, message in check.errors)


def test_a_permission_error_on_a_source_page_is_an_error_code(root, monkeypatch):
    def denied(path, page):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(calc, "page_text", denied)
    assert "source_unreadable" in codes(calc.check_label(identity_label(197), root))


def test_an_unexpected_failure_inside_a_label_is_an_error_code(root, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("AAA 2024 detail")

    monkeypatch.setattr(calc, "run_program", broken)
    check = calc.check_label(identity_label(198), root)
    assert codes(check) == {"internal_error"}


def test_the_command_line_shows_no_path_when_a_source_cannot_be_read(protected, capsys):
    corrupt_report_file(protected.repo)
    write_labels(protected.labels, [identity_label(799)])
    assert protected.run() == 1
    captured = capsys.readouterr()
    assert "financial_statements" not in captured.out + captured.err
    assert json.loads(captured.out.splitlines()[0])["error:source_unreadable"] == 1


def test_the_command_line_reports_an_unreadable_labels_file_by_type(protected, monkeypatch, capsys):
    write_labels(protected.labels, [identity_label(800)])

    def denied(path):
        raise PermissionError(13, "Permission denied", "AAA/2024/secret")

    monkeypatch.setattr(calc, "load_labels", denied)
    assert protected.run() == 2
    captured = capsys.readouterr()
    assert "PermissionError" in captured.err and "AAA" not in captured.out + captured.err


def test_seal_records_need_exactly_one_filled_row():
    commit, digest = "1" * 40, "2" * 64
    text = (
        f"| Code freeze commit | `{commit}` |\n| Facts parquet SHA-256 | not recorded yet |\n"
        f"| Labels file SHA-256 | `{digest}` |\n| Labels file SHA-256 | `{digest}` |\n"
    )
    records = calc.seal_records(text)
    assert records["Code freeze commit"] == commit
    assert records["Facts parquet SHA-256"] is None
    assert records["Labels file SHA-256"] is None  # repeated rows are ambiguous


def test_the_seal_doc_rows_parse_once_filled_in():
    text = (REPO_ROOT / "docs" / "holdout_v1_seal.md").read_text(encoding="utf-8")
    assert set(calc.seal_records(text).values()) == {None}  # nothing recorded on this branch
    values = {"Code freeze commit": "a" * 40, "Facts parquet SHA-256": "b" * 64, "Labels file SHA-256": "c" * 64}
    for name, value in values.items():
        row = f"| {name} | not recorded yet |"
        assert text.count(row) == 1
        text = text.replace(row, f"| {name} | `{value}` |")
    assert calc.seal_records(text) == values


def test_document_scope_ignores_copy_numbers():
    assert calc.document_scope("HDB_financial_statements_2023_consolidated_1") == "consolidated"
    assert calc.document_scope("EVF_financial_statements_2018") == "unspecified"


def test_usd_and_unitless_count_units_are_supported_and_currencies_do_not_mix():
    usd_op = {
        "name": "loan_usd",
        "kind": "amount",
        "ticker": "AAA",
        "report_year": 2024,
        "fiscal_year": 2024,
        "scope": "consolidated",
        "statement": "notes",
        "source_path": "data/external/ViFinQA/financial_statements/AAA/2024/AAA_financial_statements_2024_consolidated/AAA_financial_statements_2024_consolidated_extracted.txt",
        "page": 1,
        "table": None,
        "row": None,
        "column_index": None,
        "column": "2024",
        "line_code": None,
        "printed_value": "5.000.000",
        "printed_unit": "USD",
        "unit_evidence": "USD",
    }
    vnd_op = dict(usd_op, name="loan_vnd", printed_unit="VND", unit_evidence="VND")
    usd_label = value_label(901, [usd_op], [{"id": "a", "op": "identity", "args": ["loan_usd"]}], "triệu USD")
    usd_check = calc.check_label(usd_label, source_root=None)
    assert usd_check.ok and usd_check.computed["answer_kind"] == "amount_usd"
    assert usd_check.computed["gold_value_exact"] == "5"

    mixed = value_label(902, [usd_op, vnd_op], [{"id": "s", "op": "sum", "args": ["loan_usd", "loan_vnd"]}], "USD")
    assert "dimension_mismatch" in codes(calc.check_label(mixed, source_root=None))

    c1 = {"name": "n1", "kind": "constant", "value": "1", "source": "question"}
    c2 = {"name": "n2", "kind": "constant", "value": "2", "source": "question"}
    for unit in ("count", "unitless"):
        cnt_label = value_label(903, [c1, c2], [{"id": "s", "op": "sum", "args": ["n1", "n2"]}], unit)
        cnt_check = calc.check_label(cnt_label, source_root=None)
        assert cnt_check.ok and cnt_check.computed["gold_value_exact"] == "3"
