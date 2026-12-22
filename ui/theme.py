"""FinRAG UI Theme, Design Tokens, and 5-Tier Component Renderers.

Presentation-only styling and HTML renderers for FinRAG's Financial Research Workbench:
- Explicit 5-tier mental model aligned with FinRAG's deterministic pipeline:
    Tầng 01: Phân giải ý định & Giả định (Intent Resolution)
    Tầng 02: Kết quả tài chính & Công thức thế số (Calculation & Substituted Formula Trace)
    Tầng 03: Kiểm định tính toàn vẹn 5 lớp (Layered Verification Audit)
    Tầng 04: Dẫn chứng & Chuỗi xuất xứ BCTC (Evidence Provenance Inspector)
    Tầng 05: Đối soát kỹ thuật & Hợp đồng dữ liệu (Audit Trail & Data Contract)
- CommonMark-safe HTML cleaning: prevents indented multiline templates from rendering as <pre><code>.
- Strict XSS defense: all dynamic strings (OCR labels, tickers, messages) are escaped with html.escape.
- WCAG AA/AAA compliant light-mode slate & navy color system (see DESIGN.md).
"""

import html
from typing import Any, Dict, List, Optional
import streamlit as st

from src.application.explorer import CorpusSummaryDTO
from src.application.models import (
    CalculationDTO,
    ErrorCategory,
    EvidenceDTO,
    FinRAGResponse,
    ResolutionDTO,
    ResponseStatus,
    VerificationCheckDTO,
    VerificationDTO,
    format_vi_number,
)

METRIC_DISPLAY_NAMES_VI: Dict[str, str] = {
    "net_revenue": "Doanh thu thuần",
    "net_income": "Lợi nhuận sau thuế",
    "total_assets": "Tổng tài sản",
    "equity": "Vốn chủ sở hữu",
    "net_margin": "Biên lợi nhuận ròng",
    "roa": "ROA (Tỷ suất sinh lời trên tổng tài sản)",
    "roe": "ROE (Tỷ suất sinh lời trên VCSH)",
    "revenue_growth": "Tăng trưởng doanh thu thuần",
}

RESOLUTION_STATUS_VI: Dict[str, str] = {
    "resolved": "RESOLVED · Đã phân giải",
    "unsupported": "UNSUPPORTED · Ngoài phạm vi",
    "ambiguous": "AMBIGUOUS · Chưa rõ ràng",
    "needs_clarification": "NEEDS_CLARIFICATION · Cần bổ sung",
}

SCOPE_DISPLAY_VI: Dict[str, str] = {
    "consolidated": "Báo cáo Hợp nhất",
    "separate": "Báo cáo Riêng",
    "aggregated": "Báo cáo Tổng hợp",
    "other": "Báo cáo đơn lẻ (không ghi riêng/hợp nhất)",
}


def _esc(val: Any) -> str:
    """Safely escape text for HTML embedding."""
    if val is None:
        return ""
    return html.escape(str(val))


def _clean_html(markup: str) -> str:
    """Strip leading indentation and empty lines so st.markdown never emits <pre><code>."""
    return "\n".join(line.strip() for line in markup.splitlines() if line.strip())


def _render_html(markup: str) -> None:
    """Render CommonMark-safe HTML through st.markdown."""
    st.markdown(_clean_html(markup), unsafe_allow_html=True)


def _localize_metric_name(metric: Optional[str]) -> str:
    """Map internal snake_case metric keys to Vietnamese display names."""
    if not metric:
        return "—"
    return METRIC_DISPLAY_NAMES_VI.get(metric, metric)


def _format_warning_item_vi(warning_text: str) -> str:
    """Provide a concise Vietnamese lead-in for common verification warning messages."""
    lower = warning_text.lower()
    escaped = _esc(warning_text)
    if "closing-balance" in lower or "closing balance" in lower or "denominator" in lower:
        return f"<strong>Quy ước mẫu số cuối kỳ:</strong> {escaped}"
    if "accounting_identity" in lower or "270" in lower and ("300" in lower or "400" in lower):
        return f"<strong>Chênh lệch cân đối kế toán:</strong> {escaped}"
    if "comparative" in lower or "reconcil" in lower or "restat" in lower:
        return f"<strong>Đối chiếu số liệu so sánh:</strong> {escaped}"
    if "unit" in lower or "inferred" in lower:
        return f"<strong>Đơn vị tính suy luận:</strong> {escaped}"
    return escaped


def get_finrag_css(dark_mode: bool = False, native_dark: bool = False) -> str:
    """Return custom CSS implementing the FinRAG Financial Research Workbench design system."""
    if dark_mode:
        theme_tokens = """
        --bg-base: #0B1120;
        --surface-card: #111827;
        --surface-subtle: #1E293B;
        --surface-muted: #334155;
        --surface-sidebar: #0F172A;

        --text-primary: #F1F5F9;
        --text-secondary: #CBD5E1;
        --text-muted: #A8B8CC;

        --border-subtle: #243247;
        --border-strong: #334155;

        --accent-navy: #1E3A8A;
        --accent-blue: #60A5FA;
        --accent-blue-subtle: #172554;
        --accent-blue-border: #1D4ED8;

        --btn-primary-bg: #2563EB;
        --btn-primary-hover: #3B82F6;
        --btn-bg: #111827;
        --btn-hover-bg: #1E293B;
        --btn-text: #E2E8F0;

        --seg-active-bg: #1E3A8A;
        --seg-active-text: #F8FAFC;
        --seg-active-border: #60A5FA;

        --code-bg: #1E293B;
        --code-text: #93C5FD;
        --json-bg: #0F172A;

        --verified-bg: #052E1F;
        --verified-text: #6EE7B7;
        --verified-border: #065F46;

        --warning-bg: #2C1A06;
        --warning-text: #FCD34D;
        --warning-border: #92400E;

        --rejected-bg: #2D0F14;
        --rejected-text: #FCA5A5;
        --rejected-border: #991B1B;

        --chip-pass-bg: #064E3B;
        --chip-pass-text: #A7F3D0;
        --chip-warn-bg: #451A03;
        --chip-warn-text: #FDE68A;
        --chip-fail-bg: #450A0A;
        --chip-fail-text: #FECACA;
        --chip-notrun-bg: #1E293B;
        --chip-notrun-text: #CBD5E1;

        --group-card-bg: rgba(15, 23, 42, 0.78);
        --group-card-border: rgba(148, 163, 184, 0.2);

        --showcase-bg: #172554;
        --showcase-border: #1E40AF;
        --showcase-text: #BFDBFE;

        --ocr-highlight-bg: #172554;
        --ocr-highlight-text: #F8FAFC;
        --ocr-highlight-border: #3B82F6;
        --ocr-highlight-accent: #60A5FA;
        """
    else:
        theme_tokens = """
        --bg-base: #F8FAFC;
        --surface-card: #FFFFFF;
        --surface-subtle: #F1F5F9;
        --surface-muted: #E2E8F0;
        --surface-sidebar: #FFFFFF;

        --text-primary: #0F172A;
        --text-secondary: #334155;
        --text-muted: #475569;

        --border-subtle: #E2E8F0;
        --border-strong: #CBD5E1;

        --accent-navy: #0F2744;
        --accent-blue: #1D4ED8;
        --accent-blue-subtle: #EFF6FF;
        --accent-blue-border: #BFDBFE;

        --btn-primary-bg: #0F2744;
        --btn-primary-hover: #1D4ED8;
        --btn-bg: #FFFFFF;
        --btn-hover-bg: #F8FAFC;
        --btn-text: #1E293B;

        --seg-active-bg: #0F2744;
        --seg-active-text: #FFFFFF;
        --seg-active-border: #0F2744;

        --code-bg: #F1F5F9;
        --code-text: #0F172A;
        --json-bg: #F8FAFC;

        --verified-bg: #ECFDF5;
        --verified-text: #065F46;
        --verified-border: #A7F3D0;

        --warning-bg: #FFFBEB;
        --warning-text: #78350F;
        --warning-border: #FDE68A;

        --rejected-bg: #FEF2F2;
        --rejected-text: #991B1B;
        --rejected-border: #FECDD3;

        --chip-pass-bg: #DCFCE7;
        --chip-pass-text: #166534;
        --chip-warn-bg: #FEF3C7;
        --chip-warn-text: #78350F;
        --chip-fail-bg: #FEE2E2;
        --chip-fail-text: #991B1B;
        --chip-notrun-bg: #F1F5F9;
        --chip-notrun-text: #475569;

        --group-card-bg: rgba(255, 255, 255, 0.92);
        --group-card-border: rgba(15, 23, 42, 0.09);

        --showcase-bg: #EFF6FF;
        --showcase-border: #BFDBFE;
        --showcase-text: #1E40AF;

        --ocr-highlight-bg: #EFF6FF;
        --ocr-highlight-text: #0F2744;
        --ocr-highlight-border: #93C5FD;
        --ocr-highlight-accent: #1D4ED8;
        """

    # Apply symmetric native-widget overrides so toggling Light <-> Dark works cleanly
    # regardless of whether the browser/OS started in Streamlit's [theme.light] or [theme.dark].
    widget_theme_overrides = """
    header[data-testid="stHeader"] {
        background-color: var(--bg-base) !important;
        color: var(--text-primary) !important;
    }
    .stApp h1, .stApp h2, .stApp h3, .stApp h4,
    .stApp p, .stApp label, .stApp li,
    section[data-testid="stSidebar"] h1,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3,
    section[data-testid="stSidebar"] h4,
    section[data-testid="stSidebar"] p,
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] span {
        color: var(--text-primary);
    }
    [data-testid="stCaptionContainer"] p,
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
        color: var(--text-muted) !important;
    }
    .stApp code {
        background-color: var(--code-bg) !important;
        color: var(--code-text) !important;
    }
    div[data-testid="stTextInput"] div[data-baseweb="input"],
    div[data-testid="stTextInput"] div[data-baseweb="input"] > div,
    div[data-testid="stTextInput"] div[data-baseweb="base-input"],
    div[data-testid="stTextInputRootElement"] {
        background-color: var(--surface-card) !important;
        border-color: var(--border-strong) !important;
    }
    div[data-testid="stTextInput"] input {
        background-color: var(--surface-card) !important;
        color: var(--text-primary) !important;
        -webkit-text-fill-color: var(--text-primary) !important;
        caret-color: var(--text-primary) !important;
    }
    [data-testid="stSelectbox"] [role="group"],
    [data-testid="stSelectbox"] [role="group"] > div,
    section[data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"],
    section[data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"] > div,
    [data-testid="stSelectbox"] [data-baseweb="select"],
    [data-testid="stSelectbox"] [data-baseweb="select"] div,
    div[data-baseweb="popover"] > div,
    ul[data-baseweb="menu"],
    [role="listbox"] {
        background-color: var(--surface-card) !important;
        color: var(--text-primary) !important;
        border-color: var(--border-strong) !important;
    }
    [data-testid="stSelectbox"] input[role="combobox"],
    section[data-testid="stSidebar"] [data-testid="stSelectbox"] input[role="combobox"],
    [data-testid="stSelectbox"] [data-baseweb="select"] input,
    [data-testid="stSelectbox"] [data-baseweb="select"] span {
        background-color: transparent !important;
        color: var(--text-primary) !important;
        -webkit-text-fill-color: var(--text-primary) !important;
        caret-color: var(--text-primary) !important;
    }
    [data-testid="stSelectbox"] [role="group"] button,
    [data-testid="stSelectbox"] [role="group"] svg,
    [data-testid="stSelectbox"] [data-baseweb="select"] svg {
        background-color: transparent !important;
        border: none !important;
        box-shadow: none !important;
        color: var(--text-secondary) !important;
        fill: var(--text-secondary) !important;
    }
    ul[data-baseweb="menu"] li,
    [role="listbox"] [role="option"] {
        color: var(--text-primary) !important;
    }
    ul[data-baseweb="menu"] li:hover,
    [role="listbox"] [role="option"]:hover,
    [role="listbox"] [role="option"][data-focused="true"] {
        background-color: var(--surface-subtle) !important;
    }
    div[data-testid="stSegmentedControl"] button,
    div[data-testid="stPills"] button,
    div[data-testid="stButtonGroup"] button {
        background-color: var(--surface-card) !important;
        color: var(--text-secondary) !important;
        border: 1px solid var(--border-strong) !important;
    }
    div[data-testid="stSegmentedControl"] button:hover,
    div[data-testid="stPills"] button:hover,
    div[data-testid="stButtonGroup"] button:hover {
        background-color: var(--surface-subtle) !important;
        color: var(--accent-blue) !important;
        border-color: var(--accent-blue) !important;
    }
    div.stFormSubmitButton > button[kind="primary"] p,
    div.stButton > button[kind="primary"] p {
        color: #FFFFFF !important;
    }
    div.stButton > button p,
    div[data-testid="stDownloadButton"] > button p {
        color: inherit !important;
    }
    div[data-testid="stSegmentedControl"] button p,
    div[data-testid="stPills"] button p,
    div[data-testid="stButtonGroup"] button p {
        color: inherit !important;
    }
    [role="radiogroup"] [role="radio"][aria-checked="true"],
    div[data-testid="stButtonGroup"] [aria-checked="true"],
    button[data-testid="stBaseButton-segmented_controlActive"],
    button[data-testid="stBaseButton-pillsActive"],
    div[data-testid="stSegmentedControl"] button[aria-pressed="true"],
    div[data-testid="stSegmentedControl"] button[aria-checked="true"],
    div[data-testid="stSegmentedControl"] button[kind*="Active"],
    div[data-testid="stPills"] button[aria-pressed="true"],
    div[data-testid="stPills"] button[kind*="Active"],
    div[data-testid="stButtonGroup"] button[aria-pressed="true"],
    div[data-testid="stButtonGroup"] button[kind*="Active"] {
        background-color: var(--seg-active-bg) !important;
        color: var(--seg-active-text) !important;
        border-color: var(--seg-active-border) !important;
        font-weight: 600 !important;
    }
    [role="radiogroup"] [role="radio"][aria-checked="true"] *,
    div[data-testid="stButtonGroup"] [aria-checked="true"] *,
    button[data-testid="stBaseButton-segmented_controlActive"] p,
    button[data-testid="stBaseButton-pillsActive"] p,
    div[data-testid="stSegmentedControl"] button[kind*="Active"] p,
    div[data-testid="stSegmentedControl"] button[aria-pressed="true"] p,
    div[data-testid="stButtonGroup"] button[kind*="Active"] p,
    div[data-testid="stButtonGroup"] button[aria-pressed="true"] p {
        color: var(--seg-active-text) !important;
    }
    div[data-testid="stExpander"] details,
    div[data-testid="stExpander"] summary,
    div[data-testid="stExpanderDetails"] {
        background-color: var(--surface-card) !important;
        color: var(--text-primary) !important;
    }
    div[data-testid="stExpander"] summary:hover {
        background-color: var(--surface-subtle) !important;
    }
    div[data-testid="stExpander"] summary,
    div[data-testid="stExpander"] summary span,
    div[data-testid="stExpander"] summary p,
    div[data-testid="stExpander"] summary svg {
        color: var(--text-primary) !important;
        fill: var(--text-primary) !important;
    }
    div[data-testid="stDownloadButton"] > button {
        background-color: var(--btn-bg) !important;
        color: var(--btn-text) !important;
        border: 1px solid var(--border-strong) !important;
    }
    div[data-testid="stDownloadButton"] > button:hover {
        background-color: var(--btn-hover-bg) !important;
        color: var(--accent-blue) !important;
        border-color: var(--accent-blue) !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--border-subtle) !important;
        background-color: var(--surface-card) !important;
    }
    div[data-testid="stAlert"] {
        background-color: var(--surface-card) !important;
        border-color: var(--border-strong) !important;
    }
    """
    if dark_mode != native_dark:
        widget_theme_overrides += """
        div[data-testid="stDataFrame"],
        div[data-testid="stJson"] {
            filter: invert(0.91) hue-rotate(180deg);
            border-radius: 6px;
            overflow: hidden;
        }
        """
    else:
        widget_theme_overrides += """
        div[data-testid="stJson"] {
            border-radius: 6px;
            padding: 0.35rem;
        }
        """
    dark_overrides = widget_theme_overrides

    return _clean_html(f"""
    <style>
    :root {{
        {theme_tokens}
        --font-mono: 'SF Mono', 'Segoe UI Mono', 'Roboto Mono', 'Cascadia Code', Menlo, Consolas, monospace;
        --font-sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    }}

    .stApp {{
        background-color: var(--bg-base) !important;
        font-family: var(--font-sans) !important;
        color: var(--text-primary) !important;
    }}

    .block-container {{
        max-width: 1260px !important;
        padding-top: 2.15rem !important;
        padding-bottom: 3.5rem !important;
        padding-left: 2rem !important;
        padding-right: 2rem !important;
    }}

    /* Sidebar polish */
    section[data-testid="stSidebar"] {{
        background-color: var(--surface-sidebar) !important;
        border-right: 1px solid var(--border-subtle) !important;
    }}
    section[data-testid="stSidebar"] .block-container {{
        padding-top: 1.5rem !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }}

    /* Buttons */
    div.stButton > button,
    div.stButton > button:focus,
    div.stButton > button:active {{
        background-color: var(--btn-bg) !important;
        color: var(--btn-text) !important;
        border: 1px solid var(--border-strong) !important;
        border-radius: 6px !important;
        padding: 0.42rem 0.72rem !important;
        font-size: 0.8125rem !important;
        font-weight: 500 !important;
        text-align: left !important;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;
        line-height: 1.3 !important;
    }}
    div.stButton > button:hover {{
        background-color: var(--btn-hover-bg) !important;
        color: var(--accent-blue) !important;
        border-color: var(--accent-blue) !important;
    }}
    div.stFormSubmitButton > button[kind="primary"],
    div.stButton > button[kind="primary"] {{
        background-color: var(--btn-primary-bg) !important;
        color: #FFFFFF !important;
        border: 1px solid var(--btn-primary-bg) !important;
        font-size: 0.875rem !important;
        font-weight: 600 !important;
        letter-spacing: 0.01em !important;
        padding: 0.56rem 1rem !important;
        border-radius: 6px !important;
        text-align: center !important;
    }}
    div.stFormSubmitButton > button[kind="primary"]:hover,
    div.stButton > button[kind="primary"]:hover {{
        background-color: var(--btn-primary-hover) !important;
        border-color: var(--btn-primary-hover) !important;
        color: #FFFFFF !important;
    }}

    /* Text input */
    div[data-baseweb="input"],
    div[data-baseweb="input"] > div,
    div[data-baseweb="base-input"] {{
        background-color: var(--surface-card) !important;
        border: 1px solid var(--border-strong) !important;
        border-radius: 6px !important;
    }}
    div[data-baseweb="input"] input {{
        background-color: var(--surface-card) !important;
        color: var(--text-primary) !important;
        font-size: 0.9375rem !important;
        padding: 0.56rem 0.85rem !important;
    }}
    div[data-baseweb="input"] input::placeholder {{
        color: var(--text-muted) !important;
    }}
    div[data-baseweb="input"]:focus-within {{
        border-color: var(--accent-blue) !important;
        box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2) !important;
    }}

    /* Tabs */
    button[data-baseweb="tab"] {{
        font-size: 0.875rem !important;
        font-weight: 600 !important;
        color: var(--text-secondary) !important;
        padding: 0.55rem 0.95rem !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: var(--accent-blue) !important;
    }}

    /* Expanders */
    div[data-testid="stExpander"] {{
        background-color: var(--surface-card) !important;
        border: 1px solid var(--border-subtle) !important;
        border-radius: 6px !important;
        box-shadow: none !important;
        margin-top: 0.4rem !important;
    }}

    /* HEADER */
    .finrag-header {{
        border-bottom: 1px solid var(--border-subtle);
        padding-bottom: 0.85rem;
        margin-bottom: 1rem;
    }}
    .finrag-header-top {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.6rem;
    }}
    .finrag-header-title {{
        font-size: 1.5rem;
        font-weight: 700;
        letter-spacing: -0.03em;
        color: var(--text-primary);
        display: flex;
        align-items: center;
        gap: 0.55rem;
    }}
    .finrag-header-badge {{
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        padding: 0.18rem 0.5rem;
        background-color: var(--accent-navy);
        color: #FFFFFF;
        border-radius: 4px;
    }}
    .finrag-header-pills {{
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.4rem;
    }}
    .finrag-header-pill {{
        font-family: var(--font-mono);
        font-size: 0.75rem;
        font-weight: 500;
        padding: 0.2rem 0.55rem;
        background: var(--surface-card);
        color: var(--text-secondary);
        border: 1px solid var(--border-strong);
        border-radius: 4px;
    }}
    .finrag-header-pill.accent {{
        background: var(--accent-blue-subtle);
        color: var(--accent-blue);
        border-color: var(--accent-blue-border);
    }}
    .finrag-header-subtitle {{
        font-size: 0.84rem;
        color: var(--text-secondary);
        margin-top: 0.3rem;
        line-height: 1.45;
    }}

    /* TIER HEADERS */
    .finrag-tier-header {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.4rem;
        margin: 0.9rem 0 0.55rem 0;
        padding-bottom: 0.35rem;
        border-bottom: 1px solid var(--border-subtle);
    }}
    .finrag-tier-title-wrap {{
        display: flex;
        align-items: center;
        gap: 0.45rem;
    }}
    .finrag-tier-num {{
        font-family: var(--font-mono);
        font-size: 0.75rem;
        font-weight: 700;
        color: var(--accent-blue);
        background: var(--accent-blue-subtle);
        border: 1px solid var(--accent-blue-border);
        padding: 0.12rem 0.42rem;
        border-radius: 4px;
    }}
    .finrag-tier-title {{
        font-size: 0.8125rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: var(--text-primary);
    }}
    .finrag-tier-meta {{
        font-size: 0.75rem;
        font-family: var(--font-mono);
        color: var(--text-muted);
    }}

    /* TẦNG 1: Compact Resolution Strip */
    .finrag-tier1-card {{
        background: var(--surface-card);
        border: 1px solid var(--border-subtle);
        border-left: 4px solid var(--accent-blue);
        border-radius: 6px;
        padding: 0.75rem 1rem;
        margin-bottom: 0.75rem;
    }}
    .finrag-res-grid {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
        gap: 0.6rem;
    }}
    .finrag-res-item {{
        background: var(--surface-subtle);
        border: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 0.4rem 0.65rem;
    }}
    .finrag-res-item-label {{
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.03em;
        color: var(--text-muted);
        margin-bottom: 0.1rem;
    }}
    .finrag-res-item-value {{
        font-size: 0.84rem;
        font-weight: 700;
        color: var(--text-primary);
    }}
    .finrag-assumption-callout {{
        background: var(--bg-base);
        border: 1px dashed var(--border-strong);
        border-radius: 4px;
        padding: 0.45rem 0.7rem;
        margin-top: 0.6rem;
        font-size: 0.8125rem;
        color: var(--text-secondary);
        display: flex;
        align-items: flex-start;
        gap: 0.45rem;
        line-height: 1.45;
    }}

    /* TẦNG 2: Calculation Hero */
    .finrag-tier2-card {{
        background: var(--surface-card);
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 1.25rem 1.4rem;
        margin-bottom: 0.75rem;
    }}
    .finrag-metric-top-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin-bottom: 0.4rem;
    }}
    .finrag-metric-badge-title {{
        font-size: 0.84rem;
        font-weight: 700;
        color: var(--text-secondary);
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    .finrag-selection-pill {{
        display: inline-block;
        background: var(--accent-blue-subtle);
        color: var(--accent-blue);
        border: 1px solid var(--accent-blue-border);
        border-radius: 4px;
        padding: 0.2rem 0.55rem;
        font-size: 0.8125rem;
        font-weight: 600;
        margin: 0.15rem 0 0.35rem 0;
    }}
    .finrag-primary-figure {{
        font-family: var(--font-mono);
        font-size: 2.85rem;
        font-weight: 700;
        color: var(--text-primary);
        letter-spacing: -0.035em;
        font-variant-numeric: tabular-nums;
        line-height: 1.1;
        margin: 0.2rem 0;
    }}
    .finrag-raw-value {{
        font-family: var(--font-mono);
        font-size: 0.84rem;
        color: var(--text-muted);
        font-variant-numeric: tabular-nums;
        margin-bottom: 0.9rem;
        user-select: all;
    }}
    .finrag-trace-box {{
        background: var(--surface-subtle);
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 0.75rem 0.95rem;
    }}
    .finrag-trace-heading {{
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: var(--text-muted);
        margin-bottom: 0.35rem;
    }}
    .finrag-trace-formula {{
        font-family: var(--font-mono);
        font-size: 0.84rem;
        font-weight: 600;
        color: var(--text-primary);
        line-height: 1.55;
        font-variant-numeric: tabular-nums;
        word-break: break-word;
    }}
    .finrag-trace-dsl {{
        font-family: var(--font-mono);
        font-size: 0.75rem;
        color: var(--text-muted);
        margin-top: 0.35rem;
        word-break: break-word;
    }}
    .finrag-methodology-note {{
        font-size: 0.78rem;
        color: var(--text-secondary);
        margin-top: 0.4rem;
        line-height: 1.4;
    }}

    /* TẦNG 3: Verification Audit */
    .finrag-tier3-banner {{
        border-radius: 6px;
        padding: 1.1rem 1.25rem;
        margin-bottom: 0.75rem;
        border: 1px solid;
    }}
    .finrag-tier3-banner.verified {{
        background-color: var(--verified-bg);
        border-color: var(--verified-border);
        color: var(--verified-text);
    }}
    .finrag-tier3-banner.warning {{
        background-color: var(--warning-bg);
        border-color: var(--warning-border);
        color: var(--warning-text);
    }}
    .finrag-tier3-banner.rejected {{
        background-color: var(--rejected-bg);
        border-color: var(--rejected-border);
        color: var(--rejected-text);
    }}
    .finrag-tier3-title {{
        font-size: 0.9375rem;
        font-weight: 700;
        display: flex;
        align-items: center;
        gap: 0.45rem;
        margin-bottom: 0.3rem;
        line-height: 1.35;
    }}
    .finrag-tier3-desc {{
        font-size: 0.84rem;
        line-height: 1.45;
    }}
    .finrag-warning-list {{
        margin: 0.55rem 0 0 0;
        padding-left: 1.15rem;
        font-size: 0.8rem;
        line-height: 1.45;
    }}
    .finrag-warning-list li {{
        margin-bottom: 0.25rem;
    }}
    .finrag-check-grid-5 {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
        gap: 0.5rem;
        margin-top: 0.85rem;
    }}
    .finrag-check-grid-5 .finrag-group-card:last-child:nth-child(odd) {{
        grid-column: 1 / -1;
    }}
    .finrag-group-card {{
        background: var(--group-card-bg);
        border: 1px solid var(--group-card-border);
        border-radius: 4px;
        padding: 0.5rem 0.65rem;
    }}
    .finrag-group-head {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.35rem;
        font-size: 0.75rem;
        font-weight: 700;
        color: var(--text-primary);
        margin-bottom: 0.2rem;
    }}
    .finrag-group-sub {{
        font-size: 0.75rem;
        color: var(--text-muted);
        line-height: 1.35;
    }}
    .finrag-status-chip {{
        font-family: var(--font-mono);
        font-size: 0.75rem;
        font-weight: 700;
        padding: 0.1rem 0.38rem;
        border-radius: 3px;
        white-space: nowrap;
    }}
    .finrag-status-chip.pass {{ background: var(--chip-pass-bg); color: var(--chip-pass-text); }}
    .finrag-status-chip.warning {{ background: var(--chip-warn-bg); color: var(--chip-warn-text); }}
    .finrag-status-chip.fail {{ background: var(--chip-fail-bg); color: var(--chip-fail-text); }}
    .finrag-status-chip.not_run {{ background: var(--chip-notrun-bg); color: var(--chip-notrun-text); }}

    /* TẦNG 4: Evidence Provenance */
    .finrag-tier4-card {{
        background: var(--surface-card);
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.5rem;
    }}
    .finrag-ev-top {{
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 1rem;
        margin-bottom: 0.55rem;
    }}
    .finrag-ev-label {{
        font-size: 0.9375rem;
        font-weight: 700;
        color: var(--text-primary);
        line-height: 1.4;
    }}
    .finrag-ev-val-block {{
        text-align: right;
        flex-shrink: 0;
    }}
    .finrag-ev-value {{
        font-family: var(--font-mono);
        font-size: 1.08rem;
        font-weight: 700;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }}
    .finrag-ev-exact {{
        font-family: var(--font-mono);
        font-size: 0.78rem;
        color: var(--text-muted);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }}
    .finrag-ev-coords-grid {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
        gap: 0.45rem 0.75rem;
        background: var(--surface-subtle);
        border: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 0.5rem 0.75rem;
        margin: 0.45rem 0;
        font-size: 0.78rem;
        color: var(--text-secondary);
    }}
    .finrag-ev-table-bar {{
        font-family: var(--font-mono);
        font-size: 0.76rem;
        color: var(--text-secondary);
        background: var(--bg-base);
        border: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 0.35rem 0.65rem;
        margin-top: 0.35rem;
        word-break: break-word;
    }}
    .finrag-ev-cite-bar {{
        font-family: var(--font-mono);
        font-size: 0.75rem;
        color: var(--text-muted);
        margin-top: 0.4rem;
        word-break: break-all;
    }}
    .finrag-tag-comp {{
        display: inline-block;
        font-size: 0.75rem;
        font-weight: 600;
        background: var(--accent-blue-subtle);
        color: var(--accent-blue);
        border: 1px solid var(--accent-blue-border);
        border-radius: 3px;
        padding: 0.08rem 0.42rem;
        margin-left: 0.35rem;
        vertical-align: middle;
    }}
    .finrag-tag-official {{
        display: inline-block;
        font-size: 0.75rem;
        font-weight: 600;
        background: var(--surface-subtle);
        color: var(--text-secondary);
        border: 1px solid var(--border-strong);
        border-radius: 3px;
        padding: 0.08rem 0.42rem;
        margin-left: 0.35rem;
        vertical-align: middle;
    }}

    /* OCR Source Table Preview */
    .finrag-ocr-table-wrap {{
        max-height: 360px;
        overflow: auto;
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        background: var(--surface-card);
    }}
    .finrag-ocr-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.78rem;
        font-variant-numeric: tabular-nums;
    }}
    .finrag-ocr-table th,
    .finrag-ocr-table td {{
        padding: 0.38rem 0.55rem;
        border-bottom: 1px solid var(--border-subtle);
        border-right: 1px solid var(--surface-subtle);
        text-align: left;
        vertical-align: top;
        color: var(--text-primary);
    }}
    .finrag-ocr-table th {{
        background: var(--surface-subtle);
        font-weight: 700;
        position: sticky;
        top: 0;
        z-index: 1;
    }}
    .finrag-ocr-table tr.finrag-ocr-highlight td {{
        background: var(--ocr-highlight-bg);
        font-weight: 700;
        color: var(--ocr-highlight-text);
        border-top: 1px solid var(--ocr-highlight-border);
        border-bottom: 1px solid var(--ocr-highlight-border);
    }}
    .finrag-ocr-table tr.finrag-ocr-highlight td:first-child {{
        border-left: 4px solid var(--ocr-highlight-accent);
    }}
    .finrag-ocr-row-idx {{
        font-family: var(--font-mono);
        color: var(--text-muted);
        white-space: nowrap;
        width: 2.5rem;
    }}

    /* Refusal / Diagnostic Banner */
    .finrag-refusal-card {{
        background-color: var(--surface-card);
        border-left: 4px solid var(--accent-blue);
        border-top: 1px solid var(--border-subtle);
        border-right: 1px solid var(--border-subtle);
        border-bottom: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 1.15rem 1.35rem;
        margin-top: 0.75rem;
        margin-bottom: 0.75rem;
    }}
    .finrag-refusal-card.amber {{ border-left-color: var(--warning-text); }}
    .finrag-refusal-card.red {{ border-left-color: var(--rejected-text); }}
    .finrag-refusal-title {{
        font-size: 0.9375rem;
        font-weight: 700;
        color: var(--text-primary);
        margin-bottom: 0.35rem;
        display: flex;
        align-items: center;
        gap: 0.45rem;
    }}
    .finrag-refusal-reason {{
        font-size: 0.875rem;
        color: var(--text-secondary);
        line-height: 1.5;
        margin-bottom: 0.5rem;
    }}
    .finrag-refusal-guidance {{
        font-size: 0.8125rem;
        color: var(--text-secondary);
        background: var(--surface-subtle);
        border: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 0.5rem 0.75rem;
        line-height: 1.45;
    }}

    /* Showcase Banner */
    .finrag-showcase-banner {{
        background: var(--showcase-bg);
        border: 1px solid var(--showcase-border);
        border-radius: 6px;
        padding: 0.5rem 0.85rem;
        margin-bottom: 0.65rem;
        font-size: 0.8125rem;
        color: var(--showcase-text);
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.4rem;
    }}

    /* Sidebar status cards */
    .finrag-sb-stat-grid {{
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0.45rem;
        margin-bottom: 0.65rem;
    }}
    .finrag-sb-stat {{
        background: var(--surface-subtle);
        border: 1px solid var(--border-subtle);
        border-radius: 5px;
        padding: 0.45rem 0.55rem;
    }}
    .finrag-sb-stat-num {{
        font-family: var(--font-mono);
        font-size: 1rem;
        font-weight: 700;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
    }}
    .finrag-sb-stat-lbl {{
        font-size: 0.75rem;
        color: var(--text-muted);
    }}
    {dark_overrides}
    </style>
    """)


def render_header(summary: Optional[CorpusSummaryDTO] = None):
    """Render compact financial research terminal header with live system scope status."""
    pills = ['<div class="finrag-header-pill">Deterministic Engine · 0 Token Arithmetic</div>']
    if summary is not None and summary.total_ticker_count > 0:
        year_span = (
            f"{summary.year_min}–{summary.year_max}"
            if summary.year_min and summary.year_max
            else "N/A"
        )
        pills.append(
            f'<div class="finrag-header-pill">'
            f'{summary.corporate_ticker_count} DN + {summary.bank_ticker_count} NH · '
            f'{format_vi_number(summary.total_fact_count, 0)} dữ kiện ({_esc(year_span)})'
            f'</div>'
        )
        layer3_txt = (
            f"Lớp 3 LLM: Thử nghiệm ({_esc(summary.layer3_model)})"
            if summary.layer3_enabled and summary.layer3_model
            else ("Lớp 3 LLM: Thử nghiệm" if summary.layer3_enabled else "Lớp 3 LLM: Tắt")
        )
        pill_cls = "finrag-header-pill accent" if summary.layer3_enabled else "finrag-header-pill"
        pills.append(f'<div class="{pill_cls}">{layer3_txt}</div>')

    pills_html = "".join(pills)
    html_code = f"""
    <div class="finrag-header">
        <div class="finrag-header-top">
            <div class="finrag-header-title">
                FinRAG
                <span class="finrag-header-badge">Financial Research</span>
            </div>
            <div class="finrag-header-pills">{pills_html}</div>
        </div>
        <div class="finrag-header-subtitle">
            Trợ lý tra cứu &amp; kiểm định số liệu báo cáo tài chính doanh nghiệp Việt Nam — tính toán tất định, trích lục đến từng ô bảng nguồn OCR và kiểm tra nhất quán 5 lớp.
        </div>
    </div>
    """
    _render_html(html_code)


def render_showcase_banner(query: str):
    """Render a compact notification when showing the default showcase analysis."""
    html_code = f"""
    <div class="finrag-showcase-banner">
        <div><strong>Kết quả mẫu mặc định:</strong> &ldquo;{_esc(query)}&rdquo;</div>
        <span>Chọn mẫu truy vấn khác hoặc nhập câu hỏi mới ở thanh trên</span>
    </div>
    """
    _render_html(html_code)


# ==============================================================================
# TẦNG 01: PHÂN GIẢI Ý ĐỊNH & THỰC THỂ (INTENT RESOLUTION & ASSUMPTIONS)
# ==============================================================================
def render_tier_1_resolution(
    resolution: Optional[ResolutionDTO],
    ticker: Optional[str] = None,
    fiscal_year: Optional[int] = None,
    years: Optional[List[int]] = None,
    statement_scope: Optional[str] = None,
    *,
    show_header: bool = True,
):
    """Render Tier 1: Intent resolution and applied assumptions."""
    raw_status = (resolution.status if resolution and resolution.status else "resolved").lower()
    is_resolved = raw_status == "resolved"

    tk_val = ticker or (resolution.ticker if resolution else None)
    if not tk_val and resolution and resolution.entities:
        tk_val = ", ".join(resolution.entities)
    tk = _esc(tk_val) if tk_val else "—"

    if fiscal_year:
        period_str = f"Năm {fiscal_year}"
    elif years:
        period_str = f"Giai đoạn {' – '.join(map(str, years))}"
    else:
        period_str = "—" if not is_resolved else "Kỳ không xác định"

    effective_scope = statement_scope or (
        resolution.statement_scope if resolution and is_resolved else None
    )
    if raw_status == "unsupported" or (not is_resolved and statement_scope is None):
        scope_name = "—"
    else:
        scope_name = SCOPE_DISPLAY_VI.get(effective_scope or "", "—")

    raw_metric = resolution.metric if resolution and resolution.metric else None
    metric_str = _esc(_localize_metric_name(raw_metric)) if raw_metric else "—"
    status_str = _esc(RESOLUTION_STATUS_VI.get(raw_status, raw_status.upper()))

    assumptions_html = ""
    if resolution and resolution.assumptions:
        notes = " · ".join(_esc(a) for a in resolution.assumptions)
        assumptions_html = (
            '<div class="finrag-assumption-callout">'
            f'<div><strong>Giả định áp dụng:</strong> {notes}</div>'
            "</div>"
        )

    header_html = ""
    if show_header:
        header_html = f"""
        <div class="finrag-tier-header">
            <div class="finrag-tier-title-wrap">
                <span class="finrag-tier-num">TẦNG 01</span>
                <span class="finrag-tier-title">Phân giải ý định &amp; Giả định nghiệp vụ</span>
            </div>
            <div class="finrag-tier-meta">Trạng thái: <strong>{status_str}</strong></div>
        </div>
        """

    html_code = f"""
    {header_html}
    <div class="finrag-tier1-card">
        <div class="finrag-res-grid">
            <div class="finrag-res-item">
                <div class="finrag-res-item-label">Mã Chứng Khoán</div>
                <div class="finrag-res-item-value">{tk}</div>
            </div>
            <div class="finrag-res-item">
                <div class="finrag-res-item-label">Niên độ tài chính</div>
                <div class="finrag-res-item-value">{_esc(period_str)}</div>
            </div>
            <div class="finrag-res-item">
                <div class="finrag-res-item-label">Phạm vi báo cáo</div>
                <div class="finrag-res-item-value">{_esc(scope_name)}</div>
            </div>
            <div class="finrag-res-item">
                <div class="finrag-res-item-label">Chỉ tiêu chuẩn hóa</div>
                <div class="finrag-res-item-value">{metric_str}</div>
            </div>
        </div>
        {assumptions_html}
    </div>
    """
    _render_html(html_code)


def planner_label_html(resp: FinRAGResponse) -> str:
    """HTML note that tells the user an LLM chose the program (layer 3), or tried to; '' otherwise."""
    planner = resp.planner
    if planner is None or planner.layer != "llm":
        return ""
    model = f" · mô hình {_esc(planner.model)}" if planner.model else ""
    if planner.outcome == "program" and resp.calculation is None and resp.status == ResponseStatus.REJECTED:
        title = f"Lớp 3 · Chương trình do LLM planner chọn bị từ chối (thử nghiệm){model}"
        body = (
            "Chương trình không khớp với câu hỏi ở ít nhất một kiểm tra (xem Tầng 03), nên hệ thống "
            "không chạy chương trình và không đưa ra con số."
        )
    elif planner.outcome == "program":
        title = f"Lớp 3 · Chương trình do LLM planner chọn (thử nghiệm){model}"
        body = (
            "LLM chỉ chọn chỉ tiêu, công ty, kỳ và phép toán. Mọi con số do mã tất định tính từ dữ kiện "
            "trong báo cáo; các kiểm tra ở Tầng 03 so chương trình này với câu hỏi."
        )
    elif planner.outcome in ("refused", "invalid"):
        title = f"Lớp 3 · LLM planner đã được hỏi{model}"
        body = "LLM không đưa ra chương trình hợp lệ, nên hệ thống giữ lời từ chối ở trên."
    elif planner.outcome == "unavailable":
        title = "Lớp 3 · LLM planner không trả lời được"
        body = "Không có câu trả lời nào được tạo thay cho LLM."
    else:
        return ""
    return _clean_html(f"""
    <div class="finrag-assumption-callout">
        <div><strong>{title}</strong><br>{body}</div>
    </div>
    """)


def render_planner_label(resp: FinRAGResponse):
    """Label answers whose program an LLM chose (plan step P3.4)."""
    html_code = planner_label_html(resp)
    if html_code:
        _render_html(html_code)


# ==============================================================================
# TẦNG 02: KẾT QUẢ TÀI CHÍNH & CÔNG THỨC THẾ SỐ (CALCULATION & FORMULA TRACE)
# ==============================================================================
def render_tier_2_calculation(
    calc: CalculationDTO,
    ticker: str,
    fiscal_year: Optional[int] = None,
    years: Optional[List[int]] = None,
    statement_scope: str = "consolidated",
    evidence: Optional[List[EvidenceDTO]] = None,
    *,
    show_header: bool = True,
):
    """Render Tier 2: Hero calculation result with substituted formula trace."""
    period_str = (
        f"Năm {fiscal_year}"
        if fiscal_year
        else (f"Giai đoạn {' – '.join(map(str, years))}" if years else "Đa kỳ")
    )
    scope_str = SCOPE_DISPLAY_VI.get(statement_scope, "Hợp nhất")

    sub_formula_str = _build_substituted_formula(calc, evidence or [])

    dsl_html = ""
    if calc.operation == "program" and calc.formula:
        dsl_html = f'<div class="finrag-trace-dsl">Chương trình thực thi: <code>{_esc(calc.formula)}</code></div>'

    methodology_html = ""
    if calc.methodology:
        methodology_html = (
            f'<div class="finrag-methodology-note">'
            f'<em>Phương pháp luận:</em> {_esc(calc.methodology)}'
            f"</div>"
        )

    header_html = ""
    if show_header:
        header_html = f"""
        <div class="finrag-tier-header">
            <div class="finrag-tier-title-wrap">
                <span class="finrag-tier-num">TẦNG 02</span>
                <span class="finrag-tier-title">Kết quả tính toán tất định &amp; Công thức thế số</span>
            </div>
            <div class="finrag-tier-meta">Phép toán: <code>{_esc(calc.operation)}</code></div>
        </div>
        """

    html_code = f"""
    {header_html}
    <div class="finrag-tier2-card">
        <div class="finrag-metric-top-bar">
            <span class="finrag-metric-badge-title">{_esc(calc.display_name)} · {_esc(ticker)} ({_esc(period_str)})</span>
            <span class="finrag-status-chip pass">{_esc(scope_str)}</span>
        </div>
        {_selection_html(calc)}
        <div class="finrag-primary-figure">{_esc(calc.formatted_value)}</div>
        <div class="finrag-raw-value">Giá trị đầy đủ: {_esc(calc.raw_value_display)}</div>
        <div class="finrag-trace-box">
            <div class="finrag-trace-heading">Diễn giải công thức &amp; Số liệu thế tính toán</div>
            <div class="finrag-trace-formula">{sub_formula_str}</div>
            {dsl_html}
            {methodology_html}
        </div>
    </div>
    """
    _render_html(html_code)


def _selection_html(calc: CalculationDTO) -> str:
    """The year or company a 'which one' question picked; the figure below is its value."""
    if not calc.answer_label:
        return ""
    return (
        f'<div class="finrag-selection-pill">'
        f'Kết quả lựa chọn: <strong>{_esc(calc.answer_label)}</strong>'
        f"</div>"
    )


def _build_substituted_formula(calc: CalculationDTO, evidence: List[EvidenceDTO]) -> str:
    """Format an explicit formula breakdown substituting actual evidence values."""
    op = calc.operation
    if op == "identity":
        if evidence:
            ev = evidence[0]
            code = f" [Mã số {ev.line_code}]" if ev.line_code else ""
            return (
                f"{_esc(calc.display_name)} = {_esc(ev.original_label)}{_esc(code)} = "
                f"<strong>{_esc(calc.formatted_value)}</strong>"
            )
        return f"{_esc(calc.display_name)} = <strong>{_esc(calc.formatted_value)}</strong>"

    if op == "ratio" and len(evidence) >= 2:
        ev_num = evidence[0]
        ev_den = evidence[1]
        return (
            f"{_esc(calc.display_name)} = "
            f"{_esc(ev_num.original_label)} ({_esc(ev_num.formatted_value)}) &divide; "
            f"{_esc(ev_den.original_label)} ({_esc(ev_den.formatted_value)}) = "
            f"<strong>{_esc(calc.formatted_value)}</strong>"
        )

    if op in {"yoy_growth", "percentage_change"} and len(evidence) == 2:
        ev_prior, ev_curr = sorted(evidence, key=lambda fact: fact.fiscal_year)
        if ev_curr.fiscal_year > ev_prior.fiscal_year:
            prior_value = _esc(ev_prior.formatted_value)
            divisor = f"|{prior_value}|" if ev_prior.value < 0 else prior_value
            return (
                f"{_esc(calc.display_name)} = "
                f"({_esc(ev_curr.formatted_value)} [{ev_curr.fiscal_year}] &minus; "
                f"{prior_value} [{ev_prior.fiscal_year}]) &divide; "
                f"{divisor} = <strong>{_esc(calc.formatted_value)}</strong>"
            )

    if op == "program" and evidence:
        if len(evidence) == 1:
            ev = evidence[0]
            code = f" [Mã số {ev.line_code}]" if ev.line_code else ""
            return (
                f"Tra cứu trực tiếp: {_esc(ev.original_label)}{_esc(code)} "
                f"({ev.ticker} · {ev.fiscal_year}) = <strong>{_esc(calc.formatted_value)}</strong>"
            )
        parts = [
            f"{_esc(ev.ticker)} [{ev.fiscal_year}]: {_esc(ev.formatted_value)}"
            for ev in evidence
        ]
        joined = " · ".join(parts)
        return (
            f"{_esc(calc.display_name)} từ {len(evidence)} dữ kiện ({joined}) "
            f"&rarr; <strong>{_esc(calc.formatted_value)}</strong>"
        )

    return f"{_esc(calc.formula)} = <strong>{_esc(calc.formatted_value)}</strong>"


# ==============================================================================
# TẦNG 03: KIỂM ĐỊNH TÍNH TOÀN VẸN 5 LỚP (LAYERED VERIFICATION AUDIT)
# ==============================================================================
def render_tier_3_verification(verif: VerificationDTO, *, show_header: bool = True):
    """Render Tier 3: 5-category grouped verification audit."""
    status_lower = verif.status.lower()

    if verif.status == "VERIFIED":
        icon = "✓"
        title = "ĐÃ KIỂM ĐỊNH TÍNH TOÀN VẸN & NHẤT QUÁN (VERIFIED)"
        desc = (
            "Các kiểm tra đã chạy về tính toán số học, công thức kế toán, niên độ tài chính, "
            "phạm vi báo cáo và chuỗi xuất xứ đều đạt."
        )
    elif verif.status == "WARNING":
        icon = "⚠"
        title = "ĐÃ KIỂM ĐỊNH CÓ LƯU Ý PHƯƠNG PHÁP LUẬN (WARNING)"
        desc = (
            "Không có kiểm tra quan trọng nào thất bại, nhưng có lưu ý về dữ liệu hoặc "
            "phương pháp luận kế toán cần xem xét bên dưới."
        )
    else:
        icon = "✕"
        title = "TỪ CHỐI KIỂM ĐỊNH (REJECTED)"
        desc = (
            "Hệ thống phát hiện mâu thuẫn hoặc không thỏa mãn tính nhất quán: "
            + "; ".join(_esc(e) for e in verif.errors)
        )

    warnings_html = ""
    if verif.warnings:
        items_html = "".join(
            f"<li>{_format_warning_item_vi(w)}</li>" for w in verif.warnings
        )
        warnings_html = f'<ul class="finrag-warning-list">{items_html}</ul>'

    groups = _group_verification_checks(verif.checks)
    groups_html = _render_check_groups_html(groups)

    pass_total = sum(1 for c in verif.checks if c.status == "PASS")
    run_total = sum(1 for c in verif.checks if c.status != "NOT_RUN")

    header_html = ""
    if show_header:
        header_html = f"""
        <div class="finrag-tier-header">
            <div class="finrag-tier-title-wrap">
                <span class="finrag-tier-num">TẦNG 03</span>
                <span class="finrag-tier-title">Kiểm định tính toàn vẹn 5 lớp</span>
            </div>
            <div class="finrag-tier-meta">Đạt: <strong>{pass_total}/{run_total} chạy</strong> (tổng {len(verif.checks)} checks)</div>
        </div>
        """

    html_code = f"""
    {header_html}
    <div class="finrag-tier3-banner {status_lower}">
        <div class="finrag-tier3-title">{icon} {title}</div>
        <div class="finrag-tier3-desc">{desc}</div>
        {warnings_html}
        <div class="finrag-check-grid-5">
            {groups_html}
        </div>
    </div>
    """
    _render_html(html_code)


def _group_verification_checks(checks: List[VerificationCheckDTO]) -> Dict[str, List[VerificationCheckDTO]]:
    """Group flat verification checks into 5 accounting audit categories."""
    categories: Dict[str, List[VerificationCheckDTO]] = {
        "Số học & Phép tính": [],
        "Công thức & Quy chuẩn": [],
        "Kỳ kế toán & Niên độ": [],
        "Pháp nhân & Phạm vi": [],
        "Xuất xứ & Đơn vị": [],
    }

    for c in checks:
        name = c.name.lower()
        if any(k in name for k in ["numerical", "oracle", "calc", "finite"]):
            categories["Số học & Phép tính"].append(c)
        elif any(k in name for k in ["metric", "formula", "status", "methodology", "warning"]):
            categories["Công thức & Quy chuẩn"].append(c)
        elif any(k in name for k in ["year", "period", "comparative"]):
            categories["Kỳ kế toán & Niên độ"].append(c)
        elif any(k in name for k in ["ticker", "scope"]):
            categories["Pháp nhân & Phạm vi"].append(c)
        else:
            categories["Xuất xứ & Đơn vị"].append(c)

    return categories


def _render_check_groups_html(groups: Dict[str, List[VerificationCheckDTO]]) -> str:
    """Render CommonMark-safe HTML for grouped verification categories."""
    cards: List[str] = []
    for grp_name, chks in groups.items():
        if not chks:
            continue
        fail_count = sum(1 for c in chks if c.status == "FAIL")
        warn_count = sum(1 for c in chks if c.status == "WARNING")
        pass_count = sum(1 for c in chks if c.status == "PASS")
        not_run_count = sum(1 for c in chks if c.status == "NOT_RUN")
        run_count = len(chks) - not_run_count

        if fail_count > 0:
            badge_cls = "fail"
            badge_txt = "✕ FAIL"
            sub_txt = f"{pass_count}/{run_count} chạy đạt · {fail_count} lỗi"
        elif warn_count > 0:
            badge_cls = "warning"
            badge_txt = "⚠ WARN"
            sub_txt = f"{pass_count}/{run_count} chạy đạt · {warn_count} lưu ý"
        elif pass_count > 0:
            badge_cls = "pass"
            badge_txt = "✓ PASS"
            sub_txt = f"{pass_count}/{run_count} chạy đạt"
            if not_run_count > 0:
                sub_txt += f" · {not_run_count} không áp dụng"
        else:
            badge_cls = "not_run"
            badge_txt = "– NOT RUN"
            sub_txt = f"0/{len(chks)} đã chạy ({not_run_count} không áp dụng)"

        cards.append(
            f'<div class="finrag-group-card">'
            f'<div class="finrag-group-head">'
            f'<span>{_esc(grp_name)}</span>'
            f'<span class="finrag-status-chip {badge_cls}">{badge_txt}</span>'
            f"</div>"
            f'<div class="finrag-group-sub">{sub_txt}</div>'
            f"</div>"
        )
    return "\n".join(cards)


# ==============================================================================
# TẦNG 04: DẪN CHỨNG & CHUỖI XUẤT XỨ BCTC (PROVENANCE & CITATIONS)
# ==============================================================================
def render_evidence_card_html(ev: EvidenceDTO, idx: int) -> str:
    """Build CommonMark-safe HTML for a single evidence provenance card."""
    if ev.is_comparative:
        badge_html = f'<span class="finrag-tag-comp">Cột số liệu so sánh (BCTC {ev.report_year})</span>'
    else:
        badge_html = f'<span class="finrag-tag-official">Cột số liệu chính kỳ (BCTC {ev.fiscal_year})</span>'

    line_str = f"Mã số {_esc(ev.line_code)}" if ev.line_code else "Không có mã số"
    scope_str = SCOPE_DISPLAY_VI.get(ev.statement_scope or "", "Hợp nhất")
    row_str = f"Hàng {_esc(ev.row_id)}" if ev.row_id else "Không định danh hàng"

    return _clean_html(f"""
    <div class="finrag-tier4-card">
        <div class="finrag-ev-top">
            <div class="finrag-ev-label">
                [{idx}] {_esc(ev.original_label)} {badge_html}
            </div>
            <div class="finrag-ev-val-block">
                <div class="finrag-ev-value">{_esc(ev.formatted_value)}</div>
                <div class="finrag-ev-exact">Giá trị trên báo cáo: {_esc(ev.source_value_display)}</div>
            </div>
        </div>
        <div class="finrag-ev-coords-grid">
            <div><strong>Mã CK:</strong> {_esc(ev.ticker)}</div>
            <div><strong>Niên độ:</strong> {_esc(str(ev.fiscal_year))}</div>
            <div><strong>Chỉ tiêu:</strong> {line_str}</div>
            <div><strong>Phạm vi:</strong> {_esc(scope_str)}</div>
            <div><strong>Trang OCR:</strong> Trang {_esc(str(ev.page))}</div>
        </div>
        <div class="finrag-ev-table-bar">
            <strong>Bảng biểu:</strong> {_esc(ev.table_id)} ({row_str})
        </div>
        <div class="finrag-ev-cite-bar">
            Nguồn trích lục: {_esc(ev.source_path)} · Fact ID: {_esc(ev.fact_id)}
        </div>
    </div>
    """)


def render_tier_4_evidence(
    evidence: List[EvidenceDTO],
    latency_ms: float,
    *,
    show_header: bool = True,
):
    """Render Tier 4: Evidence provenance inspector cards."""
    if show_header:
        html_header = f"""
        <div class="finrag-tier-header">
            <div class="finrag-tier-title-wrap">
                <span class="finrag-tier-num">TẦNG 04</span>
                <span class="finrag-tier-title">Dẫn chứng &amp; Chuỗi trích lục BCTC</span>
            </div>
            <div class="finrag-tier-meta">Số ô trích lục: <strong>{len(evidence)} ô BCTC</strong> · {format_vi_number(latency_ms, 1)} ms</div>
        </div>
        """
        _render_html(html_header)

    for idx, ev in enumerate(evidence, start=1):
        _render_html(render_evidence_card_html(ev, idx))


# ==============================================================================
# TẦNG 05: ĐỐI SOÁT KỸ THUẬT & HỢP ĐỒNG DỮ LIỆU (AUDIT TRAIL & DATA CONTRACT)
# ==============================================================================
def _trust_badge_html(resp: FinRAGResponse) -> str:
    if resp.status == ResponseStatus.SUCCESS and resp.is_trusted:
        return '<span class="finrag-status-chip pass">✓ ĐẠT KIỂM ĐỊNH</span>'
    if resp.status == ResponseStatus.WARNING and resp.is_trusted:
        return '<span class="finrag-status-chip warning">⚠ ĐẠT CÓ LƯU Ý</span>'
    return '<span class="finrag-status-chip fail">✕ KHÔNG XÁC NHẬN</span>'


def render_tier_5_audit(
    resp: FinRAGResponse,
    *,
    show_header: bool = True,
    expanded: bool = False,
):
    """Render Tier 5: Technical Audit Trail and full JSON data contract."""
    if show_header:
        html_header = f"""
        <div class="finrag-tier-header">
            <div class="finrag-tier-title-wrap">
                <span class="finrag-tier-num">TẦNG 05</span>
                <span class="finrag-tier-title">Đối soát kỹ thuật &amp; Hợp đồng dữ liệu</span>
            </div>
            <div class="finrag-tier-meta">{_trust_badge_html(resp)}</div>
        </div>
        """
        _render_html(html_header)

    with st.expander(
        "Chi tiết đối soát kỹ thuật (Audit Trail & Full JSON Payload)",
        expanded=expanded,
        icon=":material/data_object:",
    ):
        c1, c2, c3 = st.columns(3)
        c1.markdown(f"**Truy vấn:** `{resp.query}`")
        trust_text = "Đáng tin cậy" if resp.is_trusted else "Không xác nhận"
        c2.markdown(f"**Trạng thái:** `{resp.status.value}` ({trust_text})")
        c3.markdown(f"**Độ trễ xử lý:** `{format_vi_number(resp.latency_ms, 2)} ms`")

        if resp.calculation and resp.calculation.methodology:
            st.markdown(f"**Ghi chú phương pháp luận:** {resp.calculation.methodology}")

        if resp.trace and any(step.unit_scale != 1.0 for step in resp.trace.steps):
            st.caption(
                "Trong dấu vết tính toán, output_value là giá trị đã quy đổi. "
                "unit_scale ghi hệ số đã áp dụng từ báo cáo nguồn."
            )
        st.json(resp.model_dump())


# ==============================================================================
# REFUSAL & DIAGNOSTIC CARD (FOR SAFE ABSTENTION)
# ==============================================================================
def render_refusal_card(resp: FinRAGResponse):
    """Render honest, informative refusal or error cards."""
    res = resp.resolution
    cat = resp.error_category

    color_cls = "red"
    if cat == ErrorCategory.VERIFICATION_REJECTED:
        # A rejection, not a refusal: the base path's status and guidance are not its reason.
        res = None
    elif res and res.status in {"unsupported", "ambiguous"}:
        color_cls = ""
    elif res and res.status == "needs_clarification":
        color_cls = "amber"
    elif cat == ErrorCategory.DATA_NOT_FOUND:
        color_cls = "amber"

    cat_title = "Từ Chối Xử Lý Yêu Cầu (Safe Abstention)"
    if cat == ErrorCategory.DATA_NOT_FOUND:
        cat_title = "Không Tìm Thấy Số Liệu Trong BCTC"
    elif cat == ErrorCategory.VERIFICATION_REJECTED:
        cat_title = "Từ Chối Kiểm Định Độc Lập"
    elif cat == ErrorCategory.SYSTEM_ERROR:
        cat_title = "Lỗi Hệ Thống"

    msg = resp.error_message or "Yêu cầu chưa được hỗ trợ."
    guidance = res.actionable_guidance if res and res.actionable_guidance else None

    guidance_html = ""
    if guidance and guidance != msg:
        guidance_html = (
            '<div class="finrag-refusal-guidance">'
            f"<strong>Gợi ý khắc phục:</strong> {_esc(guidance)}"
            "</div>"
        )

    html_code = f"""
    <div class="finrag-refusal-card {color_cls}">
        <div class="finrag-refusal-title">
            <span>ℹ</span> {_esc(cat_title)}
        </div>
        <div class="finrag-refusal-reason">
            {_esc(msg)}
        </div>
        {guidance_html}
    </div>
    """
    _render_html(html_code)


def render_rejected_plan(resp: FinRAGResponse):
    """A layer-3 plan rejected before it ran: the rejection card, the layer-3 label, the plan's
    checks and the audit trail. No Tier 01, whose status would be the base path's refusal."""
    render_refusal_card(resp)
    render_planner_label(resp)
    if resp.verification:
        render_tier_3_verification(resp.verification)
    render_tier_5_audit(resp)


# ==============================================================================
# BACKWARD COMPATIBLE WRAPPERS (for existing tests and components)
# ==============================================================================
def render_pipeline_stepper(resp: FinRAGResponse):
    """Backward compatible wrapper for pipeline stepper."""
    pass


def render_resolution_strip(
    resolution: Optional[ResolutionDTO],
    ticker: Optional[str] = None,
    fiscal_year: Optional[int] = None,
    years: Optional[List[int]] = None,
    statement_scope: Optional[str] = None,
):
    render_tier_1_resolution(resolution, ticker, fiscal_year, years, statement_scope)


def render_metric_display(
    calc: CalculationDTO,
    ticker: str,
    fiscal_year: Optional[int] = None,
    years: Optional[List[int]] = None,
    statement_scope: str = "consolidated",
    evidence: Optional[List[EvidenceDTO]] = None,
):
    render_tier_2_calculation(calc, ticker, fiscal_year, years, statement_scope, evidence)


def render_verification_banner(verif: VerificationDTO):
    render_tier_3_verification(verif)


def render_evidence_inspector(evidence: List[EvidenceDTO], latency_ms: float):
    render_tier_4_evidence(evidence, latency_ms)


def render_error_box(category: Optional[ErrorCategory], message: str):
    dummy_resp = FinRAGResponse(
        query="",
        status=ResponseStatus.ERROR,
        error_category=category,
        error_message=message,
        latency_ms=0.0,
        is_trusted=False,
    )
    render_refusal_card(dummy_resp)
