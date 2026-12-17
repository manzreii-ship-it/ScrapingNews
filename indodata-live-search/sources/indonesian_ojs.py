from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Tuple
from urllib.parse import quote, urlparse

import feedparser
from bs4 import BeautifulSoup

from modules.indonesia_validator import validate_indonesian_source
from modules.keyword_expansion import build_query_batches, compute_relevance
from modules.models import (
    CATEGORY_ARTICLE,
    CATEGORY_JOURNAL,
    STATUS_NO_RELEVANT,
    STATUS_SUCCESS,
    SearchResult,
    SourceExecutionStatus,
)
from modules.source_reliability import SOURCE_MONITOR
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status

INDONESIAN_OJS_PORTALS: List[Dict[str, str]] = [
    {
        "name": "BRIN E-Journal",
        "institution": "Badan Riset dan Inovasi Nasional (BRIN)",
        "url": "https://ejournal.brin.go.id/index.php/index/search/search",
    },
    {
        "name": "UNDIP E-Journal",
        "institution": "Universitas Diponegoro",
        "url": "https://ejournal.undip.ac.id/index.php/index/search/search",
    },
    {
        "name": "IPB Journal",
        "institution": "Institut Pertanian Bogor (IPB University)",
        "url": "https://journal.ipb.ac.id/index.php/index/search/search",
    },
    {
        "name": "UNS Jurnal",
        "institution": "Universitas Sebelas Maret",
        "url": "https://jurnal.uns.ac.id/index/search/search",
    },
    {
        "name": "UMM E-Journal",
        "institution": "Universitas Muhammadiyah Malang",
        "url": "https://ejournal.umm.ac.id/index.php/index/search/search",
    },
    {
        "name": "UNY Journal",
        "institution": "Universitas Negeri Yogyakarta",
        "url": "https://journal.uny.ac.id/index.php/index/search/search",
    },
    {
        "name": "UII Journal",
        "institution": "Universitas Islam Indonesia",
        "url": "https://journal.uii.ac.id/index.php/index/search/search",
    },
    {
        "name": "UIN Jakarta Journal",
        "institution": "UIN Syarif Hidayatullah Jakarta",
        "url": "https://journal.uinjkt.ac.id/index.php/index/search/search",
    },
    {
        "name": "UNHAS Journal",
        "institution": "Universitas Hasanuddin",
        "url": "https://journal.unhas.ac.id/index.php/index/search/search",
    },
    {
        "name": "USU TALENTA Journal",
        "institution": "Universitas Sumatera Utara",
        "url": "https://talenta.usu.ac.id/index/search/search",
    },
    {
        "name": "UNAND Jurnal Kesehatan",
        "institution": "Universitas Andalas",
        "url": "https://jurnal.fk.unand.ac.id/index.php/jka/search/search",
    },
]

INDONESIAN_INSTITUTION_FEEDS: List[Dict[str, str]] = [
    {
        "name": "Berita UGM",
        "institution": "Universitas Gadjah Mada",
        "url": "https://ugm.ac.id/id/feed/",
    },
    {
        "name": "Berita UNDIP",
        "institution": "Universitas Diponegoro",
        "url": "https://www.undip.ac.id/feed",
    },
    {
        "name": "Prasetya UB",
        "institution": "Universitas Brawijaya",
        "url": "https://prasetya.ub.ac.id/feed/",
    },
    {
        "name": "Artikel UII",
        "institution": "Universitas Islam Indonesia",
        "url": "https://www.uii.ac.id/feed/",
    },
    {
        "name": "Artikel Telkom University",
        "institution": "Telkom University",
        "url": "https://telkomuniversity.ac.id/feed/",
    },
]


def _extract_ojs_date_from_text(text: str) -> str:
    if not text:
        return ""
    m_iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if m_iso:
        return m_iso.group(1)
    m_ym = re.search(r"\b(20\d{2}-\d{2})\b", text)
    if m_ym:
        return m_ym.group(1)
    m_y = re.search(r"\b(20\d{2}|19\d{2})\b", text)
    return m_y.group(1) if m_y else ""


def _parse_ojs_html(
    html_text: str,
    portal_name: str,
    institution: str,
    query: str,
    expanded_terms: List[str],
    category: str,
) -> Tuple[List[SearchResult], int]:
    soup = BeautifulSoup(html_text, "html.parser")
    results: List[SearchResult] = []
    parsed_count = 0
    seen_urls: set[str] = set()

    # Format 1: OJS 3 standard (.obj_article_summary)
    ojs3_cards = soup.select(".obj_article_summary")
    for card in ojs3_cards:
        a_tag = card.select_one(".title a[href*='article/view']") or card.select_one("a[href*='article/view']")
        if not a_tag:
            continue
        href = (a_tag.get("href") or "").strip()
        title = clean_html(a_tag.get_text(" ", strip=True))
        if not title or not href or href in seen_urls:
            continue
        seen_urls.add(href)
        parsed_count += 1

        authors_el = card.select_one(".authors")
        authors = clean_html(authors_el.get_text(" ", strip=True)) if authors_el else ""
        pub_el = card.select_one(".published")
        pub_raw = clean_html(pub_el.get_text(" ", strip=True)) if pub_el else ""
        pub_date = _extract_ojs_date_from_text(pub_raw) or _extract_ojs_date_from_text(card.get_text(" ", strip=True))
        sub_el = card.select_one(".subtitle")
        venue = clean_html(sub_el.get_text(" ", strip=True)) if sub_el else portal_name

        rel, matched = compute_relevance(
            title,
            "",
            f"{authors} {venue} {institution} {href}",
            query,
            expanded_terms,
        )
        if rel <= 0.0:
            continue
        results.append(
            SearchResult(
                title=title,
                summary=f"Publikasi ilmiah dari {institution} ({venue}).",
                authors=authors,
                venue=venue,
                published_date=pub_date,
                category=category,
                url=href,
                doi=None,
                publisher=institution,
                language="ID",
                source_name=portal_name,
                relevance_score=rel,
                matched_terms=matched,
                year=extract_year(pub_date),
                result_id=f"ojs:{href}",
                raw_metadata={"country_code": "ID", "institution": institution},
            )
        )

    # Format 2: OJS Bootstrap theme (.article-summary.media, e.g. UII)
    if not ojs3_cards:
        bs_cards = soup.select(".article-summary, .article_summary")
        for card in bs_cards:
            a_tag = card.select_one("a.article_name[href*='article/view']") or card.select_one("a[href*='article/view']")
            if not a_tag:
                continue
            href = (a_tag.get("href") or "").strip()
            title = clean_html(a_tag.get_text(" ", strip=True))
            if not title or not href or href in seen_urls:
                continue
            seen_urls.add(href)
            parsed_count += 1

            block_text = clean_html(card.get_text(" ", strip=True))
            pub_date = _extract_ojs_date_from_text(block_text)
            auth_el = card.select_one(".authors, .author")
            authors = clean_html(auth_el.get_text(" ", strip=True)) if auth_el else ""
            j_el = card.select_one("a[href*='/issue/'], a[href*='/index.php/']")
            venue = clean_html(j_el.get_text(" ", strip=True)) if j_el else portal_name

            rel, matched = compute_relevance(
                title,
                "",
                f"{authors} {venue} {institution} {href}",
                query,
                expanded_terms,
            )
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=f"Publikasi ilmiah dari {institution} ({venue}).",
                    authors=authors,
                    venue=venue,
                    published_date=pub_date,
                    category=category,
                    url=href,
                    doi=None,
                    publisher=institution,
                    language="ID",
                    source_name=portal_name,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"ojs:{href}",
                    raw_metadata={"country_code": "ID", "institution": institution},
                )
            )

    # Format 3: OJS 2 table layout (UNDIP, UNS)
    if not results and parsed_count == 0:
        rows = soup.select("table.listing tr, #results table tr")
        for idx, tr in enumerate(rows):
            a_tag = tr.select_one("a[href*='article/view']")
            if not a_tag:
                continue
            href = (a_tag.get("href") or "").strip()
            # Prefer abstract link over PDF link (avoid /article/view/<id>/<galley>)
            m_base = re.match(r"^(https?://[^/]+/.*/article/view/\d+)", href)
            if m_base:
                href = m_base.group(1)
            if not href or href in seen_urls:
                continue

            # Title row in OJS 2 is either current row or immediately following row
            row_text = clean_html(tr.get_text(" ", strip=True))
            issue_el = tr.select_one("a[href*='issue/view']")
            journal_el = None
            for a in tr.select("a"):
                ahref = a.get("href") or ""
                if "/index.php/" in ahref and "article/view" not in ahref and "issue/view" not in ahref:
                    journal_el = a
                    break
            venue = clean_html(journal_el.get_text(" ", strip=True)) if journal_el else portal_name
            pub_date = _extract_ojs_date_from_text(issue_el.get_text(" ", strip=True) if issue_el else row_text)

            title = ""
            authors = ""
            if idx + 1 < len(rows):
                next_tr = rows[idx + 1]
                tds = next_tr.select("td")
                if tds and not next_tr.select_one("a[href*='article/view']"):
                    raw_title_td = clean_html(tds[0].get_text(" ", strip=True))
                    p_auth = tds[0].select_one("p")
                    if p_auth:
                        authors = clean_html(p_auth.get_text(" ", strip=True))
                        raw_title_td = raw_title_td.replace(authors, "").strip()
                    title = raw_title_td

            if not title:
                # Fallback for UNS 4-column OJS 2 layout where title is in <td> of the same <tr>
                tds_same = tr.select("td")
                if len(tds_same) >= 3:
                    cand = clean_html(tds_same[2].get_text(" ", strip=True))
                    if cand and len(cand) > 12:
                        title = cand
                if not authors and idx + 1 < len(rows):
                    authors = clean_html(rows[idx + 1].get_text(" ", strip=True))

            if not title or len(title) < 8:
                continue
            seen_urls.add(href)
            parsed_count += 1

            rel, matched = compute_relevance(
                title,
                "",
                f"{authors} {venue} {institution} {href}",
                query,
                expanded_terms,
            )
            if rel <= 0.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=f"Publikasi ilmiah dari {institution} ({venue}).",
                    authors=authors,
                    venue=venue,
                    published_date=pub_date,
                    category=category,
                    url=href,
                    doi=None,
                    publisher=institution,
                    language="ID",
                    source_name=portal_name,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    result_id=f"ojs:{href}",
                    raw_metadata={"country_code": "ID", "institution": institution},
                )
            )

    return results, parsed_count


def _search_single_ojs_portal(
    portal: Dict[str, str],
    query: str,
    expanded_terms: List[str],
    category: str,
    page: int,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    name = portal["name"]
    institution = portal["institution"]
    url = portal["url"]
    try:
        _, html_text = fetch_with_retry(
            url,
            params={"query": query, "searchPage": page},
            connect_timeout=3.5,
            read_timeout=6.0,
            max_retries=1,
            source_key=name,
            headers={"User-Agent": "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)"},
        )
        items, parsed_count = _parse_ojs_html(
            html_text,
            portal_name=name,
            institution=institution,
            query=query,
            expanded_terms=expanded_terms,
            category=category,
        )
        elapsed = int((time.monotonic() - t0) * 1000)
        return items, SourceExecutionStatus(
            source_name=name,
            category=category,
            status=STATUS_SUCCESS if items else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(items),
            raw_items_received=parsed_count,
            parsed_items_count=parsed_count,
            relevant_count=len(items),
            supports_pagination=True,
            pagination_note=f"searchPage {page}",
            elapsed_ms=elapsed,
            has_more=parsed_count >= 10,
        )
    except Exception as exc:
        return [], make_error_status(name, category, exc, int((time.monotonic() - t0) * 1000), True)


def search_indonesian_ojs_portals(
    query: str,
    expanded_terms: List[str],
    category: str = CATEGORY_JOURNAL,
    page: int = 1,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus]]:
    ranked_portals = SOURCE_MONITOR.rank_sources(INDONESIAN_OJS_PORTALS, key_fn=lambda p: p["name"])
    results: List[SearchResult] = []
    statuses: List[SourceExecutionStatus] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [
            pool.submit(_search_single_ojs_portal, portal, query, expanded_terms, category, page)
            for portal in ranked_portals
        ]
        for fut in as_completed(futs):
            res, st = fut.result()
            results.extend(res)
            statuses.append(st)
    return results, statuses


def search_indonesian_journal_directory_id_only(
    query: str,
    expanded_terms: List[str],
    category: str = CATEGORY_JOURNAL,
    page: int = 1,
    page_size: int = 35,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    """
    Discover Indonesian national journals internally filtered by country:ID.
    NEVER displays external aggregator names as publisher/source; attributes strictly
    to the verified Indonesian journal & Indonesian institution/publisher.
    """
    t0 = time.monotonic()
    source_label = "Jurnal Nasional Indonesia"
    country_query = f"({query}) AND bibjson.journal.country:ID"
    url = f"https://doaj.org/api/search/articles/{quote(country_query, safe='')}"
    params = {"page": page, "pageSize": min(page_size, 100)}
    try:
        _, body = fetch_with_retry(
            url,
            params=params,
            connect_timeout=4.0,
            read_timeout=7.5,
            max_retries=1,
            source_key=source_label,
        )
        data = json.loads(body)
        items = data.get("results", [])
        results: List[SearchResult] = []
        for raw in items:
            bib = raw.get("bibjson") or {}
            journal = bib.get("journal") or {}
            country = str(journal.get("country") or "").upper().strip()
            if country != "ID":
                continue

            title = clean_html(bib.get("title") or "")
            if not title:
                continue
            abstract = clean_html(bib.get("abstract") or "")
            authors = ", ".join(a.get("name", "") for a in (bib.get("author") or [])[:8] if a.get("name"))
            venue = clean_html(journal.get("title") or "")
            publisher = clean_html(journal.get("publisher") or "")
            if not venue or not publisher:
                continue

            doi = None
            for ident in bib.get("identifier") or []:
                if ident.get("type") == "doi" and ident.get("id"):
                    doi = ident.get("id")
                    break

            # Pick direct Indonesian journal/article link; never emit aggregator URL
            link_url = ""
            for lnk in bib.get("link") or []:
                cand = (lnk.get("url") or "").strip()
                if not cand:
                    continue
                host = urlparse(cand).netloc.lower()
                if "doaj.org" in host or "doi.org" in host:
                    continue
                link_url = cand
                break
            if not link_url:
                continue

            year_val = str(bib.get("year") or "")
            month_val = str(bib.get("month") or "").zfill(2) if bib.get("month") else ""
            pub_date = f"{year_val}-{month_val}" if year_val and month_val else year_val
            langs = journal.get("language") or []
            language = ", ".join(langs[:2]).upper() if isinstance(langs, list) else str(langs).upper()

            meta_blob = f"{authors} {venue} {publisher} {' '.join(bib.get('keywords') or [])}"
            rel, matched = compute_relevance(title, abstract, meta_blob, query, expanded_terms)
            if rel <= 0.0:
                continue

            candidate = SearchResult(
                title=title,
                summary=abstract,
                authors=authors,
                venue=venue,
                published_date=pub_date,
                category=category,
                url=link_url,
                doi=doi,
                publisher=publisher,
                language=language or "ID",
                source_name=f"{venue} ({publisher})",
                relevance_score=rel,
                matched_terms=matched,
                year=extract_year(pub_date),
                result_id=f"idj:{doi or link_url}",
                raw_metadata={"country_code": "ID", "journal_title": venue},
            )
            if validate_indonesian_source(candidate).accepted:
                results.append(candidate)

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
            pagination_note=f"Batch {page} (Jurnal ID)",
            elapsed_ms=elapsed,
            has_more=has_more,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)


def _fetch_institution_feed(
    feed: Dict[str, str],
    query: str,
    expanded_terms: List[str],
    category: str = CATEGORY_ARTICLE,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    name = feed["name"]
    institution = feed["institution"]
    url = feed["url"]
    try:
        _, xml_text = fetch_with_retry(
            url,
            connect_timeout=3.5,
            read_timeout=6.0,
            max_retries=1,
            source_key=name,
            cache_ttl_sec=90.0,
            headers={"User-Agent": "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)"},
        )
        parsed = feedparser.parse(xml_text)
        entries = getattr(parsed, "entries", [])
        results: List[SearchResult] = []
        for entry in entries:
            title = clean_html(getattr(entry, "title", ""))
            link = (getattr(entry, "link", "") or "").strip()
            if not title or not link:
                continue
            desc = clean_html(getattr(entry, "description", ""))
            summ = clean_html(getattr(entry, "summary", ""))
            summary = summ if summ and len(summ) >= len(desc) else desc
            author = clean_html(getattr(entry, "author", ""))
            pub_date = (getattr(entry, "published", "") or getattr(entry, "updated", "") or "").strip()[:25]
            rel, matched = compute_relevance(title, summary, f"{institution} {author} {link}", query, expanded_terms)
            if rel < 5.0:
                continue
            results.append(
                SearchResult(
                    title=title,
                    summary=summary,
                    authors=author,
                    venue=institution,
                    published_date=pub_date,
                    category=category,
                    url=link,
                    doi=None,
                    publisher=institution,
                    language="ID",
                    source_name=name,
                    relevance_score=rel,
                    matched_terms=matched,
                    year=extract_year(pub_date),
                    rss_guid=(getattr(entry, "id", "") or getattr(entry, "guid", "") or "").strip(),
                    raw_metadata={"country_code": "ID", "institution": institution},
                )
            )
        elapsed = int((time.monotonic() - t0) * 1000)
        return results, SourceExecutionStatus(
            source_name=name,
            category=category,
            status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
            rss_stage="API",
            count=len(results),
            raw_items_received=len(entries),
            parsed_items_count=len(entries),
            relevant_count=len(results),
            supports_pagination=False,
            pagination_note="RSS institusi Indonesia",
            elapsed_ms=elapsed,
            has_more=False,
        )
    except Exception as exc:
        return [], make_error_status(name, category, exc, int((time.monotonic() - t0) * 1000), False)


def search_indonesian_institution_articles(
    query: str,
    expanded_terms: List[str],
    category: str = CATEGORY_ARTICLE,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus]]:
    ranked_feeds = SOURCE_MONITOR.rank_sources(INDONESIAN_INSTITUTION_FEEDS, key_fn=lambda f: f["name"])
    results: List[SearchResult] = []
    statuses: List[SourceExecutionStatus] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = [
            pool.submit(_fetch_institution_feed, feed, query, expanded_terms, category)
            for feed in ranked_feeds
        ]
        for fut in as_completed(futs):
            res, st = fut.result()
            results.extend(res)
            statuses.append(st)
    return results, statuses


def search_indonesian_institution_web_articles(
    query: str,
    expanded_terms: List[str],
    category: str = CATEGORY_ARTICLE,
    page: int = 1,
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()
    source_label = "Portal Institusi & Universitas Indonesia"
    batches = build_query_batches(query, expanded_terms)
    term = batches[min(max(0, page - 1), max(0, len(batches) - 1))] if batches else query
    scoped_q = (
        f"{term} (site:ac.id OR site:brin.go.id OR site:kemdikbud.go.id OR "
        "site:kemkes.go.id OR site:bi.go.id OR site:bps.go.id OR site:upi.edu OR site:neliti.com)"
    )
    rss_url = f"https://news.google.com/rss/search?q={quote(scoped_q)}&hl=id&gl=ID&ceid=ID:id"
    try:
        _, xml_text = fetch_with_retry(
            rss_url,
            connect_timeout=3.5,
            read_timeout=6.0,
            max_retries=1,
            source_key=source_label,
            headers={"User-Agent": "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)"},
        )
        parsed = feedparser.parse(xml_text)
        entries = getattr(parsed, "entries", [])
        results: List[SearchResult] = []
        rejected_log: List[Dict[str, str]] = []
        for entry in entries:
            title = clean_html(getattr(entry, "title", ""))
            link = (getattr(entry, "link", "") or "").strip()
            if not title or not link:
                continue
            summary = clean_html(getattr(entry, "description", "") or getattr(entry, "summary", ""))
            pub_date = (getattr(entry, "published", "") or getattr(entry, "updated", "") or "").strip()[:25]
            source_obj = getattr(entry, "source", None)
            media_name = ""
            source_href = ""
            if isinstance(source_obj, dict):
                media_name = clean_html(source_obj.get("title", "") or source_obj.get("value", ""))
                source_href = (source_obj.get("href", "") or source_obj.get("url", "") or "").strip()
            if not media_name or not source_href:
                continue
            rel, matched = compute_relevance(title, summary, f"{media_name} {source_href}", query, expanded_terms)
            if rel < 4.0:
                continue
            cand = SearchResult(
                title=title,
                summary=summary,
                authors="",
                venue=media_name,
                published_date=pub_date,
                category=category,
                url=link,
                doi=None,
                publisher=media_name,
                language="ID",
                source_name=media_name,
                relevance_score=rel,
                matched_terms=matched,
                year=extract_year(pub_date),
                rss_guid=(getattr(entry, "id", "") or getattr(entry, "guid", "") or "").strip(),
                raw_metadata={"country_code": "ID", "source_url": source_href},
            )
            verdict = validate_indonesian_source(cand)
            if verdict.accepted:
                results.append(cand)
            else:
                rejected_log.append({
                    "source_name": cand.source_name,
                    "publisher": cand.publisher,
                    "url": cand.url,
                    "domain": verdict.domain,
                    "reason": verdict.reason,
                })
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
            pagination_note=f"Batch institusi #{page}",
            elapsed_ms=elapsed,
            has_more=page < len(batches),
            rejected_sources=rejected_log,
        )
    except Exception as exc:
        return [], make_error_status(source_label, category, exc, int((time.monotonic() - t0) * 1000), True)
