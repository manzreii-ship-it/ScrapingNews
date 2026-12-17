from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Tuple

from modules.keyword_expansion import build_query_batches
from modules.models import CATEGORY_JOURNAL, SearchResult, SourceExecutionStatus
from sources.garuda import search_garuda, search_indonesian_university_oai, search_neliti, search_sinta
from sources.indonesian_ojs import (
    search_indonesian_journal_directory_id_only,
    search_indonesian_ojs_portals,
)


def search_journals(
    query: str,
    expanded_terms: List[str],
    page: int = 1,
    per_source: int = 40,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus]]:
    batches = build_query_batches(query, expanded_terms)
    alt_query = batches[min(page, len(batches) - 1)] if len(batches) > 1 else query

    results: List[SearchResult] = []
    statuses: List[SourceExecutionStatus] = []

    def _run_ojs() -> Tuple[List[SearchResult], List[SourceExecutionStatus]]:
        return search_indonesian_ojs_portals(query, expanded_terms, CATEGORY_JOURNAL, page=page)

    single_tasks: List[Callable[[], Tuple[List[SearchResult], SourceExecutionStatus]]] = [
        lambda: search_indonesian_journal_directory_id_only(
            query, expanded_terms, CATEGORY_JOURNAL, page=page, page_size=per_source
        ),
        lambda: search_garuda(query, expanded_terms, CATEGORY_JOURNAL, page=page),
        lambda: search_sinta(query, expanded_terms, CATEGORY_JOURNAL, page=page),
        lambda: search_neliti(query, expanded_terms, CATEGORY_JOURNAL, page=page),
    ]

    if page == 1:
        single_tasks.append(lambda: search_indonesian_university_oai(query, expanded_terms, CATEGORY_JOURNAL))

    if alt_query.lower() != query.lower():
        single_tasks.append(
            lambda: search_indonesian_journal_directory_id_only(
                alt_query, expanded_terms, CATEGORY_JOURNAL, page=page, page_size=25
            )
        )

    with ThreadPoolExecutor(max_workers=7) as pool:
        f_ojs = pool.submit(_run_ojs)
        f_singles = [pool.submit(fn) for fn in single_tasks]

        ojs_res, ojs_st = f_ojs.result()
        results.extend(ojs_res)
        statuses.extend(ojs_st)

        for fut in as_completed(f_singles):
            res, st = fut.result()
            results.extend(res)
            statuses.append(st)

    return results, statuses
