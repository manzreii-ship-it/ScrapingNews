from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Tuple
from urllib.parse import quote

import feedparser

from modules.indonesia_validator import validate_indonesian_source
from modules.keyword_expansion import build_query_batches, compute_relevance
from modules.models import (
    CATEGORY_NEWS,
    STATUS_NO_RELEVANT,
    STATUS_PARSE_ERROR,
    STATUS_SUCCESS,
    SearchResult,
    SourceExecutionStatus,
)
from modules.source_reliability import SOURCE_MONITOR
from sources.http_utils import clean_html, extract_year, fetch_with_retry, make_error_status

# Strict Indonesia-only direct RSS feeds (all international media removed)
RSS_FEEDS: List[Dict[str, str]] = [
    {"name": "ANTARA News (Terkini)", "url": "https://www.antaranews.com/rss/terkini.xml", "lang": "ID"},
    {"name": "ANTARA News (Ekonomi)", "url": "https://www.antaranews.com/rss/ekonomi.xml", "lang": "ID"},
    {"name": "ANTARA News (Tekno)", "url": "https://www.antaranews.com/rss/tekno.xml", "lang": "ID"},
    {"name": "ANTARA News (Olahraga)", "url": "https://www.antaranews.com/rss/olahraga.xml", "lang": "ID"},
    {"name": "ANTARA News (Sepakbola)", "url": "https://www.antaranews.com/rss/sepakbola.xml", "lang": "ID"},
    {"name": "ANTARA News (Hiburan)", "url": "https://www.antaranews.com/rss/hiburan.xml", "lang": "ID"},
    {"name": "ANTARA News (Dunia)", "url": "https://www.antaranews.com/rss/dunia.xml", "lang": "ID"},
    {"name": "detikNews", "url": "https://news.detik.com/berita/rss", "lang": "ID"},
    {"name": "detikFinance", "url": "https://finance.detik.com/rss", "lang": "ID"},
    {"name": "detikInet", "url": "https://inet.detik.com/rss", "lang": "ID"},
    {"name": "detikHealth", "url": "https://health.detik.com/rss", "lang": "ID"},
    {"name": "detikSport", "url": "https://sport.detik.com/rss", "lang": "ID"},
    {"name": "detikSepakbola", "url": "https://sport.detik.com/sepakbola/rss", "lang": "ID"},
    {"name": "CNN Indonesia (Nasional)", "url": "https://www.cnnindonesia.com/nasional/rss", "lang": "ID"},
    {"name": "CNN Indonesia (Ekonomi)", "url": "https://www.cnnindonesia.com/ekonomi/rss", "lang": "ID"},
    {"name": "CNN Indonesia (Teknologi)", "url": "https://www.cnnindonesia.com/teknologi/rss", "lang": "ID"},
    {"name": "CNN Indonesia (Olahraga)", "url": "https://www.cnnindonesia.com/olahraga/rss", "lang": "ID"},
    {"name": "CNN Indonesia (Hiburan)", "url": "https://www.cnnindonesia.com/hiburan/rss", "lang": "ID"},
    {"name": "CNN Indonesia (Internasional)", "url": "https://www.cnnindonesia.com/internasional/rss", "lang": "ID"},
    {"name": "CNBC Indonesia (News)", "url": "https://www.cnbcindonesia.com/news/rss", "lang": "ID"},
    {"name": "CNBC Indonesia (Market)", "url": "https://www.cnbcindonesia.com/market/rss", "lang": "ID"},
    {"name": "CNBC Indonesia (Tech)", "url": "https://www.cnbcindonesia.com/tech/rss", "lang": "ID"},
    {"name": "Tempo (Nasional)", "url": "https://rss.tempo.co/nasional", "lang": "ID"},
    {"name": "Tempo (Bisnis)", "url": "https://rss.tempo.co/bisnis", "lang": "ID"},
    {"name": "Republika", "url": "https://www.republika.co.id/rss", "lang": "ID"},
    {"name": "Media Indonesia", "url": "https://mediaindonesia.com/feed", "lang": "ID"},
    {"name": "Liputan6", "url": "https://feed.liputan6.com/rss/news", "lang": "ID"},
    {"name": "Katadata", "url": "https://katadata.co.id/rss", "lang": "ID"},
    {"name": "Kumparan", "url": "https://lapi.kumparan.com/v2.0/rss/", "lang": "ID"},
    {"name": "Okezone", "url": "https://sindikasi.okezone.com/index.php/rss/0/RSS2.0", "lang": "ID"},
    {"name": "Sindonews", "url": "https://nasional.sindonews.com/rss", "lang": "ID"},
    {"name": "VIVA", "url": "https://www.viva.co.id/get/all", "lang": "ID"},
]


def _execute_three_stage_rss(
    feed_name: str,
    feed_url: str,
    lang: str,
    query: str,
    expanded_terms: List[str],
    min_relevance: float = 5.0,
    supports_pagination: bool = False,
    pagination_note: str = "",
) -> Tuple[List[SearchResult], SourceExecutionStatus]:
    t0 = time.monotonic()

    # Stage A: FETCH RSS
    try:
        _, xml_text = fetch_with_retry(
            feed_url,
            connect_timeout=3.5,
            read_timeout=6.0,
            max_retries=1,
            source_key=feed_name,
            cache_ttl_sec=90.0 if not supports_pagination else 0.0,
            headers={"User-Agent": "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)"},
        )
    except Exception as exc:
        return [], make_error_status(feed_name, CATEGORY_NEWS, exc, int((time.monotonic() - t0) * 1000), supports_pagination)

    # Stage B: PARSE RSS
    if not xml_text.strip().startswith("<"):
        return [], SourceExecutionStatus(
            source_name=feed_name,
            category=CATEGORY_NEWS,
            status=STATUS_PARSE_ERROR,
            rss_stage="PARSE ERROR",
            error_message="Respons bukan dokumen XML/RSS yang valid",
            supports_pagination=supports_pagination,
            pagination_note=pagination_note,
            elapsed_ms=int((time.monotonic() - t0) * 1000),
        )

    parsed = feedparser.parse(xml_text)
    raw_count = len(parsed.entries)
    if getattr(parsed, "bozo", 0) and raw_count == 0:
        return [], SourceExecutionStatus(
            source_name=feed_name,
            category=CATEGORY_NEWS,
            status=STATUS_PARSE_ERROR,
            rss_stage="PARSE ERROR",
            error_message=str(getattr(parsed, "bozo_exception", "XML parse error")),
            supports_pagination=supports_pagination,
            pagination_note=pagination_note,
            elapsed_ms=int((time.monotonic() - t0) * 1000),
        )

    if raw_count == 0:
        return [], SourceExecutionStatus(
            source_name=feed_name,
            category=CATEGORY_NEWS,
            status=STATUS_NO_RELEVANT,
            rss_stage="TIDAK ADA ARTIKEL",
            error_message="Feed berhasil diambil tetapi berisi 0 artikel",
            supports_pagination=supports_pagination,
            pagination_note=pagination_note,
            elapsed_ms=int((time.monotonic() - t0) * 1000),
        )

    # Stage C: KEYWORD MATCHING + INDONESIA ORIGIN VERIFICATION
    parsed_valid = 0
    results: List[SearchResult] = []
    rejected_log: List[Dict[str, str]] = []
    for entry in parsed.entries:
        title = clean_html(getattr(entry, "title", ""))
        link = (getattr(entry, "link", "") or "").strip()
        if not title or not link:
            continue
        parsed_valid += 1
        desc = clean_html(getattr(entry, "description", ""))
        summ = clean_html(getattr(entry, "summary", ""))
        summary = f"{desc} {summ}".strip() if summ and summ != desc else (desc or summ)
        author = clean_html(getattr(entry, "author", ""))
        pub_date = (getattr(entry, "published", "") or getattr(entry, "updated", "") or "").strip()

        source_obj = getattr(entry, "source", None)
        media_name = ""
        source_href = ""
        if isinstance(source_obj, dict):
            media_name = clean_html(source_obj.get("title", "") or source_obj.get("value", ""))
            source_href = (source_obj.get("href", "") or source_obj.get("url", "") or "").strip()

        # Always show real Indonesian media name (never expose aggregator name when media is resolved)
        resolved_source = media_name or feed_name
        tags_text = " ".join(t.get("term", "") for t in getattr(entry, "tags", []) if isinstance(t, dict))
        meta_blob = f"{resolved_source} {tags_text} {pub_date} {link}"

        rel, matched = compute_relevance(title, summary, meta_blob, query, expanded_terms)
        if rel < min_relevance:
            continue

        rss_guid = (getattr(entry, "id", "") or getattr(entry, "guid", "") or "").strip()
        candidate = SearchResult(
            title=title,
            summary=summary,
            authors=author,
            venue=resolved_source,
            published_date=pub_date[:25],
            category=CATEGORY_NEWS,
            url=link,
            doi=None,
            publisher=resolved_source,
            language=lang,
            source_name=resolved_source,
            relevance_score=rel,
            matched_terms=matched,
            year=extract_year(pub_date),
            rss_guid=rss_guid,
            raw_metadata={"source_url": source_href} if source_href else {},
        )
        verdict = validate_indonesian_source(candidate)
        if verdict.accepted:
            results.append(candidate)
        else:
            rejected_log.append({
                "source_name": candidate.source_name,
                "publisher": candidate.publisher,
                "url": candidate.url,
                "domain": verdict.domain,
                "reason": verdict.reason,
            })

    elapsed = int((time.monotonic() - t0) * 1000)
    if parsed_valid == 0:
        return [], SourceExecutionStatus(
            source_name=feed_name,
            category=CATEGORY_NEWS,
            status=STATUS_PARSE_ERROR,
            rss_stage="PARSE ERROR",
            raw_items_received=raw_count,
            error_message="Item XML tidak memiliki title/link yang valid",
            supports_pagination=supports_pagination,
            pagination_note=pagination_note,
            elapsed_ms=elapsed,
        )

    return results, SourceExecutionStatus(
        source_name=feed_name,
        category=CATEGORY_NEWS,
        status=STATUS_SUCCESS if results else STATUS_NO_RELEVANT,
        rss_stage="BERHASIL" if results else "TIDAK ADA ARTIKEL RELEVAN",
        count=len(results),
        raw_items_received=raw_count,
        parsed_items_count=parsed_valid,
        relevant_count=len(results),
        supports_pagination=supports_pagination,
        pagination_note=pagination_note,
        elapsed_ms=elapsed,
        has_more=supports_pagination and raw_count > 0,
        rejected_sources=rejected_log,
    )


INDONESIAN_MEDIA_SITE_ROTATION: List[str] = [
    "(site:kompas.com OR site:tribunnews.com OR site:bisnis.com OR site:kontan.co.id OR site:tirto.id OR site:idntimes.com OR site:tempo.co OR site:detik.com)",
    "(site:antaranews.com OR site:cnnindonesia.com OR site:cnbcindonesia.com OR site:republika.co.id OR site:mediaindonesia.com OR site:liputan6.com OR site:kumparan.com)",
    "(site:katadata.co.id OR site:okezone.com OR site:sindonews.com OR site:viva.co.id OR site:jawapos.com OR site:suara.com OR site:merdeka.com OR site:beritasatu.com)",
    "(site:thejakartapost.com OR site:metrotvnews.com OR site:inews.id OR site:pikiran-rakyat.com OR site:rmol.id OR site:jpnn.com OR site:hukumonline.com)",
]


def search_all_news(
    query: str,
    expanded_terms: List[str],
    page: int = 1,
) -> Tuple[List[SearchResult], List[SourceExecutionStatus], bool]:
    batches = build_query_batches(query, expanded_terms)
    start_idx = (page - 1) * 2
    batches_exhausted = start_idx >= len(batches) and page > len(INDONESIAN_MEDIA_SITE_ROTATION)

    tasks: List[Tuple[str, str, str, float, bool, str]] = []
    if start_idx < len(batches):
        p_term = batches[start_idx]
        s_term = batches[start_idx + 1] if start_idx + 1 < len(batches) else None
        tasks.append((
            f"Media Berita Indonesia ({p_term})",
            f"https://news.google.com/rss/search?q={quote(p_term)}&hl=id&gl=ID&ceid=ID:id",
            "ID",
            4.0,
            True,
            f"Batch berita Indonesia #{start_idx + 1} dari {len(batches)}",
        ))
        site_group = INDONESIAN_MEDIA_SITE_ROTATION[(page - 1) % len(INDONESIAN_MEDIA_SITE_ROTATION)]
        id_media_q = f"{p_term} {site_group}"
        tasks.append((
            f"Media Nasional Indonesia ({p_term})",
            f"https://news.google.com/rss/search?q={quote(id_media_q)}&hl=id&gl=ID&ceid=ID:id",
            "ID",
            4.0,
            True,
            f"Batch media nasional #{page}",
        ))
        if s_term:
            tasks.append((
                f"Media Berita Indonesia ({s_term})",
                f"https://news.google.com/rss/search?q={quote(s_term)}&hl=id&gl=ID&ceid=ID:id",
                "ID",
                4.0,
                True,
                f"Batch berita Indonesia #{start_idx + 2} dari {len(batches)}",
            ))
    elif page <= len(INDONESIAN_MEDIA_SITE_ROTATION):
        site_group = INDONESIAN_MEDIA_SITE_ROTATION[(page - 1) % len(INDONESIAN_MEDIA_SITE_ROTATION)]
        id_media_q = f"{query} {site_group}"
        tasks.append((
            f"Media Nasional Indonesia (Rotasi #{page})",
            f"https://news.google.com/rss/search?q={quote(id_media_q)}&hl=id&gl=ID&ceid=ID:id",
            "ID",
            3.5,
            page < len(INDONESIAN_MEDIA_SITE_ROTATION),
            f"Rotasi media nasional #{page}",
        ))

    if page == 1:
        ranked_feeds = SOURCE_MONITOR.rank_sources(RSS_FEEDS, key_fn=lambda f: f["name"])
        for feed in ranked_feeds:
            tasks.append((
                feed["name"],
                feed["url"],
                feed["lang"],
                5.0,
                False,
                "RSS media Indonesia langsung",
            ))

    all_results: List[SearchResult] = []
    statuses: List[SourceExecutionStatus] = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [
            pool.submit(_execute_three_stage_rss, name, url, lang, query, expanded_terms, min_rel, sup_pag, p_note)
            for name, url, lang, min_rel, sup_pag, p_note in tasks
        ]
        for fut in as_completed(futures):
            res, st = fut.result()
            all_results.extend(res)
            statuses.append(st)

    return all_results, statuses, batches_exhausted
