"""Read-only corpus metadata explorer and OCR source table preview for FinRAG UI.

All helpers in this module are strictly read-only presentation utilities exposed
through ``src.application`` so ``ui/`` never imports ingestion or retrieval internals.
"""

from pathlib import Path
import re
from typing import TYPE_CHECKING, Dict, List, Optional, Sequence

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from src.application.models import EvidenceDTO, FinRAGResponse
from src.financial.program.bank import BANK_LINES
from src.financial.program.catalog import LINE_ITEMS
from src.ingestion.loader import extract_table_blocks, read_report_file, split_into_pages
from src.ingestion.table_parser import parse_html_table

if TYPE_CHECKING:
    from src.application.service import FinRAGApplication

REPO_ROOT = Path(__file__).resolve().parents[2]
_TABLE_INDEX_RE = re.compile(r"_t(\d+)$")
_ROW_INDEX_RE = re.compile(r"_r(\d+)$")
_TICKER_TOKEN_RE = re.compile(r"\b([A-Z0-9]{3,5})\b")

BASE_METRIC_PHRASES: Dict[str, str] = {
    "net_revenue": "Doanh thu thuần",
    "net_income": "Lợi nhuận sau thuế",
    "total_assets": "Tổng tài sản",
    "equity": "Vốn chủ sở hữu",
    "net_margin": "Biên lợi nhuận ròng",
    "roa": "ROA",
    "roe": "ROE",
    "revenue_growth": "Tăng trưởng doanh thu",
}

BASE_METRIC_STATEMENTS: Dict[str, str] = {
    "net_revenue": "income_statement",
    "net_income": "income_statement",
    "total_assets": "balance_sheet",
    "equity": "balance_sheet",
    "net_margin": "ratio",
    "roa": "ratio",
    "roe": "ratio",
    "revenue_growth": "growth",
}


class TickerCoverageDTO(BaseModel):
    """Summary of available fiscal years and statement scopes for one ticker."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    schema_family: str  # "circular_200" | "credit_institution"
    years: List[int] = Field(default_factory=list)
    scopes: List[str] = Field(default_factory=list)
    fact_count: int = 0


class CatalogMetricDTO(BaseModel):
    """Supported metric or statement line available for user queries."""

    model_config = ConfigDict(frozen=True)

    key: str
    vietnamese_name: str
    category: str  # "base_metric" | "catalog_line" | "bank_item"
    statement_type: str
    line_code: Optional[str] = None
    sample_phrase: str


class CorpusSummaryDTO(BaseModel):
    """Read-only summary of loaded corpus coverage and active configuration."""

    model_config = ConfigDict(frozen=True)

    corporate_ticker_count: int = 0
    bank_ticker_count: int = 0
    total_ticker_count: int = 0
    corporate_fact_count: int = 0
    bank_fact_count: int = 0
    total_fact_count: int = 0
    year_min: Optional[int] = None
    year_max: Optional[int] = None
    layer3_enabled: bool = False
    layer3_model: Optional[str] = None
    tickers: List[TickerCoverageDTO] = Field(default_factory=list)
    metrics: List[CatalogMetricDTO] = Field(default_factory=list)


class SourceTablePreviewDTO(BaseModel):
    """Unedited OCR source table context for a single cited evidence fact."""

    model_config = ConfigDict(frozen=True)

    source_path: str
    page: int
    table_id: str
    row_id: Optional[str] = None
    row_index: Optional[int] = None
    headers: List[str] = Field(default_factory=list)
    rows: List[List[str]] = Field(default_factory=list)
    available: bool = False
    unavailable_reason: Optional[str] = None


def _clean_unflagged(df: pd.DataFrame) -> pd.DataFrame:
    """Return unflagged rows when ``quality_flag`` exists, falling back to all rows."""
    if df.empty or "quality_flag" not in df.columns:
        return df
    flags = df["quality_flag"].fillna("").astype(str).str.strip()
    unflagged = df.loc[flags == ""]
    return unflagged if not unflagged.empty else df


def _extract_ticker_coverage(
    df: pd.DataFrame, schema_family: str
) -> List[TickerCoverageDTO]:
    if df is None or df.empty or "ticker" not in df.columns:
        return []

    coverages: List[TickerCoverageDTO] = []
    for raw_ticker, group in df.groupby("ticker", sort=True):
        ticker = str(raw_ticker).strip().upper()
        if not ticker:
            continue
        usable = _clean_unflagged(group)
        years_raw = pd.to_numeric(usable.get("year", pd.Series(dtype=float)), errors="coerce").dropna()
        years = sorted({int(y) for y in years_raw.tolist() if 1990 <= int(y) <= 2100})
        scopes_series = usable.get("statement_scope", pd.Series(dtype=str)).dropna().astype(str)
        scopes = sorted({s.strip().lower() for s in scopes_series.tolist() if s.strip()})
        coverages.append(
            TickerCoverageDTO(
                ticker=ticker,
                schema_family=schema_family,
                years=years,
                scopes=scopes,
                fact_count=len(group),
            )
        )
    return coverages


def _build_supported_metrics(app: "FinRAGApplication") -> List[CatalogMetricDTO]:
    metrics: List[CatalogMetricDTO] = []

    for metric_def in app.registry.list_metrics():
        line_code = metric_def.expected_line_codes[0] if metric_def.expected_line_codes else None
        metrics.append(
            CatalogMetricDTO(
                key=metric_def.name,
                vietnamese_name=metric_def.vietnamese_name,
                category="base_metric",
                statement_type=BASE_METRIC_STATEMENTS.get(
                    metric_def.name, metric_def.statement_type or "other"
                ),
                line_code=line_code,
                sample_phrase=BASE_METRIC_PHRASES.get(metric_def.name, metric_def.vietnamese_name),
            )
        )

    for item in LINE_ITEMS:
        if not item.phrases:
            # Skip internal alias entries without standalone phrases.
            continue
        metrics.append(
            CatalogMetricDTO(
                key=item.name,
                vietnamese_name=item.vietnamese_name,
                category="catalog_line",
                statement_type=item.statement,
                line_code=item.line_code,
                sample_phrase=item.vietnamese_name,
            )
        )

    for bank_line in BANK_LINES:
        metrics.append(
            CatalogMetricDTO(
                key=bank_line.name,
                vietnamese_name=bank_line.vietnamese_name,
                category="bank_item",
                statement_type=bank_line.statement,
                line_code=None,
                sample_phrase=bank_line.vietnamese_name,
            )
        )

    return metrics


def build_corpus_summary(app: "FinRAGApplication") -> CorpusSummaryDTO:
    """Inspect loaded retriever metadata and supported metric catalogs (read-only)."""
    metrics = _build_supported_metrics(app)
    layer3_enabled = app.llm_planner is not None
    layer3_model: Optional[str] = None
    if app.llm_planner is not None:
        provider = getattr(app.llm_planner, "provider", None)
        model_val = getattr(provider, "model", None)
        if isinstance(model_val, str) and model_val.strip():
            layer3_model = model_val.strip()

    retriever = app.retriever
    if retriever is None:
        return CorpusSummaryDTO(
            layer3_enabled=layer3_enabled,
            layer3_model=layer3_model,
            metrics=metrics,
        )

    corp_df = getattr(retriever, "_facts_df", None)
    corp_coverages = _extract_ticker_coverage(corp_df, "circular_200") if corp_df is not None else []
    corp_fact_count = len(corp_df) if corp_df is not None else 0

    bank_map: Dict[str, pd.DataFrame] = getattr(retriever, "_bank_by_ticker", None) or {}
    bank_coverages: List[TickerCoverageDTO] = []
    bank_fact_count = 0
    if bank_map:
        bank_frames = [frame for frame in bank_map.values() if frame is not None and not frame.empty]
        if bank_frames:
            bank_df = pd.concat(bank_frames, ignore_index=True)
            bank_fact_count = len(bank_df)
            bank_coverages = _extract_ticker_coverage(bank_df, "credit_institution")

    all_coverages = sorted(corp_coverages + bank_coverages, key=lambda item: item.ticker)
    all_years = [y for cov in all_coverages for y in cov.years]
    year_min = min(all_years) if all_years else None
    year_max = max(all_years) if all_years else None

    return CorpusSummaryDTO(
        corporate_ticker_count=len(corp_coverages),
        bank_ticker_count=len(bank_coverages),
        total_ticker_count=len(all_coverages),
        corporate_fact_count=corp_fact_count,
        bank_fact_count=bank_fact_count,
        total_fact_count=corp_fact_count + bank_fact_count,
        year_min=year_min,
        year_max=year_max,
        layer3_enabled=layer3_enabled,
        layer3_model=layer3_model,
        tickers=all_coverages,
        metrics=metrics,
    )


def load_source_table_preview(
    evidence: EvidenceDTO,
    repo_root: Optional[Path] = None,
) -> SourceTablePreviewDTO:
    """Load the unedited OCR HTML table containing ``evidence`` and locate its exact row.

    Strictly confines reads to ``<repo_root>/data`` to prevent arbitrary file access.
    """
    root = Path(repo_root).resolve() if repo_root is not None else REPO_ROOT.resolve()
    allowed_root = (root / "data").resolve()

    raw_source = (evidence.source_path or "").strip()
    if not raw_source:
        return SourceTablePreviewDTO(
            source_path="",
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason="Dẫn chứng không có đường dẫn tệp nguồn.",
        )

    source_candidate = Path(raw_source)
    resolved_path = (
        source_candidate.resolve()
        if source_candidate.is_absolute()
        else (root / source_candidate).resolve()
    )

    try:
        inside_data = resolved_path.is_relative_to(allowed_root)
    except AttributeError:  # pragma: no cover - defensive fallback
        inside_data = str(resolved_path).startswith(str(allowed_root))

    if not inside_data:
        return SourceTablePreviewDTO(
            source_path=raw_source,
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason="Đường dẫn tệp nguồn nằm ngoài thư mục dữ liệu được phép truy cập.",
        )

    if not resolved_path.is_file():
        return SourceTablePreviewDTO(
            source_path=raw_source,
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason="Không tìm thấy tệp OCR gốc trên máy cục bộ (dữ liệu thô chưa có tại đường dẫn này).",
        )

    try:
        raw_text = read_report_file(resolved_path)
    except OSError:
        return SourceTablePreviewDTO(
            source_path=raw_source,
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason="Không thể đọc tệp OCR nguồn.",
        )

    pages = split_into_pages(raw_text)
    page_text = next((content for num, content in pages if num == evidence.page), None)
    if page_text is None:
        return SourceTablePreviewDTO(
            source_path=raw_source,
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason=f"Không tìm thấy Trang {evidence.page} trong tệp OCR nguồn.",
        )

    tables = extract_table_blocks(page_text)
    table_match = _TABLE_INDEX_RE.search(evidence.table_id or "")
    table_idx = int(table_match.group(1)) if table_match else 0
    if not tables or table_idx >= len(tables):
        return SourceTablePreviewDTO(
            source_path=raw_source,
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason=f"Không tìm thấy bảng thứ {table_idx} trên Trang {evidence.page}.",
        )

    rows = parse_html_table(tables[table_idx])
    if not rows:
        return SourceTablePreviewDTO(
            source_path=raw_source,
            page=evidence.page,
            table_id=evidence.table_id,
            row_id=evidence.row_id,
            available=False,
            unavailable_reason="Bảng OCR gốc không có dòng dữ liệu hợp lệ.",
        )

    row_index: Optional[int] = None
    if evidence.row_id:
        row_match = _ROW_INDEX_RE.search(evidence.row_id)
        if row_match:
            parsed_idx = int(row_match.group(1))
            if 0 <= parsed_idx < len(rows):
                row_index = parsed_idx

    return SourceTablePreviewDTO(
        source_path=raw_source,
        page=evidence.page,
        table_id=evidence.table_id,
        row_id=evidence.row_id,
        row_index=row_index,
        headers=rows[0],
        rows=rows,
        available=True,
    )


def _detect_ticker_for_suggestions(
    resp: FinRAGResponse, tickers_by_code: Dict[str, TickerCoverageDTO]
) -> Optional[str]:
    candidates: List[Optional[str]] = [
        resp.ticker,
        resp.resolution.ticker if resp.resolution else None,
    ]
    for cand in candidates:
        if cand and cand.upper() in tickers_by_code:
            return cand.upper()

    for token in _TICKER_TOKEN_RE.findall((resp.query or "").upper()):
        if token in tickers_by_code:
            return token
    return None


def suggest_followup_queries(
    resp: FinRAGResponse,
    summary: CorpusSummaryDTO,
    limit: int = 3,
) -> List[str]:
    """Return actionable valid Vietnamese queries related to a refused/errored query."""
    tickers_by_code = {cov.ticker: cov for cov in summary.tickers}
    ticker = _detect_ticker_for_suggestions(resp, tickers_by_code)
    current_norm = (resp.query or "").strip().lower()

    suggestions: List[str] = []
    if ticker and ticker in tickers_by_code:
        cov = tickers_by_code[ticker]
        year = (
            resp.fiscal_year
            if resp.fiscal_year and resp.fiscal_year in cov.years
            else (cov.years[-1] if cov.years else 2024)
        )
        if cov.schema_family == "credit_institution":
            templates: Sequence[str] = (
                f"Tổng tài sản {ticker} năm {year}",
                f"Lợi nhuận sau thuế {ticker} năm {year}",
                f"Dư nợ cho vay khách hàng {ticker} năm {year}",
                f"Tổng lợi nhuận trước thuế {ticker} năm {year}",
            )
        else:
            templates = (
                f"Doanh thu thuần {ticker} năm {year}",
                f"Biên lợi nhuận ròng {ticker} năm {year}",
                f"Lợi nhuận gộp của {ticker} năm {year}",
                f"Tổng tài sản {ticker} năm {year}",
            )
        for q in templates:
            if q.lower() != current_norm:
                suggestions.append(q)
    else:
        fallbacks = [
            "Biên lợi nhuận ròng FPT năm 2024",
            "Lợi nhuận gộp của FPT năm 2024",
            "Tổng tài sản VCB năm 2024",
            "Công ty nào có doanh thu thuần cao hơn năm 2024, FPT hay VNM?",
        ]
        for q in fallbacks:
            if q.lower() != current_norm:
                suggestions.append(q)

    return suggestions[:limit]
