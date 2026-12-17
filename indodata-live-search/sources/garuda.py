from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple
from urllib.parse import urljoin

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
from modules.source_reliability import SOURCE_MONITOR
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
    source_label = "GARUDA Kemdikbud"
    try:
        _, html = fetch_with_retry(
            "https://garuda.kemdikbud.go.id/documents",
            params={"q": query, "page": page},
            connect_timeout=3.0,
            read_timeout=4.5,
            max_retries=0,
            source_key=source_label,
        )
        soup = BeautifulSoup(html, "html.parser")
        results: List[SearchResult] = []
        raw_nodes = soup.select(".article-item, .document-item, article")[:30]
        for article in raw_nodes:
            title_el = article.select_one("a.title-article, h4 a, h3 a, a")
            if not title_el:
                continue
            title = clean_html(title_el.get_text(" ", strip=True))
            href = (title_el.get("href") or "").strip()
            if href and href.startswith("/"):
                href = f"https://garuda.kemdikbud.go.id{href}"
            if not title or not href:
                continue
            abstract_el = article.select_one(".abstract-article, p")
            abstract = clean_html(abstract_el.get_text(" ", strip=True)) if abstract_el else ""
            author_el = article.select_one(".author-article, .authors")
            authors = clean_html(author_el.get_text(" ", strip=True)) if author_el else ""
            pub_raw = clean_html(article.get_text(" ", strip=True))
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
                    year=extract_year(pub_raw),
                    result_id=f"garuda:{href}",
                    raw_metadata={"country_code": "ID", "institution": "Kemdikbud RI"},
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


def search_sinta(
    query: str,
    expanded_terms: List[str],
    category: str = "JURNAL",
    page: int = 1,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "SINTA Kemdikbud"
    try:
        _, html = fetch_with_retry(
            "https://sinta.kemdikbud.go.id/journals",
            params={"q": query, "page": page},
            connect_timeout=3.0,
            read_timeout=4.5,
            max_retries=0,
            source_key=source_label,
            headers={"User-Agent": "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)"},
        )
        soup = BeautifulSoup(html, "html.parser")
        results: List[SearchResult] = []
        raw_nodes = soup.select(".list-item, .journal-item, .card, article")[:30]
        for node in raw_nodes:
            a_el = node.select_one("a[href*='/journals/profile/'], .affil-name a, h4 a, h3 a, a")
            if not a_el:
                continue
            title = clean_html(a_el.get_text(" ", strip=True))
            href = urljoin("https://sinta.kemdikbud.go.id", (a_el.get("href") or "").strip())
            if not title or len(title) < 4 or not href or "sinta.kemdikbud.go.id" not in href:
                continue
            aff_el = node.select_one(".affil-abbrev, .affil-loc, .text-muted, p")
            aff = clean_html(aff_el.get_text(" ", strip=True)) if aff_el else "SINTA Kemdikbud"
            pub_raw = clean_html(node.get_text(" ", strip=True))
            rel, matched = compute_relevance(title, aff, pub_raw, query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=f"Jurnal terakreditasi SINTA ({aff}).",
                    authors="",
                    venue=title,
                    published_date="",
                    category=category,
                    url=href,
                    doi=None,
                    publisher=aff or "SINTA Kemdikbud",
                    language="ID",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_raw),
                    result_id=f"sinta:{href}",
                    raw_metadata={"country_code": "ID", "institution": "Kemdikbud RI"},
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
            has_more=len(raw_nodes) >= 10,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)


def search_neliti(
    query: str,
    expanded_terms: List[str],
    category: str = "JURNAL",
    page: int = 1,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Neliti Indonesia"
    try:
        _, html = fetch_with_retry(
            "https://www.neliti.com/id/search",
            params={"q": query, "page": page},
            connect_timeout=3.0,
            read_timeout=5.0,
            max_retries=0,
            source_key=source_label,
        )
        soup = BeautifulSoup(html, "html.parser")
        results: List[SearchResult] = []
        raw_nodes = soup.select(".search-result, .publication-item, article")[:30]
        for node in raw_nodes:
            a_el = node.select_one("a[href*='publications'], h3 a, h2 a, a")
            if not a_el:
                continue
            title = clean_html(a_el.get_text(" ", strip=True))
            href = urljoin("https://www.neliti.com", (a_el.get("href") or "").strip())
            if not title or not href:
                continue
            summ_el = node.select_one("p, .abstract")
            summary = clean_html(summ_el.get_text(" ", strip=True)) if summ_el else ""
            pub_raw = clean_html(node.get_text(" ", strip=True))
            rel, matched = compute_relevance(title, summary, pub_raw, query, expanded_terms)
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=summary,
                    authors="",
                    venue="Neliti Repositori Riset Indonesia",
                    published_date="",
                    category=category,
                    url=href,
                    doi=None,
                    publisher="Neliti Indonesia",
                    language="ID",
                    source_name=source_label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_raw),
                    result_id=f"neliti:{href}",
                    raw_metadata={"country_code": "ID", "institution": "Neliti Indonesia"},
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


def _fetch_one_oai_endpoint(
    label: str,
    institution: str,
    base_url: str,
    query: str,
    expanded_terms: List[str],
    category: str,
) -> Tuple[List[SearchResult], int, int, str, bool]:
    try:
        _, xml_text = fetch_with_retry(
            base_url,
            params={"verb": "ListRecords", "metadataPrefix": "oai_dc"},
            connect_timeout=3.5,
            read_timeout=5.5,
            max_retries=0,
            source_key=label,
            cache_ttl_sec=120.0,
        )
        root = ET.fromstring(xml_text)
        ns = {
            "oai": "http://www.openarchives.org/OAI/2.0/",
            "dc": "http://purl.org/dc/elements/1.1/",
        }
        recs = root.findall(".//oai:record", ns)
        raw_count = len(recs)
        parsed_count = 0
        out: List[SearchResult] = []
        for rec in recs:
            title = clean_html(rec.findtext(".//dc:title", default="", namespaces=ns))
            if not title:
                continue
            parsed_count += 1
            summary = clean_html(rec.findtext(".//dc:description", default="", namespaces=ns))
            creators = [clean_html(c.text) for c in rec.findall(".//dc:creator", ns) if c.text]
            authors = ", ".join(creators[:6])
            pub_date = rec.findtext(".//dc:date", default="", namespaces=ns)[:10]
            publisher = clean_html(rec.findtext(".//dc:publisher", default=institution, namespaces=ns)) or institution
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
            rel, matched = compute_relevance(
                title,
                summary,
                f"{authors} {publisher} {institution}",
                query,
                expanded_terms,
            )
            if rel < 8.0:
                continue
            out.append(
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
                    source_name=label,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"idoai:{url}",
                    raw_metadata={"country_code": "ID", "institution": institution},
                )
            )
        return out, raw_count, parsed_count, "", False
    except SourceTimeoutError as exc:
        return [], 0, 0, f"{label}: {exc}", True
    except Exception as exc:
        return [], 0, 0, f"{label}: {exc}", False


def search_indonesian_university_oai(
    query: str,
    expanded_terms: List[str],
    category: str = "JURNAL",
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Repository & Jurnal Universitas Indonesia (OAI)"
    endpoints = SOURCE_MONITOR.rank_sources(
        [
            ("UI ScholarHub", "Universitas Indonesia", "https://scholarhub.ui.ac.id/do/oai/"),
            ("ITB Journals", "Institut Teknologi Bandung", "https://journals.itb.ac.id/index.php/index/oai"),
            ("IPB Journal OAI", "Institut Pertanian Bogor", "https://journal.ipb.ac.id/index.php/index/oai"),
            ("UNDIP E-Journal OAI", "Universitas Diponegoro", "https://ejournal.undip.ac.id/index.php/index/oai"),
            ("UB Journal OAI", "Universitas Brawijaya", "https://jurnal.ub.ac.id/index.php/index/oai"),
            ("BRIN E-Journal OAI", "Badan Riset dan Inovasi Nasional", "https://ejournal.brin.go.id/index.php/index/oai"),
            (
                "Telkom University OpenLibrary",
                "Telkom University",
                "https://openlibrarypublications.telkomuniversity.ac.id/index.php/index/oai",
            ),
        ],
        key_fn=lambda item: item[0],
    )
    results: List[SearchResult] = []
    errors: List[str] = []
    raw_total = 0
    parsed_total = 0
    had_timeout = False

    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = [
            pool.submit(_fetch_one_oai_endpoint, label, inst, base_url, query, expanded_terms, category)
            for label, inst, base_url in endpoints
        ]
        for fut in as_completed(futs):
            res, r_cnt, p_cnt, err_msg, is_to = fut.result()
            results.extend(res)
            raw_total += r_cnt
            parsed_total += p_cnt
            if err_msg:
                errors.append(err_msg)
            if is_to:
                had_timeout = True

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
        pagination_note="OAI-PMH repositori & jurnal perguruan tinggi Indonesia",
        elapsed_ms=elapsed,
        has_more=False,
    )
