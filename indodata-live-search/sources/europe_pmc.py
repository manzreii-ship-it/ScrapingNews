from __future__ import annotations

from typing import List, Tuple

from modules.models import STATUS_DISABLED, SearchResult, SourceExecutionStatus


def search_europe_pmc(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    page_size: int = 35,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, page_size
    return [], SourceExecutionStatus(
        source_name="Europe PMC",
        category=category,
        status=STATUS_DISABLED,
        rss_stage="API",
        count=0,
        error_message="Dinonaktifkan: pembatasan sumber khusus Indonesia",
        supports_pagination=False,
        has_more=False,
    )
