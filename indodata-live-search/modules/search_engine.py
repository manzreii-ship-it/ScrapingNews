from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Set

from modules.article_search import search_articles
from modules.date_filter import is_within_rolling_seven_years
from modules.deduplication import deduplicate_results
from modules.indonesia_validator import RejectedSourceRecord, filter_indonesian_results
from modules.journal_search import search_journals
from modules.keyword_expansion import build_query_batches, expand_keywords, normalize_query
from modules.models import (
    CATEGORY_ALL,
    CATEGORY_ARTICLE,
    CATEGORY_JOURNAL,
    CATEGORY_NEWS,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    SearchResult,
    SourceExecutionStatus,
)
from modules.news_search import search_news
from modules.source_reliability import classify_execution_status
from sources.indonesian_ojs import search_indonesian_journal_directory_id_only


@dataclass
class EngineSearchOutput:
    query: str
    expanded_terms: List[str]
    category: str
    upstream_page: int
    results: List[SearchResult] = field(default_factory=list)
    statuses: List[SourceExecutionStatus] = field(default_factory=list)
    duplicate_count: int = 0
    seen_keys: Set[str] = field(default_factory=set)
    news_batches_exhausted: bool = False
    rejected_sources: List[RejectedSourceRecord] = field(default_factory=list)
    health_summary: Dict[str, int] = field(default_factory=dict)


def _merge_statuses(
    statuses: List[SourceExecutionStatus],
    duplicates_by_source: Dict[str, int],
) -> List[SourceExecutionStatus]:
    merged: Dict[str, SourceExecutionStatus] = {}
    for st in statuses:
        key = f"{st.category}:{st.source_name}"
        if key not in merged:
            st.duplicate_count = duplicates_by_source.get(key, st.duplicate_count)
            merged[key] = st
        else:
            prev = merged[key]
            prev.count += st.count
            prev.raw_items_received += st.raw_items_received
            prev.parsed_items_count += st.parsed_items_count
            prev.relevant_count += st.relevant_count
            prev.duplicate_count = duplicates_by_source.get(key, prev.duplicate_count)
            prev.elapsed_ms = max(prev.elapsed_ms, st.elapsed_ms)
            prev.has_more = prev.has_more or st.has_more
            if st.status == STATUS_SUCCESS:
                prev.status = STATUS_SUCCESS
                prev.rss_stage = st.rss_stage
            elif prev.status != STATUS_SUCCESS and st.status == STATUS_RATE_LIMITED:
                prev.status = STATUS_RATE_LIMITED
                prev.rss_stage = st.rss_stage
                prev.error_message = st.error_message
    return sorted(merged.values(), key=lambda s: (s.category, s.source_name))


def run_live_search(
    query: str,
    category: str = CATEGORY_ALL,
    upstream_page: int = 1,
    existing_seen_keys: Set[str] | None = None,
    per_source: int | None = None,
    max_results: int | None = None,
) -> EngineSearchOutput:
    clean_q = normalize_query(query)
    expanded = expand_keywords(clean_q)
    raw_results: List[SearchResult] = []
    raw_statuses: List[SourceExecutionStatus] = []
    news_exhausted = False

    if category == CATEGORY_ALL:
        art_ps = per_source if per_source is not None else 35
        jur_ps = per_source if per_source is not None else 35
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_art = pool.submit(search_articles, clean_q, expanded, upstream_page, art_ps, False)
            f_jur = pool.submit(search_journals, clean_q, expanded, upstream_page, jur_ps)
            f_news = pool.submit(search_news, clean_q, expanded, upstream_page)
            art_res, art_st = f_art.result()
            jur_res, jur_st = f_jur.result()
            news_res, news_st, news_exhausted = f_news.result()
            raw_results.extend(art_res + jur_res + news_res)
            raw_statuses.extend(art_st + jur_st + news_st)
    elif category == CATEGORY_ARTICLE:
        art_ps = per_source if per_source is not None else 45
        raw_results, raw_statuses = search_articles(clean_q, expanded, upstream_page, art_ps, True)
    elif category == CATEGORY_JOURNAL:
        jur_ps = per_source if per_source is not None else 45
        raw_results, raw_statuses = search_journals(clean_q, expanded, upstream_page, jur_ps)
    elif category == CATEGORY_NEWS:
        raw_results, raw_statuses, news_exhausted = search_news(clean_q, expanded, upstream_page)

    # Indonesian fallback if primary round returned zero raw candidates
    if not raw_results and category != CATEGORY_NEWS:
        batches = build_query_batches(clean_q, expanded)
        if len(batches) > 1:
            fb_res, fb_st = search_indonesian_journal_directory_id_only(
                batches[-1], expanded, CATEGORY_JOURNAL, page=upstream_page, page_size=25
            )
            raw_results.extend(fb_res)
            raw_statuses.append(fb_st)

    relevant_results = [
        r for r in raw_results
        if r.relevance_score > 0.0 and is_within_rolling_seven_years(r.published_date, r.year)
    ]

    # Strict final Indonesia-only publication origin gate before sorting, deduplication & pagination
    verified_indonesia_results, rejected_records = filter_indonesian_results(relevant_results)
    for st in raw_statuses:
        for rlog in getattr(st, "rejected_sources", []):
            rejected_records.append(
                RejectedSourceRecord(
                    source_name=rlog.get("source_name", ""),
                    publisher=rlog.get("publisher", ""),
                    url=rlog.get("url", ""),
                    domain=rlog.get("domain", ""),
                    reason=rlog.get("reason", ""),
                )
            )

    verified_indonesia_results.sort(
        key=lambda r: (r.relevance_score, r.published_date or ""), reverse=True
    )

    deduped, dup_count, updated_keys, dup_by_src = deduplicate_results(
        verified_indonesia_results,
        existing_keys=existing_seen_keys,
        max_items=max_results,
    )
    merged_statuses = _merge_statuses(raw_statuses, dup_by_src)

    health_summary: Dict[str, int] = {}
    for st in merged_statuses:
        h_state = classify_execution_status(st)
        health_summary[h_state] = health_summary.get(h_state, 0) + 1

    return EngineSearchOutput(
        query=clean_q,
        expanded_terms=expanded,
        category=category,
        upstream_page=upstream_page,
        results=deduped,
        statuses=merged_statuses,
        duplicate_count=dup_count,
        seen_keys=updated_keys,
        news_batches_exhausted=news_exhausted,
        rejected_sources=rejected_records,
        health_summary=health_summary,
    )
