from __future__ import annotations

import json
import time
from typing import List, Tuple

from modules.keyword_expansion import compute_relevance
from modules.models import (
    STATUS_NO_RELEVANT,
    STATUS_SUCCESS,
    SearchResult,
    SourceExecutionStatus,
)
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status


def search_europe_pmc(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    page_size: int = 35,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Europe PMC"
    params = {
        "query": query,
        "format": "json",
        "resultType": "lite",
        "page": page,
        "pageSize": min(page_size, 50),
    }
    try:
        _, body = fetch_with_retry(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params=params,
            connect_timeout=4.0,
            read_timeout=7.0,
            max_retries=1,
        )
        data = json.loads(body)
        items = data.get("resultList", {}).get("result", [])
        results: List[SearchResult] = []
        for raw in items:
            title = clean_html(raw.get("title") or "")
            if not title:
                continue
            abstract = clean_html(raw.get("abstractText") or "")
            authors = raw.get("authorString") or ""
            venue = raw.get("journalTitle") or raw.get("bookOrReportDetails", {}).get("publisher", "") or "Europe PMC"
            doi = raw.get("doi") or None
            pmid = raw.get("pmid") or ""
            pmcid = raw.get("pmcid") or ""
            if doi:
                url = f"https://doi.org/{doi}"
            elif pmcid:
                url = f"https://europepmc.org/article/PMC/{pmcid}"
            elif pmid:
                url = f"https://europepmc.org/article/MED/{pmid}"
            else:
                continue
            pub_date = raw.get("firstPublicationDate") or str(raw.get("pubYear") or "")
            language = (raw.get("language") or "EN").upper()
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
                    publisher="Europe PMC",
                    language=language,
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"epmc:{raw.get('id') or pmcid or pmid or url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        hit_count = int(data.get("hitCount") or 0)
        has_more = (page * min(page_size, 50)) < hit_count and len(items) > 0
        status = STATUS_SUCCESS if results else STATUS_NO_RELEVANT
        return results, SourceExecutionStatus(
            source_name=source_label,
            category=category,
            status=status,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(items),
            parsed_items_count=len(items),
            relevant_count=len(results),
            supports_pagination=True,
            pagination_note=f"Page {page}, pageSize {page_size} (lite)",
            elapsed_ms=elapsed,
            has_more=has_more,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
