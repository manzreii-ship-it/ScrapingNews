from __future__ import annotations

from typing import List, Tuple

from modules.models import STATUS_DISABLED, SearchResult, SourceExecutionStatus


def search_doaj(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    page_size: int = 40,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, page_size
    return [], SourceExecutionStatus(
        source_name="DOAJ",
        category=category,
        status=STATUS_DISABLED,
        rss_stage="API",
        count=0,
        error_message="Dinonaktifkan sebagai sumber publik: gunakan search_indonesian_journal_directory_id_only",
        supports_pagination=False,
        has_more=False,
    )
