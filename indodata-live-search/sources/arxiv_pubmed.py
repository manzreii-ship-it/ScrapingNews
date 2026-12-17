from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from typing import List, Tuple

from modules.keyword_expansion import compute_relevance
from modules.models import STATUS_NO_RELEVANT, STATUS_SUCCESS, SearchResult, SourceExecutionStatus
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status


def search_arxiv(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    max_results: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "arXiv"
    start = max(0, (page - 1) * max_results)
    params = {"search_query": f"all:{query}", "start": start, "max_results": min(max_results, 40)}
    try:
        _, body = fetch_with_retry(
            "https://export.arxiv.org/api/query",
            params=params,
            connect_timeout=4.0,
            read_timeout=7.5,
            max_retries=1,
        )
        root = ET.fromstring(body)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)
        results: List[SearchResult] = []
        for entry in entries:
            title = clean_html(entry.findtext("atom:title", default="", namespaces=ns))
            if not title:
                continue
            summary = clean_html(entry.findtext("atom:summary", default="", namespaces=ns))
            authors = ", ".join(
                a.findtext("atom:name", default="", namespaces=ns)
                for a in entry.findall("atom:author", ns)[:8]
            )
            url = entry.findtext("atom:id", default="", namespaces=ns).strip()
            pub_date = entry.findtext("atom:published", default="", namespaces=ns)[:10]
            if not url:
                continue
            rel, matched = compute_relevance(title, summary, authors, query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=summary,
                    authors=authors,
                    venue="arXiv Preprint",
                    published_date=pub_date,
                    category=category,
                    url=url,
                    doi=None,
                    publisher="Cornell University / arXiv",
                    language="EN",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"arxiv:{url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        return results, SourceExecutionStatus(
            source_name=source_label,
            category=category,
            status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(entries),
            parsed_items_count=len(entries),
            relevant_count=len(results),
            supports_pagination=True,
            pagination_note=f"Start {start}, max_results {max_results}",
            elapsed_ms=elapsed,
            has_more=len(entries) >= min(max_results, 40),
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)


def search_pubmed(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    retmax: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "PubMed"
    retstart = max(0, (page - 1) * retmax)
    try:
        _, search_body = fetch_with_retry(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            params={"db": "pubmed", "term": query, "retstart": retstart, "retmax": min(retmax, 50), "retmode": "json"},
            connect_timeout=3.5,
            read_timeout=6.5,
            max_retries=1,
        )
        esearch_res = json.loads(search_body).get("esearchresult", {})
        ids = esearch_res.get("idlist", [])
        total_pubmed = int(esearch_res.get("count") or 0)
        if not ids:
            return [], SourceExecutionStatus(
                source_name=source_label,
                category=category,
                status=STATUS_NO_RELEVANT,
                rss_stage="API",
                count=0,
                supports_pagination=True,
                pagination_note=f"retstart {retstart}",
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                has_more=False,
            )

        _, sum_body = fetch_with_retry(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
            params={"db": "pubmed", "id": ",".join(ids), "retmode": "json"},
            connect_timeout=3.5,
            read_timeout=6.5,
            max_retries=1,
        )
        sum_json = json.loads(sum_body).get("result", {})
        results: List[SearchResult] = []
        for pmid in ids:
            rec = sum_json.get(pmid)
            if not isinstance(rec, dict):
                continue
            title = clean_html(rec.get("title") or "")
            if not title:
                continue
            authors = ", ".join(a.get("name", "") for a in (rec.get("authors") or [])[:8] if a.get("name"))
            venue = rec.get("fulljournalname") or rec.get("source") or "PubMed"
            pub_date = rec.get("pubdate") or ""
            doi = None
            for aid in rec.get("articleids") or []:
                if aid.get("idtype") == "doi":
                    doi = aid.get("value")
                    break
            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            rel, matched = compute_relevance(title, "", f"{authors} {venue}", query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary="",
                    authors=authors,
                    venue=venue,
                    published_date=pub_date,
                    category=category,
                    url=url,
                    doi=doi,
                    publisher="National Library of Medicine",
                    language="EN",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"pmid:{pmid}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        return results, SourceExecutionStatus(
            source_name=source_label,
            category=category,
            status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(ids),
            parsed_items_count=len(ids),
            relevant_count=len(results),
            supports_pagination=True,
            pagination_note=f"retstart {retstart}, retmax {retmax}",
            elapsed_ms=elapsed,
            has_more=(retstart + len(ids)) < total_pubmed and len(ids) > 0,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)


def search_zenodo(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    size: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Zenodo"
    try:
        _, body = fetch_with_retry(
            "https://zenodo.org/api/records",
            params={"q": query, "page": page, "size": min(size, 50)},
            connect_timeout=3.5,
            read_timeout=6.5,
            max_retries=1,
        )
        hits = json.loads(body).get("hits", {}).get("hits", [])
        results: List[SearchResult] = []
        for raw in hits:
            meta = raw.get("metadata") or {}
            title = clean_html(meta.get("title") or "")
            if not title:
                continue
            summary = clean_html(meta.get("description") or "")
            authors = ", ".join(c.get("name", "") for c in (meta.get("creators") or [])[:8] if c.get("name"))
            doi = meta.get("doi") or raw.get("doi") or None
            url = (raw.get("links") or {}).get("html") or (f"https://doi.org/{doi}" if doi else "")
            if not url:
                continue
            pub_date = meta.get("publication_date") or ""
            journal = (meta.get("journal") or {}).get("title") or "Zenodo Repository"
            rel, matched = compute_relevance(title, summary, f"{authors} {journal}", query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=summary,
                    authors=authors,
                    venue=journal,
                    published_date=pub_date,
                    category=category,
                    url=url,
                    doi=doi,
                    publisher="CERN / Zenodo",
                    language=(meta.get("language") or "EN").upper(),
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"zenodo:{raw.get('id') or doi or url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        return results, SourceExecutionStatus(
            source_name=source_label,
            category=category,
            status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(hits),
            parsed_items_count=len(hits),
            relevant_count=len(results),
            supports_pagination=True,
            pagination_note=f"Page {page}, size {size}",
            elapsed_ms=elapsed,
            has_more=len(hits) >= min(size, 50),
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)


def search_openaire(
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int = 1,
    size: int = 25,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "OpenAIRE"
    try:
        _, body = fetch_with_retry(
            "https://api.openaire.eu/search/publications",
            params={"keywords": query, "format": "json", "page": page, "size": min(size, 50)},
            connect_timeout=4.0,
            read_timeout=7.5,
            max_retries=1,
        )
        data = json.loads(body)
        raw_list = (data.get("response") or {}).get("results", {}).get("result") or []
        items = raw_list if isinstance(raw_list, list) else [raw_list]
        results: List[SearchResult] = []
        for entry in items:
            res_obj = ((entry.get("metadata") or {}).get("oaf:entity") or {}).get("oaf:result") or {}
            title_raw = res_obj.get("title")
            if isinstance(title_raw, list):
                title_raw = title_raw[0]
            title = clean_html(title_raw.get("$") if isinstance(title_raw, dict) else title_raw)
            if not title:
                continue
            desc_raw = res_obj.get("description")
            if isinstance(desc_raw, list):
                desc_raw = desc_raw[0]
            summary = clean_html(desc_raw.get("$") if isinstance(desc_raw, dict) else desc_raw)
            creators_raw = res_obj.get("creator") or []
            if not isinstance(creators_raw, list):
                creators_raw = [creators_raw]
            authors = ", ".join(
                clean_html(c.get("$") if isinstance(c, dict) else c)
                for c in creators_raw[:6]
            )
            pub_raw = res_obj.get("dateofacceptance")
            pub_date = clean_html(pub_raw.get("$") if isinstance(pub_raw, dict) else pub_raw)
            pub_org = res_obj.get("publisher")
            publisher = clean_html(pub_org.get("$") if isinstance(pub_org, dict) else pub_org) or "OpenAIRE"
            pid_raw = res_obj.get("pid") or []
            if not isinstance(pid_raw, list):
                pid_raw = [pid_raw]
            doi = None
            for p in pid_raw:
                if isinstance(p, dict) and p.get("@classid") == "doi" and p.get("$"):
                    doi = clean_html(p.get("$"))
                    break
            url = f"https://doi.org/{doi}" if doi else ""
            if not url:
                continue
            rel, matched = compute_relevance(title, summary, f"{authors} {publisher}", query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=summary,
                    authors=authors,
                    venue=publisher,
                    published_date=pub_date,
                    category=category,
                    url=url,
                    doi=doi,
                    publisher=publisher,
                    language="EN",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"openaire:{doi or url}",
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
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
            pagination_note=f"Page {page}, size {size}",
            elapsed_ms=elapsed,
            has_more=len(items) >= min(size, 50),
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
