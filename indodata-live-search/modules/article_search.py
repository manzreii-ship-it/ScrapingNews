from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Tuple

from modules.keyword_expansion import build_query_batches
from modules.models import CATEGORY_ARTICLE, SearchResult, SourceExecutionStatus
from sources.arxiv_pubmed import search_arxiv, search_openaire, search_pubmed, search_zenodo
from sources.crossref import search_crossref
from sources.doaj import search_doaj
from sources.europe_pmc import search_europe_pmc
from sources.openalex import search_openalex
from sources.semantic_scholar import search_semantic_scholar


def search_articles(
    query: str,
    expanded_terms: List[str],
    page: int = 1,
    per_source: int = 40,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus]]:
    batches = build_query_batches(query, expanded_terms)
    alt_query = batches[1] if len(batches) > 1 else query

    tasks: List[Callable[[], Tuple[List[SearchResult], SourceExecutionStatus]]] = [
        lambda: search_crossref(query, expanded_terms, CATEGORY_ARTICLE, page=page, rows=per_source),
        lambda: search_doaj(query, expanded_terms, CATEGORY_ARTICLE, page=page, page_size=per_source),
        lambda: search_europe_pmc(query, expanded_terms, CATEGORY_ARTICLE, page=page, page_size=per_source),
        lambda: search_openaire(query, expanded_terms, CATEGORY_ARTICLE, page=page, size=25),
        lambda: search_openalex(query, expanded_terms, CATEGORY_ARTICLE, page=page, per_page=per_source),
        lambda: search_semantic_scholar(query, expanded_terms, CATEGORY_ARTICLE, page=page, limit=min(per_source, 35)),
        lambda: search_arxiv(query, expanded_terms, CATEGORY_ARTICLE, page=page, max_results=min(per_source, 30)),
        lambda: search_pubmed(query, expanded_terms, CATEGORY_ARTICLE, page=page, retmax=min(per_source, 30)),
        lambda: search_zenodo(query, expanded_terms, CATEGORY_ARTICLE, page=page, size=min(per_source, 25)),
    ]

    if alt_query.lower() != query.lower():
        tasks.append(lambda: search_doaj(alt_query, expanded_terms, CATEGORY_ARTICLE, page=page, page_size=25))

    results: List[SearchResult] = []
    statuses: List[SourceExecutionStatus] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(fn) for fn in tasks]
        for fut in as_completed(futs):
            res, st = fut.result()
            results.extend(res)
            statuses.append(st)

    return results, statuses
