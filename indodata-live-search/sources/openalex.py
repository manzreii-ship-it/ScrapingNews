from __future__ import annotations

import json
import time
from typing import Dict, List, Tuple

from modules.keyword_expansion import compute_relevance
from modules.models import STATUS_NO_RELEVANT, STATUS_SUCCESS, SearchResult, SourceExecutionStatus
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status


def _reconstruct_abstract(inv_index: Dict[str, List[int]] | None) -> str:
    if not inv_index or not isinstance(inv_index, dict):
        return ""
    pos_map: Dict[int, str] = {}
    for word, positions in inv_index.items():
        if isinstance(positions, list):
            for p in positions:
                pos_map[p] = word
    if not pos_map:
        return ""
    return " ".join(pos_map[k] for k in sorted(pos_map.keys()))


def search_openalex(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    per_page: int = 40,
    indonesian_only: bool = False,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "OpenAlex (ID Journals)" if indonesian_only else "OpenAlex"
    params: Dict[str, object] = {
        "search": query,
        "page": page,
        "per-page": min(per_page, 100),
        "mailto": "indodata.search@gmail.com",
    }
    if indonesian_only:
        params["filter"] = "primary_location.source.country_code:ID"

    try:
        _, body = fetch_with_retry(
            "https://api.openalex.org/works",
            params=params,
            connect_timeout=3.5,
            read_timeout=6.5,
            max_retries=1,
        )
        data = json.loads(body)
        items = data.get("results", [])
        total_count = int((data.get("meta") or {}).get("count") or 0)
        results: List[SearchResult] = []
        for raw in items:
            title = clean_html(raw.get("title") or "")
            if not title:
                continue
            abstract = _reconstruct_abstract(raw.get("abstract_inverted_index"))
            authors = ", ".join(
                a.get("author", {}).get("display_name", "")
                for a in (raw.get("authorships") or [])[:8]
                if a.get("author", {}).get("display_name")
            )
            primary_loc = raw.get("primary_location") or {}
            source_obj = primary_loc.get("source") or {}
            venue = source_obj.get("display_name") or ""
            publisher = source_obj.get("host_organization_name") or ""
            doi_raw = raw.get("doi") or ""
            doi = doi_raw.replace("https://doi.org/", "").strip() if doi_raw else None
            url = primary_loc.get("landing_page_url") or doi_raw or raw.get("id") or ""
            if not url:
                continue
            pub_date = raw.get("publication_date") or (str(raw.get("publication_year")) if raw.get("publication_year") else "")
            language = (raw.get("language") or "").upper()
            meta_blob = f"{authors} {venue} {publisher}"
            rel, matched = compute_relevance(title, abstract, meta_blob, query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=abstract,
                    authors=authors,
                    venue=venue,
                    published_date=pub_date,
                    category=category,
                    url=url,
                    doi=doi,
                    publisher=publisher,
                    language=language,
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=str(raw.get("id") or ""),
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        has_more = (page * min(per_page, 100)) < total_count and len(items) > 0
        return results, SourceExecutionStatus(
            source_name=source_label,
            category=category,
            status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(items),
            parsed_items_count=len(items),
            relevant_count=len(results),
            supports_pagination=True,
            pagination_note=f"Page {page}, per-page {per_page}",
            elapsed_ms=elapsed,
            has_more=has_more,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
