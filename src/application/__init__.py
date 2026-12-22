"""Application and UI integration layer for FinRAG."""

from src.application.explorer import (
    CatalogMetricDTO,
    CorpusSummaryDTO,
    SourceTablePreviewDTO,
    TickerCoverageDTO,
    build_corpus_summary,
    load_source_table_preview,
    suggest_followup_queries,
)
from src.application.models import (
    CalculationDTO,
    ErrorCategory,
    EvidenceDTO,
    FinRAGResponse,
    PlannerTraceDTO,
    ResolutionDTO,
    ResponseStatus,
    VerificationCheckDTO,
    VerificationDTO,
    format_metric_value,
    format_vi_number,
    format_vnd,
)
from src.application.service import FinRAGApplication, create_application

__all__ = [
    "FinRAGApplication",
    "create_application",
    "FinRAGResponse",
    "ResponseStatus",
    "ErrorCategory",
    "EvidenceDTO",
    "VerificationDTO",
    "VerificationCheckDTO",
    "CalculationDTO",
    "ResolutionDTO",
    "PlannerTraceDTO",
    "TickerCoverageDTO",
    "CatalogMetricDTO",
    "CorpusSummaryDTO",
    "SourceTablePreviewDTO",
    "build_corpus_summary",
    "load_source_table_preview",
    "suggest_followup_queries",
    "format_vnd",
    "format_metric_value",
    "format_vi_number",
]
