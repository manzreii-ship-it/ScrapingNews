from __future__ import annotations

import json
import time
from typing import List, Tuple

from modules.date_filter import get_rolling_seven_year_cutoff_iso
from modules.keyword_expansion import compute_relevance
from modules.models import STATUS_NO_RELEVANT, STATUS_SUCCESS, SearchResult, SourceExecutionStatus
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status


def _format_crossref_date(item: dict) -> str:
    for key in ("published-print", "published-online", "issued", "created"):
        part = item.get(key, {})
        parts = part.get("date-parts", [])
        if parts and isinstance(parts[0], list) and parts[0]:
            nums = [str(x).zfill(2) for x in parts[0][:3]]
            if len(nums) == 1:
                return nums[0]
            if len(nums) == 2:
                return f"{nums[0]}-{nums[1]}"
            return f"{nums[0]}-{nums[1]}-{nums[2]}"
    return ""


def search_crossref(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    rows: int = 40,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Crossref"
    offset = max(0, (page - 1) * rows)
    cutoff_iso = get_rolling_seven_year_cutoff_iso()
    params = {
        "query": query,
        "rows": min(rows, 100),
        "offset": offset,
        "mailto": "indodata.search@gmail.com",
        "filter": (
            f"type:journal-article,from-pub-date:{cutoff_iso}"
            if category == "JURNAL"
            else f"from-pub-date:{cutoff_iso}"
        ),
    }

    try:
        _, body = fetch_with_retry(
            "https://api.crossref.org/works",
            params=params,
            connect_timeout=4.5,
            read_timeout=9.0,
            max_retries=1,
        )
        data = json.loads(body)
        msg = data.get("message", {})
        items = msg.get("items", [])
        total_results = int(msg.get("total-results") or 0)
        results: List[SearchResult] = []
        for raw in items:
            titles = raw.get("title") or []
            title = clean_html(titles[0]) if titles else ""
            if not title:
                continue
            abstract = clean_html(raw.get("abstract") or "")
            authors_list = []
            for a in (raw.get("author") or [])[:8]:
                full = " ".join(filter(None, [a.get("given", ""), a.get("family", "")])).strip()
                if full:
                    authors_list.append(full)
            authors = ", ".join(authors_list)
            container = raw.get("container-title") or []
            venue = clean_html(container[0]) if container else ""
            doi = raw.get("DOI") or None
            url = raw.get("URL") or (f"https://doi.org/{doi}" if doi else "")
            if not url:
                continue
            pub_date = _format_crossref_date(raw)
            publisher = raw.get("publisher") or ""
            language = (raw.get("language") or "").upper()
            meta_blob = f"{authors} {venue} {publisher} {raw.get('type', '')}"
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
                    result_id=f"crossref:{doi or url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        has_more = (offset + len(items)) < total_results and len(items) > 0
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
            pagination_note=f"Offset {offset}, rows {rows}",
            elapsed_ms=elapsed,
            has_more=has_more,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
