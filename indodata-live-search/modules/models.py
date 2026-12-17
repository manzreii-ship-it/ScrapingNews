from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


CATEGORY_ALL = "SEMUA"
CATEGORY_ARTICLE = "ARTIKEL"
CATEGORY_JOURNAL = "JURNAL"
CATEGORY_NEWS = "BERITA"

STATUS_SUCCESS = "BERHASIL"
STATUS_SEARCHING = "SEDANG MENCARI"
STATUS_NO_RELEVANT = "TIDAK ADA HASIL RELEVAN"
STATUS_RATE_LIMITED = "RATE LIMITED"
STATUS_TIMEOUT = "TIMEOUT"
STATUS_SERVER_ERROR = "SERVER ERROR"
STATUS_CONNECTION_ERROR = "CONNECTION ERROR"
STATUS_PARSE_ERROR = "PARSE ERROR"
STATUS_DISABLED = "DINONAKTIFKAN (NON-INDONESIA)"

# Backward-compatible alias
STATUS_NO_RESULTS = STATUS_NO_RELEVANT
STATUS_ERROR = STATUS_CONNECTION_ERROR


@dataclass
class SearchResult:
    title: str
    summary: str
    authors: str
    venue: str
    published_date: str
    category: str
    url: str
    doi: Optional[str] = None
    publisher: str = ""
    language: str = ""
    source_name: str = ""
    relevance_score: float = 0.0
    matched_terms: List[str] = field(default_factory=list)
    year: Optional[int] = None
    raw_metadata: Dict[str, str] = field(default_factory=dict)
    result_id: str = ""
    rss_guid: str = ""


@dataclass
class SourceExecutionStatus:
    source_name: str
    category: str
    status: str = STATUS_SEARCHING
    rss_stage: str = "API"
    count: int = 0
    raw_items_received: int = 0
    parsed_items_count: int = 0
    relevant_count: int = 0
    duplicate_count: int = 0
    error_message: str = ""
    supports_pagination: bool = True
    pagination_note: str = ""
    elapsed_ms: int = 0
    next_cursor_or_page: Optional[str] = None
    has_more: bool = True
    rejected_sources: List[Dict[str, str]] = field(default_factory=list)
