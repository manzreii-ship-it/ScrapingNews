from __future__ import annotations

from typing import List, Tuple

from modules.models import STATUS_DISABLED, SearchResult, SourceExecutionStatus


def search_openalex(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    per_page: int = 40,
    indonesian_only: bool = False,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, per_page, indonesian_only
    return [], SourceExecutionStatus(
        source_name="OpenAlex",
        category=category,
        status=STATUS_DISABLED,
        rss_stage="API",
        count=0,
        error_message="Dinonaktifkan: pembatasan sumber khusus Indonesia",
        supports_pagination=False,
        has_more=False,
    )
