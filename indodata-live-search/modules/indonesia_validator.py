from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from modules.models import SearchResult

logger = logging.getLogger("indodata.validator")

# Foreign media, global aggregators, and non-Indonesian academic platforms
# explicitly forbidden as publication sources.
BLOCKED_DOMAINS = {
    # Global news & foreign media
    "bbc.com",
    "bbc.co.uk",
    "aljazeera.com",
    "nytimes.com",
    "dw.com",
    "bing.com",
    "reuters.com",
    "apnews.com",
    "afp.com",
    "bloomberg.com",
    "forbes.com",
    "cnbc.com",
    "cnn.com",
    "goal.com",
    "espn.com",
    "yahoo.com",
    "yahoo.co.id",
    "msn.com",
    "voaindonesia.com",
    "voanews.com",
    "rfi.fr",
    "rt.com",
    "cgtn.com",
    "xinhuanet.com",
    "scmp.com",
    "channelnewsasia.com",
    "straitstimes.com",
    "techinasia.com",
    "kr-asia.com",
    "dealstreetasia.com",
    "sortiraparis.com",
    "tradingview.com",
    "motorsport.com",
    "ign.com",
    "nikkei.com",
    "ft.com",
    "wsj.com",
    "theguardian.com",
    "washingtonpost.com",
    "economist.com",
    "time.com",
    "newsweek.com",
    # Regional Malay / Singapore / Brunei media
    "bernama.com",
    "bharian.com.my",
    "hmetro.com.my",
    "utusan.com.my",
    "sinarharian.com.my",
    "astroawani.com",
    "malaysiakini.com",
    "thestar.com.my",
    "nst.com.my",
    "kosmo.com.my",
    "malaymail.com",
    "freemalaysiatoday.com",
    "themalaysianinsight.com",
    "mothership.sg",
    "todayonline.com",
    "mediacorp.sg",
    "borneobulletin.com.bn",
    "bt.com.bn",
    # Foreign portals / tech companies operating .id domains
    "google.com",
    "google.co.id",
    "youtube.com",
    "youtube.co.id",
    "youtu.be",
    "microsoft.com",
    "microsoft.co.id",
    "apple.com",
    "apple.co.id",
    "samsung.com",
    "samsung.co.id",
    "amazon.com",
    "amazon.co.id",
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "twitter.com",
    "x.com",
    "t.co",
    "reddit.com",
    "quora.com",
    "medium.com",
    "substack.com",
    "linkedin.com",
    "pinterest.com",
    "wikipedia.org",
    "wikidata.org",
    "scribd.com",
    "academia.edu",
    "researchgate.net",
    # Forbidden international academic databases & aggregators
    "arxiv.org",
    "ncbi.nlm.nih.gov",
    "pubmed.ncbi.nlm.nih.gov",
    "europepmc.org",
    "ebi.ac.uk",
    "openaire.eu",
    "semanticscholar.org",
    "openalex.org",
    "crossref.org",
    "zenodo.org",
    "doaj.org",
    "core.ac.uk",
    "base-search.net",
    "ssrn.com",
    "biorxiv.org",
    "medrxiv.org",
    "osf.io",
    "figshare.com",
    "jstor.org",
    "proquest.com",
    "ebscohost.com",
    "scopus.com",
    "webofscience.com",
    # Foreign commercial publishers
    "springer.com",
    "link.springer.com",
    "sciencedirect.com",
    "elsevier.com",
    "wiley.com",
    "onlinelibrary.wiley.com",
    "tandfonline.com",
    "taylorandfrancis.com",
    "sagepub.com",
    "ieee.org",
    "ieeexplore.ieee.org",
    "acm.org",
    "dl.acm.org",
    "nature.com",
    "science.org",
    "plos.org",
    "mdpi.com",
    "frontiersin.org",
    "hindawi.com",
    "bmj.com",
    "thelancet.com",
    "nejm.org",
    "cambridge.org",
    "oup.com",
    "academic.oup.com",
    "iop.org",
    "aps.org",
    "rsc.org",
    "acs.org",
    "degruyter.com",
    "emerald.com",
    "worldscientific.com",
}

BLOCKED_COUNTRY_TLDS = {
    ".my", ".sg", ".bn", ".uk", ".us", ".au", ".ca", ".de", ".fr", ".nl",
    ".jp", ".cn", ".kr", ".in", ".ru", ".eu", ".it", ".es", ".br", ".ch",
    ".se", ".no", ".dk", ".fi", ".pl", ".tr", ".za", ".nz", ".th", ".vn", ".ph",
}

BLOCKED_PUBLISHER_TERMS = (
    "bbc",
    "al jazeera",
    "aljazeera",
    "new york times",
    "nytimes",
    "deutsche welle",
    "google news global",
    "bing news",
    "arxiv",
    "pubmed",
    "europe pmc",
    "openaire",
    "semantic scholar",
    "openalex",
    "crossref",
    "zenodo",
    "doaj",
    "reuters",
    "associated press",
    "bloomberg",
    "forbes",
    "voa indonesia",
    "voice of america",
    "rfi",
    "channel newsasia",
    "straits times",
    "tech in asia",
    "bernama",
    "berita harian",
    "utusan malaysia",
    "astro awani",
    "sinar harian",
    "harian metro",
    "malaysiakini",
    "springer",
    "elsevier",
    "wiley",
    "taylor & francis",
    "taylor and francis",
    "mdpi",
    "frontiers media",
    "sage publications",
    "ieee",
    "oxford university press",
    "cambridge university press",
    "cornell university",
    "national library of medicine",
    "cern",
    "tradingview",
    "sortir a paris",
    "sortir à paris",
    "goal.com",
)

# Verified Indonesian News Publishers: root domain -> official publisher identity
VERIFIED_INDONESIAN_NEWS_DOMAINS: Dict[str, str] = {
    "antaranews.com": "LKBN ANTARA (Indonesia)",
    "kompas.com": "Kompas.com / PT Kompas Cyber Media",
    "kompas.id": "Harian Kompas / PT Kompas Media Nusantara",
    "kompas.tv": "Kompas TV (Indonesia)",
    "detik.com": "detikcom / PT Trans Digital Media",
    "tempo.co": "Tempo.co / PT Tempo Inti Media",
    "cnnindonesia.com": "CNN Indonesia / PT Trans News Corpora",
    "cnbcindonesia.com": "CNBC Indonesia / PT Trans Berita Bisnis",
    "republika.co.id": "Republika / PT Republika Media Mandiri",
    "tribunnews.com": "Tribunnews / Tribun Network Indonesia",
    "bisnis.com": "Bisnis Indonesia / PT Jurnalindo Aksara Grafika",
    "kontan.co.id": "Kontan / PT Grahanusa Mediatama",
    "mediaindonesia.com": "Media Indonesia / PT Citra Media Nusa Purnama",
    "tirto.id": "Tirto.id / PT Tirta Adi Surya",
    "liputan6.com": "Liputan6.com / KLY Indonesia",
    "idntimes.com": "IDN Times / IDN Media Indonesia",
    "okezone.com": "Okezone / MNC Portal Indonesia",
    "sindonews.com": "Sindonews / MNC Portal Indonesia",
    "viva.co.id": "VIVA.co.id / PT Viva Media Baru",
    "kumparan.com": "kumparan / PT Dynamo Media Network",
    "suara.com": "Suara.com / PT Arkadia Media Nusantara",
    "katadata.co.id": "Katadata.co.id / PT Katadata Indonesia",
    "merdeka.com": "Merdeka.com / KLY Indonesia",
    "jawapos.com": "Jawa Pos / PT Jawa Pos Koran",
    "jpnn.com": "JPNN.com (Indonesia)",
    "beritasatu.com": "BeritaSatu / B-Universe Indonesia",
    "metrotvnews.com": "MetroTVNews (Indonesia)",
    "medcom.id": "Medcom.id / Media Group Indonesia",
    "inews.id": "iNews.id / MNC Indonesia",
    "bola.com": "Bola.com / KLY Indonesia",
    "bola.net": "Bola.net / KLY Indonesia",
    "skor.id": "Skor.id (Indonesia)",
    "pikiran-rakyat.com": "Pikiran Rakyat (Indonesia)",
    "rri.co.id": "Radio Republik Indonesia (RRI)",
    "tvrinews.com": "TVRI News (Indonesia)",
    "thejakartapost.com": "The Jakarta Post / PT Bina Media Tenggara",
    "kapanlagi.com": "KapanLagi / KLY Indonesia",
    "krjogja.com": "Kedaulatan Rakyat / KRJogja (Indonesia)",
    "suaramerdeka.com": "Suara Merdeka (Indonesia)",
    "beritajatim.com": "Beritajatim.com (Indonesia)",
    "suaramuhammadiyah.id": "Suara Muhammadiyah (Indonesia)",
    "investor.id": "Investor.id / B-Universe Indonesia",
    "hukumonline.com": "Hukumonline.com (Indonesia)",
    "nationalgeographic.grid.id": "Grid Network / Kompas Gramedia (Indonesia)",
    "grid.id": "Grid Network / Kompas Gramedia (Indonesia)",
    "rm.id": "Rakyat Merdeka / RM.id (Indonesia)",
    "rmol.id": "RMOL.id (Indonesia)",
    "fajar.co.id": "Harian Fajar (Indonesia)",
    "serambinews.com": "Serambinews (Indonesia)",
    "haluan.co": "Harian Haluan (Indonesia)",
    "radarbogor.id": "Radar Bogor / Jawa Pos Group (Indonesia)",
    "radarkendari.id": "Radar Kendari (Indonesia)",
    "pojoksatu.id": "Pojoksatu.id (Indonesia)",
    "kaltimkece.id": "Kaltimkece.id (Indonesia)",
    "disway.id": "Disway.id (Indonesia)",
    "indozone.id": "Indozone.id (Indonesia)",
    "akurat.co": "Akurat.co (Indonesia)",
    "genpi.co": "GenPI.co (Indonesia)",
    "validnews.id": "Validnews.id (Indonesia)",
    "koran-jakarta.com": "Koran Jakarta (Indonesia)",
    "wartaekonomi.co.id": "Warta Ekonomi (Indonesia)",
    "infobanknews.com": "Infobanknews (Indonesia)",
    "swa.co.id": "SWA Media (Indonesia)",
    "marketeers.com": "Marketeers Indonesia",
    "dailysocial.id": "DailySocial.id (Indonesia)",
    "techbusiness.id": "TechBusiness.id (Indonesia)",
    "mongabay.co.id": "Mongabay Indonesia",
    "nu.or.id": "NU Online (Indonesia)",
    "muhammadiyah.or.id": "Muhammadiyah (Indonesia)",
}

# Verified Indonesian Universities & Institutions (including non-.id domains like upi.edu)
VERIFIED_INDONESIAN_INSTITUTION_DOMAINS: Dict[str, str] = {
    "upi.edu": "Universitas Pendidikan Indonesia",
    "garuda.kemdikbud.go.id": "GARUDA Kemdikbud Indonesia",
    "garuda.kemdiktisaintek.go.id": "GARUDA Kemdiktisaintek Indonesia",
    "sinta.kemdikbud.go.id": "SINTA Kemdikbud Indonesia",
    "sinta.kemdiktisaintek.go.id": "SINTA Kemdiktisaintek Indonesia",
    "neliti.com": "Neliti Indonesia",
    "brin.go.id": "Badan Riset dan Inovasi Nasional (BRIN)",
    "lipi.go.id": "Lembaga Ilmu Pengetahuan Indonesia (LIPI/BRIN)",
    "kemdikbud.go.id": "Kementerian Pendidikan dan Kebudayaan RI",
    "kemdiktisaintek.go.id": "Kemdiktisaintek RI",
    "kemkes.go.id": "Kementerian Kesehatan RI",
    "bps.go.id": "Badan Pusat Statistik (BPS RI)",
    "bi.go.id": "Bank Indonesia",
    "ojk.go.id": "Otoritas Jasa Keuangan (Indonesia)",
    "ui.ac.id": "Universitas Indonesia",
    "ugm.ac.id": "Universitas Gadjah Mada",
    "itb.ac.id": "Institut Teknologi Bandung",
    "ipb.ac.id": "Institut Pertanian Bogor (IPB University)",
    "unair.ac.id": "Universitas Airlangga",
    "undip.ac.id": "Universitas Diponegoro",
    "unpad.ac.id": "Universitas Padjadjaran",
    "ub.ac.id": "Universitas Brawijaya",
    "its.ac.id": "Institut Teknologi Sepuluh Nopember",
    "uns.ac.id": "Universitas Sebelas Maret",
    "unhas.ac.id": "Universitas Hasanuddin",
    "unnes.ac.id": "Universitas Negeri Semarang",
    "uny.ac.id": "Universitas Negeri Yogyakarta",
    "unesa.ac.id": "Universitas Negeri Surabaya",
    "um.ac.id": "Universitas Negeri Malang",
    "umm.ac.id": "Universitas Muhammadiyah Malang",
    "ums.ac.id": "Universitas Muhammadiyah Surakarta",
    "umy.ac.id": "Universitas Muhammadiyah Yogyakarta",
    "uad.ac.id": "Universitas Ahmad Dahlan",
    "uii.ac.id": "Universitas Islam Indonesia",
    "uinjkt.ac.id": "UIN Syarif Hidayatullah Jakarta",
    "uin-suka.ac.id": "UIN Sunan Kalijaga Yogyakarta",
    "uin-malang.ac.id": "UIN Maulana Malik Ibrahim Malang",
    "uin-alauddin.ac.id": "UIN Alauddin Makassar",
    "uinsgd.ac.id": "UIN Sunan Gunung Djati Bandung",
    "usu.ac.id": "Universitas Sumatera Utara",
    "unand.ac.id": "Universitas Andalas",
    "unsri.ac.id": "Universitas Sriwijaya",
    "unila.ac.id": "Universitas Lampung",
    "untirta.ac.id": "Universitas Sultan Ageng Tirtayasa",
    "usk.ac.id": "Universitas Syiah Kuala",
    "unsyiah.ac.id": "Universitas Syiah Kuala",
    "unud.ac.id": "Universitas Udayana",
    "unram.ac.id": "Universitas Mataram",
    "untan.ac.id": "Universitas Tanjungpura",
    "ulm.ac.id": "Universitas Lambung Mangkurat",
    "unmul.ac.id": "Universitas Mulawarman",
    "unsrat.ac.id": "Universitas Sam Ratulangi",
    "unp.ac.id": "Universitas Negeri Padang",
    "unimed.ac.id": "Universitas Negeri Medan",
    "unri.ac.id": "Universitas Riau",
    "unsoed.ac.id": "Universitas Jenderal Soedirman",
    "binus.ac.id": "Universitas Bina Nusantara",
    "telkomuniversity.ac.id": "Telkom University",
    "gunadarma.ac.id": "Universitas Gunadarma",
    "trisakti.ac.id": "Universitas Trisakti",
    "uksw.ac.id": "Universitas Kristen Satya Wacana",
    "atmajaya.ac.id": "Universitas Katolik Indonesia Atma Jaya",
    "upnjatim.ac.id": "UPN Veteran Jawa Timur",
    "upnvj.ac.id": "UPN Veteran Jakarta",
    "upnyk.ac.id": "UPN Veteran Yogyakarta",
    "unissula.ac.id": "Universitas Islam Sultan Agung",
    "polban.ac.id": "Politeknik Negeri Bandung",
    "pens.ac.id": "Politeknik Elektronika Negeri Surabaya",
    "polinema.ac.id": "Politeknik Negeri Malang",
    "pnj.ac.id": "Politeknik Negeri Jakarta",
}

INDONESIAN_INSTITUTION_KEYWORDS = (
    "universitas ",
    "institut teknologi ",
    "institut pertanian ",
    "institut seni ",
    "institut agama ",
    "politeknik ",
    "sekolah tinggi ",
    "akademi ",
    "stmik ",
    "stie ",
    "stkip ",
    "stikes ",
    "poltekkes ",
    "uin ",
    "iain ",
    "stain ",
    "badan riset dan inovasi nasional",
    "brin",
    "kemdikbud",
    "kemdiktisaintek",
    "kementerian ",
    "ikatan ",
    "perhimpunan ",
    "asosiasi ",
    "lembaga penelitian",
    "yayasan ",
    "penerbit ",
    "indonesia",
    "nusantara",
    "garuda",
    "sinta",
    "neliti",
    "jakarta",
    "bandung",
    "surabaya",
    "yogyakarta",
    "semarang",
    "malang",
    "medan",
    "makassar",
    "bogor",
    "depok",
    "surakarta",
    "solo",
    "palembang",
    "padang",
    "denpasar",
    "pekanbaru",
    "banjarmasin",
    "samarinda",
    "manado",
    "pontianak",
    "lampung",
    "aceh",
    "bali",
    "jawa barat",
    "jawa tengah",
    "jawa timur",
    "kalimantan",
    "sulawesi",
    "sumatera",
    "papua",
)


@dataclass
class OriginValidationResult:
    accepted: bool
    reason: str
    origin_type: str = ""
    verified_org: str = ""
    domain: str = ""


@dataclass
class RejectedSourceRecord:
    source_name: str
    publisher: str
    url: str
    domain: str
    reason: str


def extract_host(url: str | None) -> str:
    if not url:
        return ""
    try:
        host = urlparse(url.strip()).netloc.lower()
        host = host.split(":")[0]
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def _domain_matches(host: str, domain_map_or_set: Dict[str, str] | set[str]) -> Optional[str]:
    if not host:
        return None
    parts = host.split(".")
    for i in range(len(parts)):
        candidate = ".".join(parts[i:])
        if candidate in domain_map_or_set:
            return candidate
    return None


def _contains_blocked_publisher(text_blob: str) -> Optional[str]:
    lowered = f" {text_blob.lower()} "
    for term in BLOCKED_PUBLISHER_TERMS:
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", lowered):
            return term
    return None


def validate_indonesian_source(item: SearchResult) -> OriginValidationResult:
    """
    Multi-signal validation ensuring results come from Indonesian publications/institutions.
    - Rejects foreign sources even if hosted on `.id` or `id.` subdomains.
    - Accepts verified Indonesian institutions/media even on non-`.id` domains (e.g. `kompas.com`, `upi.edu`).
    - Rejects unverified or aggregator-labeled sources.
    """
    primary_host = extract_host(item.url)
    source_url = (item.raw_metadata or {}).get("source_url", "")
    resolved_host = extract_host(source_url) if source_url else primary_host

    # Google News ID links resolve through news.google.com; require verified publisher source_url
    if primary_host == "news.google.com":
        if not resolved_host or resolved_host == "news.google.com":
            return OriginValidationResult(
                accepted=False,
                reason="Google News item lacks verifiable underlying Indonesian publisher URL",
                domain=primary_host,
            )

    effective_host = resolved_host or primary_host
    if not effective_host:
        return OriginValidationResult(False, "Invalid or empty URL host", domain="")

    # 1. Explicit TLD / Domain blocklist
    for tld in BLOCKED_COUNTRY_TLDS:
        if effective_host.endswith(tld):
            return OriginValidationResult(
                False,
                f"Non-Indonesian country TLD ({tld})",
                domain=effective_host,
            )

    blocked_dom = _domain_matches(effective_host, BLOCKED_DOMAINS)
    if blocked_dom:
        return OriginValidationResult(
            False,
            f"Blocked non-Indonesian/aggregator domain ({blocked_dom})",
            domain=effective_host,
        )

    # 2. Explicit publisher / source_name blocklist (prevents spoofing or aggregator display)
    identity_text = " | ".join(
        filter(None, [item.source_name, item.publisher, item.venue])
    ).strip()
    blocked_pub = _contains_blocked_publisher(identity_text)
    if blocked_pub:
        return OriginValidationResult(
            False,
            f"Blocked international/aggregator publisher identity ({blocked_pub})",
            domain=effective_host,
        )

    # 3. Positive Proof A: Verified Indonesian News Media Registry
    matched_news = _domain_matches(effective_host, VERIFIED_INDONESIAN_NEWS_DOMAINS)
    if matched_news:
        return OriginValidationResult(
            accepted=True,
            reason="Verified Indonesian news publisher registry",
            origin_type="INDONESIAN_NEWS_MEDIA",
            verified_org=VERIFIED_INDONESIAN_NEWS_DOMAINS[matched_news],
            domain=effective_host,
        )

    # 4. Positive Proof B: Verified Indonesian Academic / Institution Registry (includes non-.id like upi.edu)
    matched_inst = _domain_matches(effective_host, VERIFIED_INDONESIAN_INSTITUTION_DOMAINS)
    if matched_inst:
        return OriginValidationResult(
            accepted=True,
            reason="Verified Indonesian institution/journal registry",
            origin_type="INDONESIAN_INSTITUTION",
            verified_org=VERIFIED_INDONESIAN_INSTITUTION_DOMAINS[matched_inst],
            domain=effective_host,
        )

    # 5. Positive Proof C: Regulated Indonesian institutional TLD (.ac.id / .go.id / .mil.id / .desa.id)
    #    WITH corroborating institutional/publisher identity (never blind suffix-only trust!)
    country_meta = (item.raw_metadata or {}).get("country_code", "").upper().strip()
    lower_id = identity_text.lower()
    has_indonesian_org_cue = any(kw in lower_id for kw in INDONESIAN_INSTITUTION_KEYWORDS)

    if effective_host.endswith((".ac.id", ".go.id", ".mil.id", ".desa.id", ".sch.id")):
        # .ac.id and .go.id are strictly regulated by PANDI/Komdigi for Indonesian universities/gov
        if identity_text or country_meta == "ID":
            return OriginValidationResult(
                accepted=True,
                reason="Verified regulated Indonesian institutional domain + publisher identity",
                origin_type="INDONESIAN_REGULATED_DOMAIN",
                verified_org=item.publisher or item.venue or effective_host,
                domain=effective_host,
            )

    # 6. Positive Proof D: Non-.id / .or.id / .co.id / .id domain with explicit Country=ID + Indonesian institution cue
    if country_meta == "ID" and has_indonesian_org_cue:
        return OriginValidationResult(
            accepted=True,
            reason="Verified Country=ID + Indonesian institution/publisher identity",
            origin_type="INDONESIAN_PUBLISHER_VERIFIED",
            verified_org=item.publisher or item.venue or effective_host,
            domain=effective_host,
        )

    # 7. Positive Proof E: Indonesian organizational domain (.or.id / .web.id / .co.id / .id)
    #    ONLY if publisher/venue explicitly confirms Indonesian media/institution identity
    if effective_host.endswith((".or.id", ".co.id", ".id")) and has_indonesian_org_cue:
        return OriginValidationResult(
            accepted=True,
            reason="Verified Indonesian domain corroborated by Indonesian publisher identity",
            origin_type="INDONESIAN_CORROBORATED_ID_DOMAIN",
            verified_org=item.publisher or item.venue or effective_host,
            domain=effective_host,
        )

    return OriginValidationResult(
        accepted=False,
        reason=f"Unverified publication origin (host={effective_host}, publisher={item.publisher or item.source_name})",
        domain=effective_host,
    )


def filter_indonesian_results(
    results: List[SearchResult],
) -> Tuple[List[SearchResult], List[RejectedSourceRecord]]:
    accepted: List[SearchResult] = []
    rejected: List[RejectedSourceRecord] = []

    for item in results:
        verdict = validate_indonesian_source(item)
        if verdict.accepted:
            meta = dict(item.raw_metadata or {})
            meta["verified_origin_type"] = verdict.origin_type
            meta["verified_origin_org"] = verdict.verified_org
            meta["verified_domain"] = verdict.domain
            item.raw_metadata = meta
            accepted.append(item)
        else:
            rec = RejectedSourceRecord(
                source_name=item.source_name,
                publisher=item.publisher,
                url=item.url,
                domain=verdict.domain,
                reason=verdict.reason,
            )
            rejected.append(rec)
            logger.debug(
                "Rejected non-Indonesian/unverified source: domain=%s source=%s publisher=%s reason=%s",
                rec.domain,
                rec.source_name,
                rec.publisher,
                rec.reason,
            )

    return accepted, rejected
