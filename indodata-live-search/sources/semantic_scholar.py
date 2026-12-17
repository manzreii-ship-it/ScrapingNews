from __future__ import annotations

import json
import time
from typing import List, Tuple

from modules.keyword_expansion import compute_relevance
from modules.models import STATUS_NO_RELEVANT, STATUS_SUCCESS, SearchResult, SourceExecutionStatus
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status


def search_semantic_scholar(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    limit: int = 30,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Semantic Scholar"
    offset = max(0, (page - 1) * limit)
    params = {
        "query": query,
        "offset": offset,
        "limit": min(limit, 50),
        "fields": "title,abstract,authors,venue,year,publicationDate,externalIds,url,journal",
    }
    try:
        _, body = fetch_with_retry(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params=params,
            connect_timeout=3.5,
            read_timeout=6.5,
            max_retries=0,
        )
        data = json.loads(body)
        items = data.get("data", [])
        results: List[SearchResult] = []
        for raw in items:
            title = clean_html(raw.get("title") or "")
            if not title:
                continue
            abstract = clean_html(raw.get("abstract") or "")
            authors = ", ".join(a.get("name", "") for a in (raw.get("authors") or [])[:8] if a.get("name"))
            journal_obj = raw.get("journal") or {}
            venue = raw.get("venue") or journal_obj.get("name") or ""
            ext_ids = raw.get("externalIds") or {}
            doi = ext_ids.get("DOI") or None
            url = raw.get("url") or (f"https://doi.org/{doi}" if doi else "")
            if not url:
                continue
            pub_date = raw.get("publicationDate") or (str(raw.get("year")) if raw.get("year") else "")
            rel, matched = compute_relevance(title, abstract, f"{authors} {venue}", query, expanded_terms)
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
                    publisher="",
                    language="EN",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"s2:{raw.get('paperId') or url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        has_more = (data.get("next") is not None) or (len(items) >= min(limit, 50))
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
            pagination_note=f"Offset {offset}, limit {limit}",
            elapsed_ms=elapsed,
            has_more=has_more,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
