from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Tuple

from modules.keyword_expansion import build_query_batches
from modules.models import CATEGORY_ARTICLE, SearchResult, SourceExecutionStatus
from sources.garuda import search_neliti
from sources.indonesian_ojs import (
    search_indonesian_institution_articles,
    search_indonesian_institution_web_articles,
    search_indonesian_journal_directory_id_only,
    search_indonesian_ojs_portals,
)


def search_articles(
    query: str,
    expanded_terms: List[str],
    page: int = 1,
    per_source: int = 35,
    include_journals: bool = True,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus]]:
    batches = build_query_batches(query, expanded_terms)
    alt_query = batches[1] if len(batches) > 1 else query

    results: List[SearchResult] = []
    statuses: List[SourceExecutionStatus] = []

    single_tasks: List[Callable[[], Tuple[List[SearchResult], SourceExecutionStatus]]] = [
        lambda: search_indonesian_institution_web_articles(
            query, expanded_terms, CATEGORY_ARTICLE, page=page
        ),
        lambda: search_neliti(query, expanded_terms, CATEGORY_ARTICLE, page=page),
    ]

    if include_journals:
        single_tasks.append(
            lambda: search_indonesian_journal_directory_id_only(
                query, expanded_terms, CATEGORY_ARTICLE, page=page, page_size=per_source
            )
        )
        if alt_query.lower() != query.lower():
            single_tasks.append(
                lambda: search_indonesian_journal_directory_id_only(
                    alt_query, expanded_terms, CATEGORY_ARTICLE, page=page, page_size=25
                )
            )

    with ThreadPoolExecutor(max_workers=6) as pool:
        f_ojs = (
            pool.submit(search_indonesian_ojs_portals, query, expanded_terms, CATEGORY_ARTICLE, page)
            if include_journals
            else None
        )
        f_inst = (
            pool.submit(search_indonesian_institution_articles, query, expanded_terms, CATEGORY_ARTICLE)
            if page == 1
            else None
        )
        f_singles = [pool.submit(fn) for fn in single_tasks]

        if f_ojs is not None:
            ojs_res, ojs_st = f_ojs.result()
            results.extend(ojs_res)
            statuses.extend(ojs_st)

        if f_inst is not None:
            inst_res, inst_st = f_inst.result()
            results.extend(inst_res)
            statuses.extend(inst_st)

        for fut in as_completed(f_singles):
            res, st = fut.result()
            results.extend(res)
            statuses.append(st)

    return results, statuses
