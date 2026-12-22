"""Modular presentation components for FinRAG Financial Research Workbench.

Strictly presentation-only: imports only ``src.application`` and ``ui.theme`` (plus
Streamlit, Altair, Pandas, and Python stdlib). Performs zero financial reasoning or
independent verification.
"""

import json
import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import altair as alt
import pandas as pd
import streamlit as st

from src.application import (
    CatalogMetricDTO,
    CorpusSummaryDTO,
    EvidenceDTO,
    FinRAGResponse,
    ResponseStatus,
    SourceTablePreviewDTO,
    TickerCoverageDTO,
    VerificationCheckDTO,
    format_vi_number,
)
from ui.theme import (
    SCOPE_DISPLAY_VI,
    _clean_html,
    _esc,
    _group_verification_checks,
    _render_html,
)

_MONEY_UNITS = frozenset({"VND", "nghìn VND", "triệu VND", "tỷ VND"})

STATEMENT_LABELS_VI: Dict[str, str] = {
    "balance_sheet": "Bảng cân đối kế toán",
    "income_statement": "Báo cáo KQKD",
    "cash_flow": "Lưu chuyển tiền tệ",
    "ratio": "Tỷ số tài chính",
    "growth": "Tăng trưởng",
    "other": "Khác",
}

SERIES_OPS_VI: Dict[str, str] = {
    "max": "Năm cao nhất",
    "min": "Năm thấp nhất",
    "avg": "Trung bình giai đoạn",
    "sum": "Tổng giai đoạn",
    "growth": "Tăng trưởng giai đoạn",
}


def _lower_first(phrase: str) -> str:
    """Lowercase only the initial character unless the phrase begins with an acronym."""
    text = (phrase or "").strip()
    if len(text) >= 2 and text[:2].isupper():
        return text
    return text[:1].lower() + text[1:] if text else ""


def _normalize_label_key(label: str) -> str:
    return re.sub(r"\s+", " ", (label or "").strip().lower())


# ==============================================================================
# 1. GROUNDED MINI-CHART (MULTI-PERIOD OR TWO-COMPANY COMPARISON ONLY)
# ==============================================================================
def build_grounded_chart_data(
    evidence: List[EvidenceDTO],
) -> Optional[Tuple[pd.DataFrame, str, str]]:
    """Prepare a display-only chart DataFrame strictly from verified evidence facts.

    Returns ``(df, unit_label, axis_title)`` only when at least 2 evidence items share
    a compatible unit and represent either:
    - one company's same line item across distinct fiscal years (time series), or
    - distinct companies compared on the same fiscal year (peer comparison).

    Returns ``None`` for single-fact answers, numerator/denominator ratio pairs, or
    facts with unknown/incompatible units.
    """
    if len(evidence) < 2:
        return None

    if any(
        ev.unit_status == "unknown" or not math.isfinite(ev.value) or not math.isfinite(ev.unit_scale)
        for ev in evidence
    ):
        return None

    units = [ev.unit or "" for ev in evidence]
    all_money = all(u in _MONEY_UNITS for u in units)
    all_same_unit = len(set(units)) == 1
    if not all_money and not all_same_unit:
        return None

    tickers = {ev.ticker for ev in evidence}
    years = {ev.fiscal_year for ev in evidence}

    is_time_series = len(tickers) == 1 and len(years) >= 2
    is_peer_compare = len(tickers) >= 2 and len(years) == 1

    if is_time_series:
        # Ensure we are plotting the same accounting line across years, not ratio operands.
        codes = {ev.line_code for ev in evidence if ev.line_code}
        if len(codes) > 1:
            return None
        if not codes:
            labels = {_normalize_label_key(ev.original_label) for ev in evidence}
            if len(labels) > 1:
                return None
        ordered = sorted(evidence, key=lambda item: item.fiscal_year)
        # Deduplicate repeated identical fiscal years if any
        if len({ev.fiscal_year for ev in ordered}) < 2:
            return None
        axis_title = "Năm tài chính"
        row_labels = [str(ev.fiscal_year) for ev in ordered]
    elif is_peer_compare:
        ordered = list(evidence)
        if len({ev.ticker for ev in ordered}) != len(ordered):
            return None
        axis_title = "Doanh nghiệp"
        row_labels = [ev.ticker for ev in ordered]
    else:
        return None

    normalized_values = [
        ev.value * ev.unit_scale if all_money else ev.value for ev in ordered
    ]

    if all_money:
        max_abs = max(abs(v) for v in normalized_values)
        if max_abs >= 1e9:
            divisor, unit_label = 1e9, "tỷ đồng"
        elif max_abs >= 1e6:
            divisor, unit_label = 1e6, "triệu đồng"
        else:
            divisor, unit_label = 1.0, "đồng"
        scaled = [v / divisor for v in normalized_values]
    else:
        unit_raw = units[0]
        unit_label = "đồng/cổ phiếu" if unit_raw == "VND/share" else (unit_raw or "đơn vị")
        scaled = normalized_values

    records = []
    for label, ev, val in zip(row_labels, ordered, scaled):
        records.append({
            "label": label,
            "value": val,
            "display_value": f"{format_vi_number(val, 2)} {unit_label}",
            "ticker": ev.ticker,
            "fiscal_year": ev.fiscal_year,
            "source_label": ev.original_label,
        })

    return pd.DataFrame(records), unit_label, axis_title


def render_grounded_chart(
    evidence: List[EvidenceDTO],
    title: str,
    highlight_label: Optional[str] = None,
    dark_mode: bool = False,
) -> None:
    """Render a minimal flat Altair chart strictly from cited evidence values."""
    payload = build_grounded_chart_data(evidence)
    if payload is None:
        return

    df, unit_label, axis_title = payload
    sort_order = list(df["label"])

    highlight_clean = (highlight_label or "").strip().replace("Năm ", "")
    has_highlight = bool(highlight_clean) and highlight_clean in set(df["label"])
    df = df.copy()
    df["bar_role"] = [
        "highlighted" if (has_highlight and lbl == highlight_clean) else "base"
        for lbl in df["label"]
    ]

    st.markdown(
        _clean_html(
            '<div style="font-size: 0.78rem; font-weight: 700; text-transform: uppercase; '
            'letter-spacing: 0.04em; color: var(--text-secondary); margin: 0.35rem 0 0.25rem 0;">'
            f'Trực quan hóa số liệu nguồn ({_esc(title)} · {_esc(unit_label)})'
            "</div>"
        ),
        unsafe_allow_html=True,
    )

    if dark_mode:
        bar_default = "#3B82F6"
        bar_highlight_range = ["#60A5FA", "#475569"]
        label_color = "#CBD5E1"
        title_color = "#94A3B8"
        grid_color = "#243247"
        domain_color = "#334155"
        value_text_color = "#F1F5F9"
        chart_bg = "#111827"
    else:
        bar_default = "#0F2744"
        bar_highlight_range = ["#1D4ED8", "#64748B"]
        label_color = "#334155"
        title_color = "#475569"
        grid_color = "#E2E8F0"
        domain_color = "#CBD5E1"
        value_text_color = "#0F172A"
        chart_bg = "#FFFFFF"

    color_enc = (
        alt.Color(
            "bar_role:N",
            scale=alt.Scale(domain=["highlighted", "base"], range=bar_highlight_range),
            legend=None,
        )
        if has_highlight
        else alt.value(bar_default)
    )

    base = alt.Chart(df).encode(
        x=alt.X(
            "label:N",
            sort=sort_order,
            title=axis_title,
            axis=alt.Axis(labelAngle=0, labelColor=label_color, titleColor=title_color),
        ),
        y=alt.Y(
            "value:Q",
            title=unit_label,
            axis=alt.Axis(
                labelColor=title_color,
                titleColor=title_color,
                gridColor=grid_color,
                labelExpr="replace(format(datum.value, ',.0f'), /,/g, '.')",
            ),
        ),
        tooltip=[
            alt.Tooltip("label:N", title=axis_title),
            alt.Tooltip("display_value:N", title="Giá trị"),
            alt.Tooltip("source_label:N", title="Khoản mục BCTC"),
        ],
    )

    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=40).encode(
        color=color_enc
    )
    labels = base.mark_text(
        align="center",
        baseline="bottom",
        dy=-6,
        color=value_text_color,
        fontSize=11,
        fontWeight="bold",
    ).encode(text="display_value:N")

    chart = (
        (bars + labels)
        .properties(height=215, background=chart_bg)
        .configure_view(strokeWidth=0, fill=chart_bg)
        .configure_axis(domainColor=domain_color, tickColor=domain_color)
    )
    st.altair_chart(chart, width="stretch")
    st.caption("Biểu đồ hiển thị trực tiếp từ các ô dữ kiện BCTC ở Tầng 04, không bổ sung số liệu ngoài dẫn chứng.")


# ==============================================================================
# 2. GUIDED QUERY BUILDER
# ==============================================================================
def build_guided_query(
    *,
    mode: str,
    ticker: str,
    metric_phrase: str,
    year: int = 2024,
    second_ticker: Optional[str] = None,
    year_start: Optional[int] = None,
    year_end: Optional[int] = None,
    series_op: str = "max",
    scope: str = "consolidated",
) -> str:
    """Compose a canonical Vietnamese question string for ``FinRAGApplication.ask``."""
    tk = (ticker or "").strip().upper()
    phrase = (metric_phrase or "").strip()
    phrase_lower = _lower_first(phrase)
    scope_suffix = " riêng" if scope == "separate" else ""

    if mode == "compare" and second_ticker:
        tk2 = second_ticker.strip().upper()
        return f"Công ty nào có {phrase_lower} cao hơn năm {year}{scope_suffix}, {tk} hay {tk2}?"

    if mode == "series" and year_start is not None and year_end is not None:
        y1, y2 = sorted((int(year_start), int(year_end)))
        if series_op == "max":
            return f"Năm nào {tk} có {phrase_lower} cao nhất từ năm {y1} đến năm {y2}{scope_suffix}?"
        if series_op == "min":
            return f"Năm nào {tk} có {phrase_lower} thấp nhất từ năm {y1} đến năm {y2}{scope_suffix}?"
        if series_op == "avg":
            return f"{phrase} trung bình của {tk} từ năm {y1} đến năm {y2}{scope_suffix}"
        if series_op == "sum":
            return f"Tổng {phrase_lower} của {tk} từ năm {y1} đến năm {y2}{scope_suffix}"
        if series_op == "growth":
            return f"Tăng trưởng {phrase_lower} của {tk} từ năm {y1} đến năm {y2}{scope_suffix}"

    return f"{phrase} {tk} năm {year}{scope_suffix}"


def render_guided_query_builder(summary: CorpusSummaryDTO) -> Optional[str]:
    """Render structured controls that build a valid Vietnamese query matching corpus scope."""
    if not summary.tickers:
        st.info("Chưa nạp dữ liệu BCTC cục bộ để sử dụng trình dựng câu hỏi có hướng dẫn.")
        return None

    corp_tickers = [t for t in summary.tickers if t.schema_family == "circular_200"]
    bank_tickers = [t for t in summary.tickers if t.schema_family == "credit_institution"]

    group_options = []
    if corp_tickers:
        group_options.append("Doanh nghiệp (TT200/133)")
    if bank_tickers:
        group_options.append("Ngân hàng / TCTD")

    with st.container(border=True):
        top_c1, top_c2 = st.columns([1.15, 1.35], vertical_alignment="bottom")
        with top_c1:
            selected_group = st.segmented_control(
                "Nhóm đơn vị",
                options=group_options,
                default=group_options[0],
                key="gb_group",
            ) or group_options[0]

        is_bank = selected_group == "Ngân hàng / TCTD"
        available_tickers = bank_tickers if is_bank else corp_tickers
        tickers_map: Dict[str, TickerCoverageDTO] = {t.ticker: t for t in available_tickers}
        ticker_codes = list(tickers_map.keys())

        mode_labels = {
            "single": "1 năm",
            "compare": "So sánh 2 đơn vị",
            "series": "Chuỗi nhiều năm",
        }
        mode_keys = ["single", "compare"] if is_bank else ["single", "compare", "series"]
        with top_c2:
            selected_mode = st.segmented_control(
                "Kiểu phân tích",
                options=mode_keys,
                default="single",
                format_func=lambda k: mode_labels[k],
                key="gb_mode",
            ) or "single"

        if is_bank:
            metric_pool = [m for m in summary.metrics if m.category == "bank_item"]
        elif selected_mode == "single":
            metric_pool = [m for m in summary.metrics if m.category in {"base_metric", "catalog_line"}]
        else:
            # Multi-year / peer comparison works cleanly on absolute lines and base metrics
            metric_pool = [
                m
                for m in summary.metrics
                if m.category in {"base_metric", "catalog_line"} and m.key != "revenue_growth"
            ]

        metric_by_label: Dict[str, CatalogMetricDTO] = {}
        for m in metric_pool:
            code_tag = f" [Mã {m.line_code}]" if m.line_code else ""
            label = f"{m.vietnamese_name}{code_tag}"
            metric_by_label[label] = m
        metric_labels = list(metric_by_label.keys())

        default_tk_idx = ticker_codes.index("VCB") if (is_bank and "VCB" in ticker_codes) else (
            ticker_codes.index("FPT") if (not is_bank and "FPT" in ticker_codes) else 0
        )

        row_cols = st.columns([1, 1.8, 1, 0.9], vertical_alignment="bottom")
        with row_cols[0]:
            ticker = st.selectbox("Mã CK", options=ticker_codes, index=default_tk_idx, key="gb_ticker")
        cov = tickers_map[ticker]
        years_desc = list(reversed(cov.years)) if cov.years else [2024]

        with row_cols[1]:
            chosen_metric_label = st.selectbox("Chỉ tiêu", options=metric_labels, key="gb_metric")
        chosen_metric = metric_by_label[chosen_metric_label]

        second_ticker: Optional[str] = None
        year_val = years_desc[0]
        year_start = cov.years[0] if cov.years else 2020
        year_end = cov.years[-1] if cov.years else 2024
        series_op = "max"

        with row_cols[2]:
            if selected_mode == "compare":
                other_codes = [c for c in ticker_codes if c != ticker] or [ticker]
                default_other = other_codes.index("VNM") if "VNM" in other_codes else (
                    other_codes.index("BID") if "BID" in other_codes else 0
                )
                second_ticker = st.selectbox(
                    "So sánh với",
                    options=other_codes,
                    index=default_other,
                    key="gb_ticker_2",
                )
            elif selected_mode == "series":
                series_op = st.selectbox(
                    "Phép tổng hợp",
                    options=list(SERIES_OPS_VI.keys()),
                    format_func=lambda k: SERIES_OPS_VI[k],
                    key="gb_series_op",
                )
            else:
                year_val = st.selectbox("Năm tài chính", options=years_desc, key="gb_year")

        scope_options = ["consolidated", "separate"] if "separate" in cov.scopes else ["consolidated"]
        with row_cols[3]:
            scope = st.selectbox(
                "Phạm vi",
                options=scope_options,
                format_func=lambda s: "Hợp nhất" if s == "consolidated" else "Riêng",
                key="gb_scope",
            )

        if selected_mode == "compare":
            other_cov = tickers_map.get(second_ticker or "")
            common_years = sorted(
                set(cov.years).intersection(other_cov.years) if other_cov else set(cov.years),
                reverse=True,
            ) or years_desc
            year_val = st.selectbox("Năm so sánh chung", options=common_years, key="gb_cmp_year")
        elif selected_mode == "series":
            sc1, sc2 = st.columns(2)
            sorted_asc = sorted(cov.years) if cov.years else [2020, 2024]
            default_start_idx = max(0, len(sorted_asc) - 4)
            with sc1:
                year_start = st.selectbox("Từ năm", options=sorted_asc, index=default_start_idx, key="gb_y1")
            end_candidates = [y for y in sorted_asc if y > year_start] or sorted_asc
            with sc2:
                year_end = st.selectbox(
                    "Đến năm",
                    options=end_candidates,
                    index=len(end_candidates) - 1,
                    key="gb_y2",
                )

        composed = build_guided_query(
            mode=selected_mode,
            ticker=ticker,
            second_ticker=second_ticker,
            metric_phrase=chosen_metric.sample_phrase,
            year=year_val,
            year_start=year_start,
            year_end=year_end,
            series_op=series_op,
            scope=scope,
        )

        prev_c1, prev_c2 = st.columns([3.4, 1.1], vertical_alignment="center")
        with prev_c1:
            st.markdown(f"**Câu hỏi được tạo:** `{composed}`")
        with prev_c2:
            if st.button(
                "Phân tích câu này",
                type="primary",
                icon=":material/play_arrow:",
                width="stretch",
                key="gb_submit",
            ):
                return composed
    return None


# ==============================================================================
# 3. OCR SOURCE TABLE PREVIEW
# ==============================================================================
def render_source_table_preview(
    preview: SourceTablePreviewDTO,
    *,
    widget_key: str,
) -> None:
    """Render an unedited OCR HTML table highlighting the exact cited ``row_index``."""
    if not preview.available or not preview.rows:
        st.caption(preview.unavailable_reason or "Không có bản xem trước bảng OCR gốc.")
        return

    total_rows = len(preview.rows)
    target_idx = preview.row_index
    max_cols = max(len(r) for r in preview.rows)

    show_all = True
    if total_rows > 35 and target_idx is not None:
        show_all = st.toggle(
            f"Hiển thị toàn bộ {total_rows} dòng của bảng (mặc định hiển thị vùng quanh dòng trích lục)",
            value=False,
            key=f"ocr_full_{widget_key}",
        )

    if show_all or target_idx is None:
        row_indices = list(range(total_rows))
    else:
        # Always include first 2 header rows plus ±10 rows around the cited row
        header_idxs = list(range(min(2, total_rows)))
        window_start = max(len(header_idxs), target_idx - 10)
        window_end = min(total_rows, target_idx + 11)
        row_indices = header_idxs + list(range(window_start, window_end))

    body_rows_html: List[str] = []
    for r_idx in row_indices:
        row = preview.rows[r_idx]
        padded = row + [""] * (max_cols - len(row))
        is_header = r_idx == 0
        is_target = target_idx is not None and r_idx == target_idx
        row_cls = ' class="finrag-ocr-highlight"' if is_target else ""
        tag = "th" if is_header else "td"
        marker = f"▶ r{r_idx}" if is_target else f"r{r_idx}"
        cells = [f'<{tag} class="finrag-ocr-row-idx">{marker}</{tag}>']
        for cell in padded:
            cells.append(f"<{tag}>{_esc(cell)}</{tag}>")
        body_rows_html.append(f"<tr{row_cls}>{''.join(cells)}</tr>")

    table_html = (
        '<div class="finrag-ocr-table-wrap">'
        '<table class="finrag-ocr-table">'
        f"{''.join(body_rows_html)}"
        "</table></div>"
    )
    _render_html(table_html)
    if target_idx is not None:
        st.caption(
            f"Dòng trích lục đang được tô sáng: r{target_idx} trên Trang {preview.page} "
            f"({preview.table_id}). Nội dung hiển thị nguyên văn từ tệp OCR."
        )


# ==============================================================================
# 4. FILTERABLE VERIFICATION CHECKLIST
# ==============================================================================
def render_verification_checklist(checks: List[VerificationCheckDTO]) -> None:
    """Render a filterable, scannable audit table for all verification checks."""
    if not checks:
        st.caption("Không có mục kiểm định nào được ghi nhận.")
        return

    grouped = _group_verification_checks(checks)
    group_lookup: Dict[str, str] = {}
    for grp_name, grp_checks in grouped.items():
        for chk in grp_checks:
            group_lookup[chk.name] = grp_name

    n_all = len(checks)
    n_issue = sum(1 for c in checks if c.status in {"FAIL", "WARNING"})
    n_pass = sum(1 for c in checks if c.status == "PASS")
    n_not_run = sum(1 for c in checks if c.status == "NOT_RUN")

    filter_options = [
        f"Tất cả ({n_all})",
        f"Cảnh báo / Lỗi ({n_issue})",
        f"Đạt ({n_pass})",
        f"Không áp dụng ({n_not_run})",
    ]
    default_filter = filter_options[1] if n_issue > 0 else filter_options[0]
    chosen = st.segmented_control(
        "Lọc trạng thái kiểm tra",
        options=filter_options,
        default=default_filter,
        key="verif_filter",
    ) or filter_options[0]

    status_badge_map = {
        "PASS": "✓ PASS",
        "WARNING": "⚠ WARN",
        "FAIL": "✕ FAIL",
        "NOT_RUN": "– NOT_RUN",
    }

    rows = []
    for c in checks:
        if chosen.startswith("Cảnh báo") and c.status not in {"FAIL", "WARNING"}:
            continue
        if chosen.startswith("Đạt") and c.status != "PASS":
            continue
        if chosen.startswith("Không áp dụng") and c.status != "NOT_RUN":
            continue
        rows.append({
            "Nhóm kiểm định": group_lookup.get(c.name, "Khác"),
            "Chỉ mục": c.name,
            "Trạng thái": status_badge_map.get(c.status, c.status),
            "Mức độ": c.severity,
            "Nội dung đối soát": c.message,
        })

    if not rows:
        st.caption("Không có mục kiểm tra nào thuộc bộ lọc đang chọn.")
        return

    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={
            "Nhóm kiểm định": st.column_config.TextColumn(width="medium"),
            "Chỉ mục": st.column_config.TextColumn(width="medium"),
            "Trạng thái": st.column_config.TextColumn(width="small"),
            "Mức độ": st.column_config.TextColumn(width="small"),
            "Nội dung đối soát": st.column_config.TextColumn(width="large"),
        },
    )


# ==============================================================================
# 5. AUDIT PACK EXPORTER (JSON + MARKDOWN)
# ==============================================================================
def format_audit_markdown(resp: FinRAGResponse) -> str:
    """Format an honest, traceable Markdown verification dossier for export."""
    lines: List[str] = [
        "# Biên Bản Đối Soát Kết Quả FinRAG",
        "",
        f"- **Câu hỏi:** {resp.query}",
        f"- **Trạng thái hệ thống:** `{resp.status.value}`",
        f"- **Độ trễ xử lý:** {format_vi_number(resp.latency_ms, 2)} ms",
    ]
    if resp.ticker:
        lines.append(f"- **Mã chứng khoán:** `{resp.ticker}`")
    if resp.fiscal_year:
        lines.append(f"- **Niên độ tài chính:** {resp.fiscal_year}")
    elif resp.years:
        lines.append(f"- **Giai đoạn:** {' – '.join(map(str, resp.years))}")
    if resp.statement_scope:
        lines.append(f"- **Phạm vi báo cáo:** {SCOPE_DISPLAY_VI.get(resp.statement_scope, resp.statement_scope)}")

    if resp.planner and resp.planner.layer == "llm":
        lines.append(
            f"- **Bộ lập kế hoạch:** Lớp 3 (LLM planner thử nghiệm · `{resp.planner.model or 'N/A'}` · `{resp.planner.outcome}`)"
        )
    elif resp.planner and resp.planner.layer == "template":
        lines.append("- **Bộ lập kế hoạch:** Lớp 1–2 (Template planner tất định, không dùng LLM)")

    if resp.calculation is not None:
        calc = resp.calculation
        lines.extend([
            "",
            "## 1. Kết quả tính toán tất định",
            "",
            f"- **Chỉ tiêu:** {calc.display_name}",
            f"- **Giá trị hiển thị:** **{calc.formatted_value}**",
            f"- **Giá trị đầy đủ:** `{calc.raw_value_display}`",
            f"- **Công thức / Chương trình:** `{calc.formula}`",
        ])
        if calc.answer_label:
            lines.append(f"- **Đối tượng lựa chọn:** {calc.answer_label}")
        if calc.methodology:
            lines.append(f"- **Phương pháp luận:** {calc.methodology}")

    if resp.resolution and resp.resolution.assumptions:
        lines.extend(["", "### Giả định áp dụng", ""])
        for note in resp.resolution.assumptions:
            lines.append(f"- {note}")

    if resp.verification is not None:
        verif = resp.verification
        pass_cnt = sum(1 for c in verif.checks if c.status == "PASS")
        run_cnt = sum(1 for c in verif.checks if c.status != "NOT_RUN")
        lines.extend([
            "",
            "## 2. Kết quả kiểm định",
            "",
            f"- **Trạng thái kiểm định:** `{verif.status}` ({pass_cnt}/{run_cnt} kiểm tra đã chạy đạt, tổng {len(verif.checks)} kiểm tra)",
        ])
        if verif.warnings:
            lines.append("- **Lưu ý:**")
            for w in verif.warnings:
                lines.append(f"  - {w}")
        if verif.errors:
            lines.append("- **Lỗi kiểm định:**")
            for err in verif.errors:
                lines.append(f"  - {err}")
        if verif.checks:
            lines.extend([
                "",
                "| Chỉ mục | Trạng thái | Mức độ | Nội dung đối soát |",
                "|---|---|---|---|",
            ])
            for c in verif.checks:
                msg_safe = c.message.replace("|", "\\|").replace("\n", " ")
                lines.append(f"| `{c.name}` | `{c.status}` | `{c.severity}` | {msg_safe} |")

    if resp.evidence:
        lines.extend([
            "",
            "## 3. Dẫn chứng & Chuỗi trích lục BCTC",
            "",
            "| # | Mã CK | Niên độ | Khoản mục nguyên văn | Mã số | Giá trị quy đổi | Giá trị trên báo cáo | Trang | Bảng / Hàng | Nguồn |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ])
        for idx, ev in enumerate(resp.evidence, start=1):
            label_safe = ev.original_label.replace("|", "\\|")
            table_loc = f"`{ev.table_id}` ({ev.row_id or 'N/A'})"
            lines.append(
                f"| {idx} | `{ev.ticker}` | {ev.fiscal_year} | {label_safe} | "
                f"{ev.line_code or '—'} | {ev.formatted_value} | {ev.source_value_display} | "
                f"{ev.page} | {table_loc} | `{ev.source_path}` (`{ev.fact_id}`) |"
            )

    if resp.error_message:
        lines.extend([
            "",
            "## Ghi chú từ chối / Lỗi",
            "",
            resp.error_message,
        ])

    lines.extend([
        "",
        "---",
        "*Lưu ý: Đây là bản mẫu nghiên cứu FinRAG. Trạng thái `VERIFIED` có nghĩa các kiểm tra liệt kê đã đạt, không thay thế kiểm toán chuyên nghiệp hoặc tư vấn đầu tư.*",
    ])
    return "\n".join(lines)


def render_export_actions(resp: FinRAGResponse) -> None:
    """Render download buttons for JSON data contract and Markdown audit dossier."""
    slug_ticker = (resp.ticker or "finrag").lower()
    slug_year = str(resp.fiscal_year or (resp.years[-1] if resp.years else "query"))
    base_name = f"finrag_{slug_ticker}_{slug_year}"

    json_bytes = json.dumps(resp.model_dump(), ensure_ascii=False, indent=2).encode("utf-8")
    md_bytes = format_audit_markdown(resp).encode("utf-8")

    with st.container(horizontal=True):
        st.download_button(
            label="Tải biên bản đối soát (.md)",
            data=md_bytes,
            file_name=f"{base_name}_audit.md",
            mime="text/markdown",
            icon=":material/description:",
            key="dl_audit_md",
        )
        st.download_button(
            label="Tải JSON Contract (.json)",
            data=json_bytes,
            file_name=f"{base_name}_contract.json",
            mime="application/json",
            icon=":material/download:",
            key="dl_audit_json",
        )


# ==============================================================================
# 6. ACTIONABLE REFUSAL SUGGESTIONS
# ==============================================================================
def render_followup_suggestions(
    suggestions: List[str],
    on_select: Callable[[str], None],
) -> None:
    """Render clickable valid follow-up queries beneath a refusal card."""
    if not suggestions:
        return
    st.markdown(
        _clean_html(
            '<div style="font-size: 0.78rem; font-weight: 700; text-transform: uppercase; '
            'letter-spacing: 0.04em; color: var(--text-muted); margin: 0.5rem 0 0.35rem 0;">'
            "Thử nhanh một câu hỏi hợp lệ liên quan:"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
    cols = st.columns(len(suggestions))
    for idx, q in enumerate(suggestions):
        with cols[idx]:
            if st.button(q, key=f"refusal_suggest_{idx}", icon=":material/arrow_forward:", width="stretch"):
                on_select(q)


# ==============================================================================
# 7. SIDEBAR WORKSPACE (STATUS + SESSION HISTORY + CORPUS EXPLORER)
# ==============================================================================
_HISTORY_ERROR_LABELS_VI: Dict[str, str] = {
    "USER_INPUT_ERROR": "Ngoài phạm vi",
    "DATA_NOT_FOUND": "Thiếu dữ liệu",
    "VERIFICATION_REJECTED": "Bị từ chối",
    "SYSTEM_ERROR": "Lỗi hệ thống",
}


def record_query_history(resp: FinRAGResponse, max_items: int = 15) -> None:
    """Append a query execution summary to session history without adjacent duplicates."""
    history: List[Dict[str, Any]] = st.session_state.setdefault("query_history", [])
    query = (resp.query or "").strip()
    if not query:
        return

    if resp.calculation is not None:
        summary_val = resp.calculation.formatted_value
    elif resp.resolution and resp.resolution.status == "needs_clarification":
        summary_val = "Cần bổ sung"
    elif resp.error_category is not None:
        summary_val = _HISTORY_ERROR_LABELS_VI.get(resp.error_category.value, "Từ chối")
    else:
        summary_val = "Từ chối"

    entry = {
        "query": query,
        "status": resp.status.value,
        "value": summary_val,
    }
    # Move existing identical query to the top so history stays clean and deduplicated
    history = [item for item in history if item.get("query") != query]
    history.insert(0, entry)
    st.session_state["query_history"] = history[:max_items]


def render_sidebar_history(
    slot: Any,
    on_select_query: Callable[[str], None],
) -> None:
    """Populate the reserved sidebar history slot after the active query executes."""
    history: List[Dict[str, Any]] = st.session_state.get("query_history", [])
    with slot.container():
        if not history:
            st.caption("Chưa có truy vấn nào trong phiên này.")
            return

        icon_map = {
            "SUCCESS": "🟢",
            "WARNING": "🟡",
            "REJECTED": "🔴",
            "ERROR": "⚪",
        }
        for idx, item in enumerate(history[:8]):
            dot = icon_map.get(item.get("status", ""), "⚪")
            q_text = item.get("query", "")
            val_text = item.get("value", "")
            short_q = q_text if len(q_text) <= 36 else q_text[:33] + "..."
            btn_label = f"{dot} {short_q} · {val_text}"
            if st.button(btn_label, key=f"hist_btn_{idx}", width="stretch"):
                on_select_query(q_text)

        if len(history) > 1:
            if st.button(
                "Xóa lịch sử phiên",
                key="clear_history_btn",
                icon=":material/delete_sweep:",
                width="stretch",
            ):
                st.session_state["query_history"] = []
                st.rerun()


def render_sidebar_workspace(
    summary: CorpusSummaryDTO,
    on_select_query: Callable[[str], None],
) -> Any:
    """Render the FinRAG sidebar and return a placeholder slot for live session history."""
    with st.sidebar:
        st.markdown("### FinRAG Workbench")
        st.caption("Không gian khám phá phạm vi dữ liệu & lịch sử truy vấn")
        st.toggle("Chế độ tối (Dark mode)", key="dark_mode")

        # 1. Corpus Snapshot
        year_span = (
            f"{summary.year_min}–{summary.year_max}"
            if summary.year_min and summary.year_max
            else "Chưa nạp"
        )
        _render_html(f"""
        <div class="finrag-sb-stat-grid">
            <div class="finrag-sb-stat">
                <div class="finrag-sb-stat-num">{summary.corporate_ticker_count} DN · {summary.bank_ticker_count} NH</div>
                <div class="finrag-sb-stat-lbl">Mã CK trong kho</div>
            </div>
            <div class="finrag-sb-stat">
                <div class="finrag-sb-stat-num">{format_vi_number(summary.total_fact_count, 0)}</div>
                <div class="finrag-sb-stat-lbl">Dữ kiện ({_esc(year_span)})</div>
            </div>
        </div>
        """)

        # 2. Session Query History (populated live via returned placeholder after query runs)
        st.markdown("#### :material/history: Lịch sử phiên")
        history_slot = st.empty()

        # 3. Corpus & Scope Explorer
        st.markdown("#### :material/travel_explore: Tra cứu phạm vi dữ liệu")
        if not summary.tickers:
            st.caption("Không tìm thấy dữ liệu đã xử lý trên máy.")
            return history_slot

        exp_group = st.segmented_control(
            "Nhóm tổ chức",
            options=["TT200/133", "Ngân hàng"],
            default="TT200/133",
            key="sb_exp_group",
        ) or "TT200/133"

        is_bank = exp_group == "Ngân hàng"
        filtered_tickers = [
            t
            for t in summary.tickers
            if t.schema_family == ("credit_institution" if is_bank else "circular_200")
        ]
        if not filtered_tickers:
            st.caption("Không có mã nào trong nhóm này.")
            return history_slot

        tk_map = {t.ticker: t for t in filtered_tickers}
        tk_codes = list(tk_map.keys())
        default_idx = tk_codes.index("VCB") if (is_bank and "VCB" in tk_codes) else (
            tk_codes.index("FPT") if (not is_bank and "FPT" in tk_codes) else 0
        )
        chosen_tk = st.selectbox("Chọn mã CK", options=tk_codes, index=default_idx, key="sb_exp_ticker")
        cov = tk_map[chosen_tk]

        years_label = (
            f"{cov.years[0]}–{cov.years[-1]} ({len(cov.years)} năm)"
            if cov.years
            else "Chưa có năm hợp lệ"
        )
        scopes_label = ", ".join(
            "Hợp nhất" if s == "consolidated" else ("Riêng" if s == "separate" else s)
            for s in cov.scopes
        ) or "—"
        st.caption(
            f"**{chosen_tk}** · Niên độ: {years_label} · Phạm vi: {scopes_label} · "
            f"{format_vi_number(cov.fact_count, 0)} dữ kiện"
        )

        # Metric catalog browser for the selected group
        if is_bank:
            group_metrics = [m for m in summary.metrics if m.category == "bank_item"]
            st.caption("Ngân hàng hỗ trợ 10 chỉ tiêu chuẩn (B0x/TCTD) có kiểm định cân đối riêng.")
        else:
            group_metrics = [m for m in summary.metrics if m.category in {"base_metric", "catalog_line"}]

        search_kw = st.text_input(
            "Lọc nhanh chỉ tiêu",
            placeholder="Ví dụ: tồn kho, lãi vay, EPS, dự phòng...",
            key="sb_metric_search",
        ).strip().lower()

        matching_metrics = [
            m
            for m in group_metrics
            if not search_kw
            or search_kw in m.vietnamese_name.lower()
            or search_kw in (m.line_code or "").lower()
            or search_kw in m.sample_phrase.lower()
        ]

        if not matching_metrics:
            st.caption("Không có chỉ tiêu phù hợp với từ khóa.")
        else:
            selected_metric = st.selectbox(
                f"Chỉ tiêu hỗ trợ ({len(matching_metrics)})",
                options=matching_metrics,
                format_func=lambda m: (
                    f"{m.vietnamese_name} [Mã {m.line_code}]" if m.line_code else m.vietnamese_name
                ),
                key="sb_exp_metric",
            )
            latest_year = cov.years[-1] if cov.years else 2024
            quick_q = build_guided_query(
                mode="single",
                ticker=chosen_tk,
                metric_phrase=selected_metric.sample_phrase,
                year=latest_year,
                scope="consolidated",
            )
            if st.button(
                f"Hỏi: {chosen_tk} ({latest_year})",
                key="sb_ask_btn",
                icon=":material/search:",
                width="stretch",
            ):
                on_select_query(quick_q)
    return history_slot
