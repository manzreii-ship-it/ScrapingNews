from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from typing import List, Tuple

from bs4 import BeautifulSoup

from modules.keyword_expansion import compute_relevance
from modules.models import (
    STATUS_CONNECTION_ERROR,
    STATUS_NO_RELEVANT,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
    SearchResult,
    SourceExecutionStatus,
)
from sources.http_utils import (
    SourceTimeoutError,
    clean_html,
    extract_year,
    fetch_with_retry,
    make_error_status,
)


def search_garuda(
    query: str,
    expanded_terms: List[str],
    category: str = "JURNAL",
    page: int = 1,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "GARUDA"
    try:
        _, html = fetch_with_retry(
            "https://garuda.kemdikbud.go.id/documents",
            params={"q": query, "page": page},
            connect_timeout=3.0,
            read_timeout=4.0,
            max_retries=0,
        )
        soup = BeautifulSoup(html, "html.parser")
        results: List[SearchResult] = []
        raw_nodes = soup.select(".article-item, .document-item, article")[:30]
        for article in raw_nodes:
            title_el = article.select_one("a.title-article, h4 a, h3 a, a")
            if not title_el:
                continue
            title = clean_html(title_el.get_text(" ", strip=True))
            href = title_el.get("href") or ""
            if href and href.startswith("/"):
                href = f"https://garuda.kemdikbud.go.id{href}"
            if not title or not href:
                continue
            abstract_el = article.select_one(".abstract-article, p")
            abstract = clean_html(abstract_el.get_text(" ", strip=True)) if abstract_el else ""
            author_el = article.select_one(".author-article, .authors")
            authors = clean_html(author_el.get_text(" ", strip=True)) if author_el else ""
            rel, matched = compute_relevance(title, abstract, authors, query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=abstract,
                    authors=authors,
                    venue="Portal GARUDA Kemdikbud",
                    published_date="",
                    category=category,
                    url=href,
                    doi=None,
                    publisher="GARUDA Kemdikbud",
                    language="ID",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=None,
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        return results, SourceExecutionStatus(
            source_name=source_label,
            category=category,
            status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(raw_nodes),
            parsed_items_count=len(raw_nodes),
            relevant_count=len(results),
            supports_pagination=True,
            pagination_note=f"Page {page}",
            elapsed_ms=elapsed,
            has_more=len(raw_nodes) > 0,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)


def search_indonesian_university_oai(
    query: str,
    expanded_terms: List[str],
    category: str = "JURNAL",
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Jurnal Universitas ID (OAI)"
    endpoints = [
        ("UI ScholarHub", "https://scholarhub.ui.ac.id/do/oai/"),
        ("Jurnal UGM", "https://jurnal.ugm.ac.id/index/oai"),
    ]
    results: List[SearchResult] = []
    errors: List[str] = []
    raw_total = 0
    parsed_total = 0
    had_timeout = False

    for label, base_url in endpoints:
        try:
            _, xml_text = fetch_with_retry(
                base_url,
                params={"verb": "ListRecords", "metadataPrefix": "oai_dc"},
                connect_timeout=3.5,
                read_timeout=6.0,
                max_retries=0,
            )
            root = ET.fromstring(xml_text)
            ns = {
                "oai": "http://www.openarchives.org/OAI/2.0/",
                "dc": "http://purl.org/dc/elements/1.1/",
            }
            recs = root.findall(".//oai:record", ns)
            raw_total += len(recs)
            for rec in recs:
                title = clean_html(rec.findtext(".//dc:title", default="", namespaces=ns))
                if not title:
                    continue
                parsed_total += 1
                summary = clean_html(rec.findtext(".//dc:description", default="", namespaces=ns))
                creators = [clean_html(c.text) for c in rec.findall(".//dc:creator", ns) if c.text]
                authors = ", ".join(creators[:6])
                pub_date = rec.findtext(".//dc:date", default="", namespaces=ns)[:10]
                publisher = clean_html(rec.findtext(".//dc:publisher", default=label, namespaces=ns))
                lang = (rec.findtext(".//dc:language", default="ID", namespaces=ns) or "ID").upper()
                url = ""
                doi = None
                for ident in rec.findall(".//dc:identifier", ns):
                    txt = (ident.text or "").strip()
                    if txt.startswith("http"):
                        url = txt
                    if "10." in txt and "/" in txt and not doi:
                        doi = txt.replace("https://doi.org/", "").replace("http://doi.org/", "")
                if not url:
                    continue
                rel, matched = compute_relevance(title, summary, f"{authors} {publisher}", query, expanded_terms)
                if rel < 10.0:
                    continue
                results.append(
                    SearchResult(
                        title=title,
                        summary=summary,
                        authors=authors,
                        venue=label,
                        published_date=pub_date,
                        category=category,
                        url=url,
                        doi=doi,
                        publisher=publisher,
                        language=lang,
                        source_name=source_label,
                        relevance_score=rel,
                        matched_terms=matched,
                        year=extract_year(pub_date),
                    )
                )
        except SourceTimeoutError as exc:
            had_timeout = True
            errors.append(f"{label}: {exc}")
        except Exception as exc:
            errors.append(f"{label}: {exc}")

    elapsed = int((time.monotonic() - t0) * 1000)
    if results:
        status = STATUS_SUCCESS
    elif parsed_total > 0:
        status = STATUS_NO_RELEVANT
    elif had_timeout:
        status = STATUS_TIMEOUT
    elif len(errors) == len(endpoints):
        status = STATUS_CONNECTION_ERROR
    else:
        status = STATUS_NO_RELEVANT

    return results, SourceExecutionStatus(
        source_name=source_label,
        category=category,
        status=status,
        rss_stage="API",
        count=len(results),
        raw_items_received=raw_total,
        parsed_items_count=parsed_total,
        relevant_count=len(results),
        error_message="; ".join(errors),
        supports_pagination=False,
        pagination_note="OAI-PMH batch terbaru (tanpa offset halaman)",
        elapsed_ms=elapsed,
        has_more=False,
    )
