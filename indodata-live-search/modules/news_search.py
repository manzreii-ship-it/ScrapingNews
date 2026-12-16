from __future__ import annotations

from typing import List, Tuple

from modules.models import SearchResult, SourceExecutionStatus
from sources.rss_news import search_all_news


def search_news(
    query: str,
    expanded_terms: List[str],
    page: int = 1,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus], bool]:
    return search_all_news(query=query, expanded_terms=expanded_terms, page=page)
