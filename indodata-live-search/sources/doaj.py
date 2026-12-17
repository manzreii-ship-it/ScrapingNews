from __future__ import annotations

import json
import time
from typing import List, Tuple
from urllib.parse import quote

from modules.keyword_expansion import compute_relevance
from modules.models import STATUS_NO_RELEVANT, STATUS_SUCCESS, SearchResult, SourceExecutionStatus
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status


def search_doaj(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    page_size: int = 40,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "DOAJ"
    encoded_q = quote(query, safe="")
    url = f"https://doaj.org/api/search/articles/{encoded_q}"
    params = {"page": page, "pageSize": min(page_size, 100)}
    try:
        _, body = fetch_with_retry(url, params=params, connect_timeout=4.0, read_timeout=7.5, max_retries=1)
        data = json.loads(body)
        items = data.get("results", [])
        results: List[SearchResult] = []
        for raw in items:
            bib = raw.get("bibjson") or {}
            title = clean_html(bib.get("title") or "")
            if not title:
                continue
            abstract = clean_html(bib.get("abstract") or "")
            authors = ", ".join(a.get("name", "") for a in (bib.get("author") or [])[:8] if a.get("name"))
            journal = bib.get("journal") or {}
            venue = journal.get("title") or ""
            publisher = journal.get("publisher") or ""
            langs = journal.get("language") or []
            language = ", ".join(langs[:2]) if isinstance(langs, list) else str(langs)
            doi = None
            for ident in bib.get("identifier") or []:
                if ident.get("type") == "doi" and ident.get("id"):
                    doi = ident.get("id")
                    break
            link_url = ""
            for lnk in bib.get("link") or []:
                if lnk.get("url"):
                    link_url = lnk.get("url")
                    break
            if not link_url and doi:
                link_url = f"https://doi.org/{doi}"
            if not link_url:
                continue
            year_val = str(bib.get("year") or "")
            month_val = str(bib.get("month") or "").zfill(2) if bib.get("month") else ""
            pub_date = f"{year_val}-{month_val}" if year_val and month_val else year_val
            meta_blob = f"{authors} {venue} {publisher} {' '.join(bib.get('keywords') or [])}"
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
                    url=link_url,
                    doi=doi,
                    publisher=publisher,
                    language=language.upper(),
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"doaj:{raw.get('id') or doi or link_url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        has_more = bool(data.get("next")) or (len(items) >= min(page_size, 100))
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
            pagination_note=f"Page {page}, pageSize {page_size}",
            elapsed_ms=elapsed,
            has_more=has_more,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
