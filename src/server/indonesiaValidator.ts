import { RejectedSourceRecord, SearchResultItem } from "./types";

const BLOCKED_DOMAINS = new Set<string>([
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
]);

const BLOCKED_COUNTRY_TLDS = [
  ".my", ".sg", ".bn", ".uk", ".us", ".au", ".ca", ".de", ".fr", ".nl",
  ".jp", ".cn", ".kr", ".in", ".ru", ".eu", ".it", ".es", ".br", ".ch",
  ".se", ".no", ".dk", ".fi", ".pl", ".tr", ".za", ".nz", ".th", ".vn", ".ph",
];

const BLOCKED_PUBLISHER_TERMS = [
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
];

const VERIFIED_INDONESIAN_NEWS_DOMAINS: Record<string, string> = {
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
  "krjogja.com": "KRJogja (Indonesia)",
  "suaramerdeka.com": "Suara Merdeka (Indonesia)",
  "beritajatim.com": "Beritajatim.com (Indonesia)",
  "suaramuhammadiyah.id": "Suara Muhammadiyah (Indonesia)",
  "investor.id": "Investor.id / B-Universe Indonesia",
  "hukumonline.com": "Hukumonline.com (Indonesia)",
  "grid.id": "Grid Network / Kompas Gramedia (Indonesia)",
  "rm.id": "Rakyat Merdeka (Indonesia)",
  "rmol.id": "RMOL.id (Indonesia)",
  "fajar.co.id": "Harian Fajar (Indonesia)",
  "serambinews.com": "Serambinews (Indonesia)",
  "radarbogor.id": "Radar Bogor (Indonesia)",
  "radarkendari.id": "Radar Kendari (Indonesia)",
  "disway.id": "Disway.id (Indonesia)",
  "indozone.id": "Indozone.id (Indonesia)",
  "validnews.id": "Validnews.id (Indonesia)",
  "koran-jakarta.com": "Koran Jakarta (Indonesia)",
  "wartaekonomi.co.id": "Warta Ekonomi (Indonesia)",
  "infobanknews.com": "Infobanknews (Indonesia)",
  "swa.co.id": "SWA Media (Indonesia)",
  "marketeers.com": "Marketeers Indonesia",
  "dailysocial.id": "DailySocial.id (Indonesia)",
  "mongabay.co.id": "Mongabay Indonesia",
  "nu.or.id": "NU Online (Indonesia)",
  "muhammadiyah.or.id": "Muhammadiyah (Indonesia)",
};

const VERIFIED_INDONESIAN_INSTITUTION_DOMAINS: Record<string, string> = {
  "upi.edu": "Universitas Pendidikan Indonesia",
  "garuda.kemdikbud.go.id": "GARUDA Kemdikbud Indonesia",
  "garuda.kemdiktisaintek.go.id": "GARUDA Kemdiktisaintek Indonesia",
  "sinta.kemdikbud.go.id": "SINTA Kemdikbud Indonesia",
  "sinta.kemdiktisaintek.go.id": "SINTA Kemdiktisaintek Indonesia",
  "neliti.com": "Neliti Indonesia",
  "brin.go.id": "Badan Riset dan Inovasi Nasional (BRIN)",
  "lipi.go.id": "LIPI / BRIN Indonesia",
  "kemdikbud.go.id": "Kemdikbud RI",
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
  "usu.ac.id": "Universitas Sumatera Utara",
  "unand.ac.id": "Universitas Andalas",
  "unsri.ac.id": "Universitas Sriwijaya",
  "unila.ac.id": "Universitas Lampung",
  "untirta.ac.id": "Universitas Sultan Ageng Tirtayasa",
  "usk.ac.id": "Universitas Syiah Kuala",
  "unud.ac.id": "Universitas Udayana",
  "unram.ac.id": "Universitas Mataram",
  "unmul.ac.id": "Universitas Mulawarman",
  "unp.ac.id": "Universitas Negeri Padang",
  "unimed.ac.id": "Universitas Negeri Medan",
  "unsoed.ac.id": "Universitas Jenderal Soedirman",
  "binus.ac.id": "Universitas Bina Nusantara",
  "telkomuniversity.ac.id": "Telkom University",
};

const INDONESIAN_INSTITUTION_KEYWORDS = [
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
];

function extractHost(url: string | undefined): string {
  if (!url) return "";
  try {
    let host = new URL(url.trim()).hostname.toLowerCase();
    if (host.startsWith("www.")) host = host.slice(4);
    return host;
  } catch {
    return "";
  }
}

function domainMatches(host: string, setOrRecord: Set<string> | Record<string, string>): string | null {
  if (!host) return null;
  const parts = host.split(".");
  for (let i = 0; i < parts.length; i++) {
    const candidate = parts.slice(i).join(".");
    if (setOrRecord instanceof Set) {
      if (setOrRecord.has(candidate)) return candidate;
    } else if (candidate in setOrRecord) {
      return candidate;
    }
  }
  return null;
}

export function validateIndonesianSource(item: SearchResultItem): {
  accepted: boolean;
  reason: string;
  domain: string;
} {
  const primaryHost = extractHost(item.url);
  const resolvedHost = item.sourceUrl ? extractHost(item.sourceUrl) : primaryHost;

  if (primaryHost === "news.google.com") {
    if (!resolvedHost || resolvedHost === "news.google.com") {
      return {
        accepted: false,
        reason: "Google News item lacks verifiable underlying Indonesian publisher URL",
        domain: primaryHost,
      };
    }
  }

  const effectiveHost = resolvedHost || primaryHost;
  if (!effectiveHost) {
    return { accepted: false, reason: "Invalid or empty URL host", domain: "" };
  }

  for (const tld of BLOCKED_COUNTRY_TLDS) {
    if (effectiveHost.endsWith(tld)) {
      return { accepted: false, reason: `Non-Indonesian TLD (${tld})`, domain: effectiveHost };
    }
  }

  const blockedDom = domainMatches(effectiveHost, BLOCKED_DOMAINS);
  if (blockedDom) {
    return { accepted: false, reason: `Blocked domain (${blockedDom})`, domain: effectiveHost };
  }

  const identityText = [item.sourceName, item.publisher, item.venue].filter(Boolean).join(" | ");
  const lowered = ` ${identityText.toLowerCase()} `;
  for (const term of BLOCKED_PUBLISHER_TERMS) {
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`).test(lowered)) {
      return {
        accepted: false,
        reason: `Blocked international/aggregator publisher (${term})`,
        domain: effectiveHost,
      };
    }
  }

  if (domainMatches(effectiveHost, VERIFIED_INDONESIAN_NEWS_DOMAINS)) {
    return { accepted: true, reason: "Verified Indonesian news publisher", domain: effectiveHost };
  }
  if (domainMatches(effectiveHost, VERIFIED_INDONESIAN_INSTITUTION_DOMAINS)) {
    return { accepted: true, reason: "Verified Indonesian institution/journal", domain: effectiveHost };
  }

  const countryMeta = (item.countryCode || "").toUpperCase().trim();
  const hasCue = INDONESIAN_INSTITUTION_KEYWORDS.some((kw) => lowered.includes(kw));

  if (
    effectiveHost.endsWith(".ac.id") ||
    effectiveHost.endsWith(".go.id") ||
    effectiveHost.endsWith(".mil.id") ||
    effectiveHost.endsWith(".desa.id") ||
    effectiveHost.endsWith(".sch.id")
  ) {
    if (identityText || countryMeta === "ID") {
      return { accepted: true, reason: "Verified Indonesian institutional TLD", domain: effectiveHost };
    }
  }

  if (countryMeta === "ID" && hasCue) {
    return { accepted: true, reason: "Verified Country=ID + Indonesian institution", domain: effectiveHost };
  }

  if ((effectiveHost.endsWith(".or.id") || effectiveHost.endsWith(".co.id") || effectiveHost.endsWith(".id")) && hasCue) {
    return { accepted: true, reason: "Verified corroborated Indonesian domain", domain: effectiveHost };
  }

  return {
    accepted: false,
    reason: `Unverified origin (host=${effectiveHost}, publisher=${item.publisher || item.sourceName})`,
    domain: effectiveHost,
  };
}

export function filterIndonesianResults(items: SearchResultItem[]): {
  accepted: SearchResultItem[];
  rejected: RejectedSourceRecord[];
} {
  const accepted: SearchResultItem[] = [];
  const rejected: RejectedSourceRecord[] = [];
  for (const item of items) {
    const verdict = validateIndonesianSource(item);
    if (verdict.accepted) {
      accepted.push(item);
    } else {
      rejected.push({
        sourceName: item.sourceName,
        publisher: item.publisher,
        url: item.url,
        domain: verdict.domain,
        reason: verdict.reason,
      });
    }
  }
  return { accepted, rejected };
}
