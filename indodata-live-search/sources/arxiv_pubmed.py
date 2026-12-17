from __future__ import annotations

from typing import List, Tuple

from modules.models import STATUS_DISABLED, SearchResult, SourceExecutionStatus


def _disabled_status(source_label: str, category: str) -> SourceExecutionStatus:
    return SourceExecutionStatus(
        source_name=source_label,
        category=category,
        status=STATUS_DISABLED,
        rss_stage="API",
        count=0,
        error_message="Dinonaktifkan: pembatasan sumber khusus Indonesia",
        supports_pagination=False,
        has_more=False,
    )


def search_arxiv(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    max_results: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, max_results
    return [], _disabled_status("arXiv", category)


def search_pubmed(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    retmax: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, retmax
    return [], _disabled_status("PubMed", category)


def search_zenodo(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    size: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, size
    return [], _disabled_status("Zenodo", category)


def search_openaire(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    size: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    del query, expanded_terms, page, size
    return [], _disabled_status("OpenAIRE", category)
