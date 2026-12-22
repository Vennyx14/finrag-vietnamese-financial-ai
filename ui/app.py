"""FinRAG — Vietnamese Corporate Financial Research Workbench (Streamlit UI).

Interactive financial research workbench providing deterministic answers with
layered verification, OCR source table inspection, grounded visual comparisons,
corpus scope exploration, and exportable audit dossiers.

Presentation only: imports exclusively from ``src.application``, ``ui.theme``,
and ``ui.components``.
"""

from pathlib import Path
import sys
from typing import Any, Dict, List

# Ensure repository root is in sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st

from src.application import (
    CorpusSummaryDTO,
    EvidenceDTO,
    FinRAGResponse,
    ResponseStatus,
    SourceTablePreviewDTO,
    suggest_followup_queries,
)
from src.application.service import FinRAGApplication, create_application
from ui.components import (
    record_query_history,
    render_export_actions,
    render_followup_suggestions,
    render_grounded_chart,
    render_guided_query_builder,
    render_sidebar_history,
    render_sidebar_workspace,
    render_source_table_preview,
    render_verification_checklist,
)
from ui.theme import (
    _render_html,
    get_finrag_css,
    render_evidence_card_html,
    render_header,
    render_planner_label,
    render_refusal_card,
    render_rejected_plan,
    render_showcase_banner,
    render_tier_1_resolution,
    render_tier_2_calculation,
    render_tier_3_verification,
    render_tier_5_audit,
)

DEFAULT_SHOWCASE_QUERY = "Biên lợi nhuận ròng FPT năm 2024"

QUICK_PRESET_QUERIES: List[str] = [
    "Biên lợi nhuận ròng FPT năm 2024",
    "ROE VNM năm 2023",
    "Tăng trưởng doanh thu FPT năm 2024",
    "Lợi nhuận gộp của FPT năm 2024",
    "Công ty nào có doanh thu thuần cao hơn năm 2024, FPT hay VNM?",
    "Tổng tài sản VCB năm 2024",
    "Nên mua cổ phiếu FPT không?",
]


@st.cache_resource(show_spinner="Đang nạp chỉ mục BCTC và bộ kiểm định FinRAG...")
def load_application() -> FinRAGApplication:
    """Initialize and cache the FinRAG application service.

    Layer 3 (LLM planner) runs only when .env sets FINRAG_LLM_PLANNER=on; it is off by default.
    """
    return create_application()


@st.cache_data(max_entries=128, show_spinner=False)
def _cached_source_table_preview(
    source_path: str,
    page: int,
    table_id: str,
    row_id: str,
    ticker: str,
    fiscal_year: int,
    original_label: str,
) -> Dict[str, Any]:
    """Cache OCR table reads across reruns by exact provenance coordinates."""
    app = load_application()
    ev = EvidenceDTO(
        fact_id="preview",
        ticker=ticker,
        fiscal_year=fiscal_year,
        original_label=original_label,
        value=0.0,
        formatted_value="",
        page=page,
        table_id=table_id,
        row_id=row_id or None,
        source_path=source_path,
    )
    return app.get_source_table_preview(ev).model_dump()


def _activate_query(new_query: str) -> None:
    """Switch active query from any control (presets, builder, sidebar, refusal chips).

    Uses a pending state key so ``query_mode`` is applied before its widget is instantiated
    on the next rerun (avoiding ``StreamlitWidgetAlreadyInstantiatedError``).
    """
    st.session_state["current_query"] = new_query.strip()
    st.session_state["is_showcase"] = False
    st.session_state["_pending_query_mode"] = "Hỏi tự do"
    st.rerun()


def _on_preset_pill_change() -> None:
    chosen = st.session_state.get("quick_preset_pill")
    if chosen:
        st.session_state["current_query"] = chosen
        st.session_state["is_showcase"] = False
        st.session_state["quick_preset_pill"] = None


def _detect_default_dark_mode() -> bool:
    """Detect initial dark preference from Streamlit context without crashing in tests."""
    try:
        return getattr(st.context.theme, "type", "light") == "dark"
    except Exception:
        return False


def main() -> None:
    st.set_page_config(
        page_title="FinRAG — Financial Research Workbench",
        page_icon=":material/analytics:",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    native_dark = _detect_default_dark_mode()
    if "dark_mode" not in st.session_state:
        st.session_state["dark_mode"] = native_dark

    try:
        app = load_application()
    except Exception as error:  # a wrong .env must stop the app, not be skipped silently
        st.markdown(
            get_finrag_css(dark_mode=bool(st.session_state.get("dark_mode", False)), native_dark=native_dark),
            unsafe_allow_html=True,
        )
        render_header()
        st.error(f"Không khởi động được FinRAG: {error}")
        st.stop()

    summary: CorpusSummaryDTO = app.get_corpus_summary()

    # Initialize session state cleanly in one place (apply any pending mode before widget creation)
    if "current_query" not in st.session_state:
        st.session_state["current_query"] = DEFAULT_SHOWCASE_QUERY
        st.session_state["is_showcase"] = True
    elif "is_showcase" not in st.session_state:
        st.session_state["is_showcase"] = False

    pending_mode = st.session_state.pop("_pending_query_mode", None)
    if pending_mode is not None:
        st.session_state["query_mode"] = pending_mode
    elif "query_mode" not in st.session_state:
        st.session_state["query_mode"] = "Hỏi tự do"

    # Sidebar: Theme Toggle + Corpus Snapshot + reserved Session History slot + Scope Explorer
    history_slot = render_sidebar_workspace(summary=summary, on_select_query=_activate_query)
    dark_mode = bool(st.session_state.get("dark_mode", False))
    st.markdown(get_finrag_css(dark_mode=dark_mode, native_dark=native_dark), unsafe_allow_html=True)

    # Compact Header with live corpus & layer-3 status pills
    render_header(summary=summary)

    # Query Workspace Bar (Free-text Terminal | Guided Query Builder)
    mode_col, hint_col = st.columns([1.4, 2.6], vertical_alignment="center")
    with mode_col:
        query_mode = st.segmented_control(
            "Chế độ truy vấn",
            options=["Hỏi tự do", "Dựng câu hỏi có hướng dẫn"],
            key="query_mode",
            label_visibility="collapsed",
        ) or "Hỏi tự do"
    with hint_col:
        st.caption(
            "Hỗ trợ 8 chỉ tiêu cơ bản, 55 dòng BCTC TT200/133 (gồm so sánh & nhiều năm) và 10 chỉ tiêu ngân hàng."
        )

    if query_mode == "Dựng câu hỏi có hướng dẫn":
        guided_query = render_guided_query_builder(summary)
        if guided_query:
            _activate_query(guided_query)
    else:
        with st.form(key="search_form", clear_on_submit=False, border=False):
            in_col, btn_col = st.columns([4.6, 1.3], vertical_alignment="bottom")
            with in_col:
                user_input = st.text_input(
                    label="Nhập câu hỏi tài chính",
                    value=st.session_state["current_query"],
                    placeholder="Ví dụ: Biên lợi nhuận ròng FPT năm 2024, Tổng tài sản VCB năm 2024, ROE VNM năm 2023...",
                    label_visibility="collapsed",
                )
            with btn_col:
                submit_button = st.form_submit_button(
                    label="Phân tích & Kiểm định",
                    type="primary",
                    icon=":material/analytics:",
                    width="stretch",
                )

        if submit_button and user_input.strip():
            st.session_state["current_query"] = user_input.strip()
            st.session_state["is_showcase"] = False

        st.pills(
            "Mẫu truy vấn nhanh",
            options=QUICK_PRESET_QUERIES,
            selection_mode="single",
            key="quick_preset_pill",
            on_change=_on_preset_pill_change,
            label_visibility="collapsed",
        )

    active_query = (st.session_state.get("current_query") or "").strip()
    if not active_query:
        render_sidebar_history(history_slot, on_select_query=_activate_query)
        st.info("Nhập câu hỏi tài chính tiếng Việt ở thanh trên hoặc chọn mẫu truy vấn nhanh để bắt đầu.")
        return

    if st.session_state.get("is_showcase", False):
        render_showcase_banner(active_query)

    with st.spinner("Đang phân giải câu hỏi, truy xuất BCTC và kiểm định tính toán..."):
        resp: FinRAGResponse = app.ask(active_query).for_display()

    record_query_history(resp)
    render_sidebar_history(history_slot, on_select_query=_activate_query)

    # ==========================================================================
    # CASE A: SAFE ABSTENTION / ERROR
    # ==========================================================================
    if resp.status == ResponseStatus.ERROR:
        if resp.resolution:
            render_tier_1_resolution(
                resolution=resp.resolution,
                ticker=resp.ticker,
                fiscal_year=resp.fiscal_year,
                years=resp.years,
                statement_scope=resp.statement_scope,
            )
        render_refusal_card(resp)
        render_planner_label(resp)
        suggestions = suggest_followup_queries(resp, summary)
        render_followup_suggestions(suggestions, _activate_query)
        render_tier_5_audit(resp)
        return

    # ==========================================================================
    # CASE B: LAYER-3 PLAN REJECTED BEFORE COMPUTATION (NO NUMBER SHOWN)
    # ==========================================================================
    if resp.status == ResponseStatus.REJECTED and resp.calculation is None:
        render_rejected_plan(resp)
        suggestions = suggest_followup_queries(resp, summary)
        render_followup_suggestions(suggestions, _activate_query)
        return

    # ==========================================================================
    # CASE C: ANSWERED (VERIFIED / WARNING / REJECTED WITH CALCULATION)
    # ==========================================================================
    if resp.status == ResponseStatus.REJECTED:
        st.error(
            "**KẾT QUẢ ĐÃ BỊ TỪ CHỐI KIỂM ĐỊNH (REJECTED)**\n\n"
            "Số liệu hoặc phương pháp tính toán không vượt qua kiểm định nghiêm ngặt "
            "(Critical Verification Check). FinRAG không xác nhận độ tin cậy của con số này — "
            "vui lòng xem chi tiết vi phạm tại Tầng 03 và tab Bảng kiểm định bên dưới.",
            icon=":material/gpp_bad:",
        )

    # TẦNG 01: Compact Intent Resolution Strip
    render_tier_1_resolution(
        resolution=resp.resolution,
        ticker=resp.ticker,
        fiscal_year=resp.fiscal_year,
        years=resp.years,
        statement_scope=resp.statement_scope,
    )
    render_planner_label(resp)

    # EXECUTIVE 2-COLUMN SUMMARY (ABOVE THE FOLD): TIER 02 HERO | TIER 03 VERIFICATION
    col_hero, col_verif = st.columns([1.3, 1.0], gap="medium")
    with col_hero:
        if resp.calculation:
            render_tier_2_calculation(
                calc=resp.calculation,
                ticker=resp.ticker or "N/A",
                fiscal_year=resp.fiscal_year,
                years=resp.years,
                statement_scope=resp.statement_scope or "consolidated",
                evidence=resp.evidence,
            )
            if resp.evidence:
                render_grounded_chart(
                    resp.evidence,
                    resp.calculation.display_name,
                    highlight_label=resp.calculation.answer_label,
                    dark_mode=dark_mode,
                )
    with col_verif:
        if resp.verification:
            render_tier_3_verification(resp.verification)

    # DEEP-DIVE TABS: EVIDENCE + OCR PREVIEW | VERIFICATION CHECKLIST | AUDIT & EXPORT
    ev_count = len(resp.evidence)
    chk_count = len(resp.verification.checks) if resp.verification else 0
    tab_ev, tab_chk, tab_audit = st.tabs([
        f":material/fact_check: Dẫn chứng BCTC ({ev_count} ô)",
        f":material/checklist: Bảng kiểm định ({chk_count} checks)",
        ":material/data_object: Đối soát kỹ thuật & Xuất hồ sơ",
    ])

    with tab_ev:
        if not resp.evidence:
            st.caption("Không có ô dữ kiện BCTC nào gắn kèm kết quả này.")
        else:
            for idx, ev in enumerate(resp.evidence, start=1):
                _render_html(render_evidence_card_html(ev, idx))
                preview_open = st.toggle(
                    f"Xem ngữ cảnh bảng BCTC gốc — Trang {ev.page} ({ev.table_id})",
                    value=False,
                    key=f"ocr_toggle_{ev.fact_id}_{idx}",
                )
                if preview_open:
                    preview_dict = _cached_source_table_preview(
                        source_path=ev.source_path,
                        page=ev.page,
                        table_id=ev.table_id,
                        row_id=ev.row_id or "",
                        ticker=ev.ticker,
                        fiscal_year=ev.fiscal_year,
                        original_label=ev.original_label,
                    )
                    preview_dto = SourceTablePreviewDTO(**preview_dict)
                    render_source_table_preview(preview_dto, widget_key=f"{ev.fact_id}_{idx}")

    with tab_chk:
        if resp.verification:
            render_verification_checklist(resp.verification.checks)
        else:
            st.caption("Không có dữ liệu kiểm định cho câu trả lời này.")

    with tab_audit:
        render_export_actions(resp)
        render_tier_5_audit(resp, show_header=False, expanded=True)


if __name__ == "__main__":
    main()
