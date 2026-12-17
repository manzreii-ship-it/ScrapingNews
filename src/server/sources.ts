import { XMLParser } from "fast-xml-parser";
import { fetchAdaptiveText } from "./httpClient";
import { validateIndonesianSource } from "./indonesiaValidator";
import { buildQueryBatches, computeRelevance } from "./keywordExpansion";
import { sourceMonitor } from "./sourceReliability";
import { RejectedSourceRecord, SearchResultItem, SourceExecutionStatus, SourceStatusCode } from "./types";

const xmlParser = new XMLParser({
  ignoreAttributes: false,
  attributeNamePrefix: "@_",
  textNodeName: "#text",
  trimValues: true,
});

export function cleanText(raw: unknown): string {
  if (!raw) return "";
  const str =
    typeof raw === "string"
      ? raw
      : typeof raw === "object" && "#text" in (raw as Record<string, unknown>)
      ? String((raw as Record<string, unknown>)["#text"] ?? "")
      : String(raw);
  return str
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function safeExternalUrl(raw: unknown): string {
  if (!raw || typeof raw !== "string") return "";
  try {
    const parsed = new URL(raw.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
  } catch {
    return "";
  }
  return "";
}

export function extractYear(dateStr: string | null | undefined): number | null {
  if (!dateStr) return null;
  const m = String(dateStr).match(/(19|20)\d{2}/);
  return m ? Number(m[0]) : null;
}

function makeId(prefix: string, seed: string, idx: number): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }
  return `${prefix}-${Math.abs(hash).toString(36)}-${idx}`;
}

function extractOjsDate(text: string): string {
  const mIso = text.match(/\b(20\d{2}-\d{2}-\d{2})\b/);
  if (mIso) return mIso[1];
  const mYm = text.match(/\b(20\d{2}-\d{2})\b/);
  if (mYm) return mYm[1];
  const mY = text.match(/\b(20\d{2}|19\d{2})\b/);
  return mY ? mY[1] : "";
}

function makeErrorStatus(
  sourceName: string,
  category: "ARTIKEL" | "JURNAL" | "BERITA",
  err: unknown,
  elapsedMs: number,
  supportsPagination = true
): SourceExecutionStatus {
  const msg = err instanceof Error ? err.message : String(err);
  const status: SourceStatusCode = msg.includes("429")
    ? "RATE LIMITED"
    : msg.toLowerCase().includes("timeout")
    ? "TIMEOUT"
    : msg.includes("HTTP 5")
    ? "SERVER ERROR"
    : "CONNECTION ERROR";
  return {
    sourceName,
    category,
    status,
    rssStage: category === "BERITA" ? (status === "RATE LIMITED" ? "RATE LIMITED" : "FETCH ERROR") : "API",
    count: 0,
    rawItemsReceived: 0,
    parsedItemsCount: 0,
    relevantCount: 0,
    duplicateCount: 0,
    errorMessage: msg,
    supportsPagination,
    paginationNote: "",
    elapsedMs,
  };
}

export const INDONESIAN_OJS_PORTALS = [
  {
    name: "BRIN E-Journal",
    institution: "Badan Riset dan Inovasi Nasional (BRIN)",
    url: "https://ejournal.brin.go.id/index.php/index/search/search",
  },
  {
    name: "UNDIP E-Journal",
    institution: "Universitas Diponegoro",
    url: "https://ejournal.undip.ac.id/index.php/index/search/search",
  },
  {
    name: "IPB Journal",
    institution: "Institut Pertanian Bogor (IPB University)",
    url: "https://journal.ipb.ac.id/index.php/index/search/search",
  },
  {
    name: "UNS Jurnal",
    institution: "Universitas Sebelas Maret",
    url: "https://jurnal.uns.ac.id/index/search/search",
  },
  {
    name: "UMM E-Journal",
    institution: "Universitas Muhammadiyah Malang",
    url: "https://ejournal.umm.ac.id/index.php/index/search/search",
  },
  {
    name: "UNY Journal",
    institution: "Universitas Negeri Yogyakarta",
    url: "https://journal.uny.ac.id/index.php/index/search/search",
  },
  {
    name: "UII Journal",
    institution: "Universitas Islam Indonesia",
    url: "https://journal.uii.ac.id/index.php/index/search/search",
  },
  {
    name: "UIN Jakarta Journal",
    institution: "UIN Syarif Hidayatullah Jakarta",
    url: "https://journal.uinjkt.ac.id/index.php/index/search/search",
  },
  {
    name: "UNHAS Journal",
    institution: "Universitas Hasanuddin",
    url: "https://journal.unhas.ac.id/index.php/index/search/search",
  },
  {
    name: "USU TALENTA Journal",
    institution: "Universitas Sumatera Utara",
    url: "https://talenta.usu.ac.id/index/search/search",
  },
  {
    name: "UNAND Jurnal Kesehatan",
    institution: "Universitas Andalas",
    url: "https://jurnal.fk.unand.ac.id/index.php/jka/search/search",
  },
];

export const INDONESIAN_INSTITUTION_FEEDS = [
  { name: "Berita UGM", institution: "Universitas Gadjah Mada", url: "https://ugm.ac.id/id/feed/" },
  { name: "Berita UNDIP", institution: "Universitas Diponegoro", url: "https://www.undip.ac.id/feed" },
  { name: "Prasetya UB", institution: "Universitas Brawijaya", url: "https://prasetya.ub.ac.id/feed/" },
  { name: "Artikel UII", institution: "Universitas Islam Indonesia", url: "https://www.uii.ac.id/feed/" },
  { name: "Artikel Telkom University", institution: "Telkom University", url: "https://telkomuniversity.ac.id/feed/" },
];

function parseOjsHtml(
  html: string,
  portalName: string,
  institution: string,
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL"
): { results: SearchResultItem[]; parsedCount: number } {
  const results: SearchResultItem[] = [];
  const seenUrls = new Set<string>();
  let parsedCount = 0;

  // Match OJS 3 obj_article_summary blocks
  const ojs3Blocks = html.split(/<div[^>]*class="[^"]*obj_article_summary[^"]*"[^>]*>/i).slice(1);
  for (let i = 0; i < ojs3Blocks.length; i++) {
    const chunk = ojs3Blocks[i].slice(0, 2600);
    const linkMatch = chunk.match(/<a[^>]+href="(https?:\/\/[^"]*article\/view\/\d+[^"]*)"[^>]*>([\s\S]*?)<\/a>/i);
    if (!linkMatch) continue;
    const href = safeExternalUrl(linkMatch[1]);
    const title = cleanText(linkMatch[2]);
    if (!title || !href || seenUrls.has(href)) continue;
    seenUrls.add(href);
    parsedCount++;

    const authMatch = chunk.match(/<div[^>]*class="[^"]*authors[^"]*"[^>]*>([\s\S]*?)<\/div>/i);
    const authors = cleanText(authMatch?.[1] ?? "");
    const pubMatch = chunk.match(/<div[^>]*class="[^"]*published[^"]*"[^>]*>([\s\S]*?)<\/div>/i);
    const pubDate = extractOjsDate(cleanText(pubMatch?.[1] ?? "") || cleanText(chunk));
    const subMatch = chunk.match(/<span[^>]*class="[^"]*subtitle[^"]*"[^>]*>([\s\S]*?)<\/span>/i);
    const venue = cleanText(subMatch?.[1] ?? "") || portalName;

    const { score, matchedTerms } = computeRelevance(
      title,
      "",
      `${authors} ${venue} ${institution} ${href}`,
      query,
      expandedTerms
    );
    if (score <= 0) continue;

    results.push({
      id: makeId("ojs3", href, i),
      title,
      summary: `Publikasi ilmiah dari ${institution} (${venue}).`,
      authors,
      venue,
      publishedDate: pubDate,
      year: extractYear(pubDate),
      category,
      url: href,
      doi: null,
      publisher: institution,
      language: "ID",
      sourceName: portalName,
      relevanceScore: score,
      matchedTerms,
      countryCode: "ID",
    });
  }

  // Fallback for OJS Bootstrap / OJS 2 tables (UNDIP, UNS, UII)
  if (ojs3Blocks.length === 0) {
    // OJS Bootstrap cards (.article_name)
    const bsRegex =
      /<a[^>]+href="(https?:\/\/[^"]*article\/view\/\d+)"[^>]*class="[^"]*article_name[^"]*"[^>]*>([\s\S]*?)<\/a>/gi;
    let bsM: RegExpExecArray | null;
    while ((bsM = bsRegex.exec(html)) !== null) {
      const href = safeExternalUrl(bsM[1]);
      const title = cleanText(bsM[2]);
      if (!title || !href || seenUrls.has(href)) continue;
      seenUrls.add(href);
      parsedCount++;
      const surrounding = cleanText(html.slice(Math.max(0, bsM.index - 100), bsM.index + 900));
      const pubDate = extractOjsDate(surrounding);
      const { score, matchedTerms } = computeRelevance(title, "", `${institution} ${href}`, query, expandedTerms);
      if (score <= 0) continue;
      results.push({
        id: makeId("ojsbs", href, results.length),
        title,
        summary: `Publikasi ilmiah dari ${institution}.`,
        authors: "",
        venue: portalName,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url: href,
        doi: null,
        publisher: institution,
        language: "ID",
        sourceName: portalName,
        relevanceScore: score,
        matchedTerms,
        countryCode: "ID",
      });
    }

    // OJS 2 table layout (UNDIP, UNS)
    const trChunks = html.split(/<tr[^>]*>/i);
    for (let i = 0; i < trChunks.length; i++) {
      const row = trChunks[i];
      const artM = row.match(/href="(https?:\/\/[^"]*article\/view\/\d+)/i);
      if (!artM) continue;
      const href = safeExternalUrl(artM[1]);
      if (!href || seenUrls.has(href)) continue;

      const nextRow = trChunks[i + 1] ?? "";
      const journalM = row.match(/<a[^>]+href="https?:\/\/[^"]*\/index\.php\/[^"\/]+"[^>]*>([\s\S]*?)<\/a>/i);
      const venue = cleanText(journalM?.[1] ?? "") || portalName;
      const pubDate = extractOjsDate(cleanText(row));

      let title = "";
      let authors = "";
      const tdNextM = nextRow.match(/<td[^>]*>([\s\S]*?)(?:<p[^>]*>([\s\S]*?)<\/p>)?<\/td>/i);
      if (tdNextM && !/article\/view/i.test(nextRow)) {
        title = cleanText(tdNextM[1]);
        authors = cleanText(tdNextM[2] ?? "");
      }
      if (!title || title.length < 8) {
        const tdsSame = [...row.matchAll(/<td[^>]*>([\s\S]*?)<\/td>/gi)].map((m) => cleanText(m[1]));
        if (tdsSame.length >= 3 && tdsSame[2].length > 10) {
          title = tdsSame[2];
          authors = cleanText(nextRow);
        }
      }
      if (!title || title.length < 8) continue;
      seenUrls.add(href);
      parsedCount++;

      const { score, matchedTerms } = computeRelevance(
        title,
        "",
        `${authors} ${venue} ${institution} ${href}`,
        query,
        expandedTerms
      );
      if (score <= 0) continue;

      results.push({
        id: makeId("ojs2", href, i),
        title,
        summary: `Publikasi ilmiah dari ${institution} (${venue}).`,
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url: href,
        doi: null,
        publisher: institution,
        language: "ID",
        sourceName: portalName,
        relevanceScore: score,
        matchedTerms,
        countryCode: "ID",
      });
    }
  }

  return { results, parsedCount };
}

export async function searchIndonesianOjsPortals(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number
): Promise<{ results: SearchResultItem[]; statuses: SourceExecutionStatus[] }> {
  const rankedPortals = sourceMonitor.rankSources(INDONESIAN_OJS_PORTALS, (p) => p.name);
  const jobs = rankedPortals.map(async (portal) => {
    const t0 = Date.now();
    try {
      const url = `${portal.url}?query=${encodeURIComponent(query)}&searchPage=${page}`;
      const html = await fetchAdaptiveText(url, {
        connectTimeoutMs: 3500,
        readTimeoutMs: 6000,
        maxRetries: 1,
        sourceKey: portal.name,
      });
      const { results, parsedCount } = parseOjsHtml(
        html,
        portal.name,
        portal.institution,
        query,
        expandedTerms,
        category
      );
      return {
        results,
        status: {
          sourceName: portal.name,
          category,
          status: (results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN") as SourceStatusCode,
          rssStage: "API" as const,
          count: results.length,
          rawItemsReceived: parsedCount,
          parsedItemsCount: parsedCount,
          relevantCount: results.length,
          duplicateCount: 0,
          errorMessage: "",
          supportsPagination: true,
          paginationNote: `searchPage ${page}`,
          elapsedMs: Date.now() - t0,
        },
      };
    } catch (err) {
      return { results: [], status: makeErrorStatus(portal.name, category, err, Date.now() - t0, true) };
    }
  });
  const settled = await Promise.all(jobs);
  return {
    results: settled.flatMap((s) => s.results),
    statuses: settled.map((s) => s.status),
  };
}

export async function searchIndonesianJournalDirectoryIdOnly(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  pageSize = 35
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Jurnal Nasional Indonesia";
  const countryQuery = `(${query}) AND bibjson.journal.country:ID`;
  const url = `https://doaj.org/api/search/articles/${encodeURIComponent(countryQuery)}?page=${page}&pageSize=${Math.min(pageSize, 100)}`;

  try {
    const body = await fetchAdaptiveText(url, {
      connectTimeoutMs: 4000,
      readTimeoutMs: 7500,
      maxRetries: 1,
      sourceKey: sourceName,
    });
    const data = JSON.parse(body) as { results?: Array<{ bibjson?: Record<string, unknown> }> };
    const items = data.results ?? [];
    const results: SearchResultItem[] = [];

    items.forEach((raw, idx) => {
      const bib = raw.bibjson ?? {};
      const journal = (bib.journal as { title?: string; publisher?: string; country?: string; language?: string[] } | undefined) ?? {};
      if (String(journal.country ?? "").toUpperCase().trim() !== "ID") return;

      const title = cleanText(bib.title);
      const venue = cleanText(journal.title);
      const publisher = cleanText(journal.publisher);
      if (!title || !venue || !publisher) return;

      const summary = cleanText(bib.abstract);
      const authorArr = Array.isArray(bib.author) ? (bib.author as Array<{ name?: string }>) : [];
      const authors = authorArr.slice(0, 8).map((a) => cleanText(a.name)).filter(Boolean).join(", ");
      const langs = Array.isArray(journal.language) ? journal.language.slice(0, 2).join(", ") : "";
      const idents = Array.isArray(bib.identifier) ? (bib.identifier as Array<{ type?: string; id?: string }>) : [];
      const doi = idents.find((x) => x.type === "doi" && x.id)?.id ?? null;

      const links = Array.isArray(bib.link) ? (bib.link as Array<{ url?: string }>) : [];
      let linkUrl = "";
      for (const l of links) {
        const cand = safeExternalUrl(l.url);
        if (!cand) continue;
        if (cand.includes("doaj.org") || cand.includes("doi.org")) continue;
        linkUrl = cand;
        break;
      }
      if (!linkUrl) return;

      const y = bib.year ? String(bib.year) : "";
      const m = bib.month ? String(bib.month).padStart(2, "0") : "";
      const pubDate = y && m ? `${y}-${m}` : y;
      const kw = Array.isArray(bib.keywords) ? bib.keywords.join(" ") : "";
      const { score, matchedTerms } = computeRelevance(
        title,
        summary,
        `${authors} ${venue} ${publisher} ${kw}`,
        query,
        expandedTerms
      );
      if (score <= 0) return;

      const candItem: SearchResultItem = {
        id: makeId("idj", linkUrl, idx),
        title,
        summary,
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url: linkUrl,
        doi,
        publisher,
        language: langs.toUpperCase() || "ID",
        sourceName: `${venue} (${publisher})`,
        relevanceScore: score,
        matchedTerms,
        countryCode: "ID",
      };
      if (validateIndonesianSource(candItem).accepted) {
        results.push(candItem);
      }
    });

    return {
      results,
      status: {
        sourceName,
        category,
        status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
        rssStage: "API",
        count: results.length,
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Batch ${page} (Jurnal ID)`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchIndonesianInstitutionArticles(
  query: string,
  expandedTerms: string[]
): Promise<{ results: SearchResultItem[]; statuses: SourceExecutionStatus[] }> {
  const rankedFeeds = sourceMonitor.rankSources(INDONESIAN_INSTITUTION_FEEDS, (f) => f.name);
  const jobs = rankedFeeds.map(async (feed) => {
    const t0 = Date.now();
    try {
      const xml = await fetchAdaptiveText(feed.url, {
        connectTimeoutMs: 3500,
        readTimeoutMs: 6000,
        maxRetries: 1,
        sourceKey: feed.name,
        cacheTtlSec: 90,
      });
      const parsed = xmlParser.parse(xml.trim()) as {
        rss?: { channel?: { item?: unknown } };
        feed?: { entry?: unknown };
      };
      const rawItems = parsed.rss?.channel?.item ?? parsed.feed?.entry ?? [];
      const arr = Array.isArray(rawItems) ? rawItems : rawItems ? [rawItems] : [];
      const results: SearchResultItem[] = [];
      arr.forEach((rawObj, idx) => {
        const raw = rawObj as Record<string, unknown>;
        const title = cleanText(raw.title);
        const url = safeExternalUrl(typeof raw.link === "string" ? raw.link : "");
        if (!title || !url) return;
        const summary = cleanText(raw.description || raw.summary || raw["content:encoded"]);
        const authors = cleanText(raw.author || raw["dc:creator"]);
        const pubDate = cleanText(raw.pubDate || raw.published || raw.updated).slice(0, 25);
        const { score, matchedTerms } = computeRelevance(
          title,
          summary,
          `${feed.institution} ${authors} ${url}`,
          query,
          expandedTerms
        );
        if (score < 5) return;
        results.push({
          id: makeId("inst", url, idx),
          title,
          summary,
          authors,
          venue: feed.institution,
          publishedDate: pubDate,
          year: extractYear(pubDate),
          category: "ARTIKEL",
          url,
          doi: null,
          publisher: feed.institution,
          language: "ID",
          sourceName: feed.name,
          relevanceScore: score,
          matchedTerms,
          countryCode: "ID",
        });
      });
      return {
        results,
        status: {
          sourceName: feed.name,
          category: "ARTIKEL" as const,
          status: (results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN") as SourceStatusCode,
          rssStage: "API" as const,
          count: results.length,
          rawItemsReceived: arr.length,
          parsedItemsCount: arr.length,
          relevantCount: results.length,
          duplicateCount: 0,
          errorMessage: "",
          supportsPagination: false,
          paginationNote: "RSS institusi Indonesia",
          elapsedMs: Date.now() - t0,
        },
      };
    } catch (err) {
      return { results: [], status: makeErrorStatus(feed.name, "ARTIKEL", err, Date.now() - t0, false) };
    }
  });
  const settled = await Promise.all(jobs);
  return {
    results: settled.flatMap((s) => s.results),
    statuses: settled.map((s) => s.status),
  };
}

export async function searchIndonesianInstitutionWebArticles(
  query: string,
  expandedTerms: string[],
  page: number
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Portal Institusi & Universitas Indonesia";
  const batches = buildQueryBatches(query, expandedTerms);
  const term = batches[Math.min(Math.max(0, page - 1), Math.max(0, batches.length - 1))] ?? query;
  const scopedQ = `${term} (site:ac.id OR site:brin.go.id OR site:kemdikbud.go.id OR site:kemkes.go.id OR site:bi.go.id OR site:bps.go.id OR site:upi.edu OR site:neliti.com)`;
  const rssUrl = `https://news.google.com/rss/search?q=${encodeURIComponent(scopedQ)}&hl=id&gl=ID&ceid=ID:id`;

  try {
    const xml = await fetchAdaptiveText(rssUrl, {
      connectTimeoutMs: 3500,
      readTimeoutMs: 6000,
      maxRetries: 1,
      sourceKey: sourceName,
    });
    const parsed = xmlParser.parse(xml.trim()) as { rss?: { channel?: { item?: unknown } } };
    const rawItems = parsed.rss?.channel?.item ?? [];
    const items = Array.isArray(rawItems) ? rawItems : rawItems ? [rawItems] : [];
    const results: SearchResultItem[] = [];
    const rejectedLog: RejectedSourceRecord[] = [];

    items.forEach((rawObj, idx) => {
      const raw = rawObj as Record<string, unknown>;
      const title = cleanText(raw.title);
      const url = safeExternalUrl(typeof raw.link === "string" ? raw.link : "");
      if (!title || !url) return;
      const summary = cleanText(raw.description || raw.summary);
      const pubDate = cleanText(raw.pubDate || raw.published || raw.updated).slice(0, 25);
      const sourceObj = raw.source as { "#text"?: string; "@_url"?: string } | string | undefined;
      const mediaName = cleanText(typeof sourceObj === "string" ? sourceObj : sourceObj?.["#text"]);
      const sourceHref = typeof sourceObj === "object" && sourceObj ? safeExternalUrl(sourceObj["@_url"]) : "";
      if (!mediaName || !sourceHref) return;

      const { score, matchedTerms } = computeRelevance(title, summary, `${mediaName} ${sourceHref}`, query, expandedTerms);
      if (score < 4) return;

      const cand: SearchResultItem = {
        id: makeId("instweb", url, idx),
        title,
        summary,
        authors: "",
        venue: mediaName,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category: "ARTIKEL",
        url,
        doi: null,
        publisher: mediaName,
        language: "ID",
        sourceName: mediaName,
        relevanceScore: score,
        matchedTerms,
        sourceUrl: sourceHref,
        countryCode: "ID",
      };
      const verdict = validateIndonesianSource(cand);
      if (verdict.accepted) {
        results.push(cand);
      } else {
        rejectedLog.push({
          sourceName: cand.sourceName,
          publisher: cand.publisher,
          url: cand.url,
          domain: verdict.domain,
          reason: verdict.reason,
        });
      }
    });

    return {
      results,
      status: {
        sourceName,
        category: "ARTIKEL",
        status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
        rssStage: "API",
        count: results.length,
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Batch institusi #${page}`,
        elapsedMs: Date.now() - t0,
        rejectedSources: rejectedLog,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, "ARTIKEL", err, Date.now() - t0, true) };
  }
}

export async function searchIndonesianUniversityOai(
  query: string,
  expandedTerms: string[]
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Repository & Jurnal Universitas Indonesia (OAI)";
  const endpoints = sourceMonitor.rankSources(
    [
      { label: "UI ScholarHub", inst: "Universitas Indonesia", url: "https://scholarhub.ui.ac.id/do/oai/?verb=ListRecords&metadataPrefix=oai_dc" },
      { label: "ITB Journals", inst: "Institut Teknologi Bandung", url: "https://journals.itb.ac.id/index.php/index/oai?verb=ListRecords&metadataPrefix=oai_dc" },
      { label: "IPB Journal OAI", inst: "Institut Pertanian Bogor", url: "https://journal.ipb.ac.id/index.php/index/oai?verb=ListRecords&metadataPrefix=oai_dc" },
      { label: "UNDIP E-Journal OAI", inst: "Universitas Diponegoro", url: "https://ejournal.undip.ac.id/index.php/index/oai?verb=ListRecords&metadataPrefix=oai_dc" },
      { label: "UB Journal OAI", inst: "Universitas Brawijaya", url: "https://jurnal.ub.ac.id/index.php/index/oai?verb=ListRecords&metadataPrefix=oai_dc" },
      { label: "BRIN E-Journal OAI", inst: "Badan Riset dan Inovasi Nasional", url: "https://ejournal.brin.go.id/index.php/index/oai?verb=ListRecords&metadataPrefix=oai_dc" },
      {
        label: "Telkom University OpenLibrary",
        inst: "Telkom University",
        url: "https://openlibrarypublications.telkomuniversity.ac.id/index.php/index/oai?verb=ListRecords&metadataPrefix=oai_dc",
      },
    ],
    (item) => item.label
  );

  const results: SearchResultItem[] = [];
  const errors: string[] = [];
  let rawTotal = 0;
  let parsedTotal = 0;

  await Promise.all(
    endpoints.map(async ({ label, inst, url }) => {
      try {
        const xml = await fetchAdaptiveText(url, {
          connectTimeoutMs: 3500,
          readTimeoutMs: 5500,
          maxRetries: 0,
          sourceKey: label,
          cacheTtlSec: 120,
        });
        const parsed = xmlParser.parse(xml) as { "OAI-PMH"?: { ListRecords?: { record?: unknown } } };
        const rawRecs = parsed["OAI-PMH"]?.ListRecords?.record;
        const recs = Array.isArray(rawRecs) ? rawRecs : rawRecs ? [rawRecs] : [];
        rawTotal += recs.length;
        recs.forEach((r: Record<string, unknown>, idx: number) => {
          const meta = (r.metadata as Record<string, Record<string, unknown>> | undefined)?.["oai_dc:dc"] ?? {};
          const title = cleanText(Array.isArray(meta["dc:title"]) ? meta["dc:title"][0] : meta["dc:title"]);
          if (!title) return;
          parsedTotal++;
          const summary = cleanText(
            Array.isArray(meta["dc:description"]) ? meta["dc:description"][0] : meta["dc:description"]
          );
          const creatorsRaw = meta["dc:creator"];
          const creators = (Array.isArray(creatorsRaw) ? creatorsRaw : creatorsRaw ? [creatorsRaw] : [])
            .slice(0, 6)
            .map(cleanText)
            .filter(Boolean)
            .join(", ");
          const pubDate = cleanText(Array.isArray(meta["dc:date"]) ? meta["dc:date"][0] : meta["dc:date"]).slice(0, 10);
          const publisher =
            cleanText(Array.isArray(meta["dc:publisher"]) ? meta["dc:publisher"][0] : meta["dc:publisher"]) || inst;
          const lang = cleanText(
            Array.isArray(meta["dc:language"]) ? meta["dc:language"][0] : meta["dc:language"] || "ID"
          ).toUpperCase();
          const identsRaw = meta["dc:identifier"];
          const idents = (Array.isArray(identsRaw) ? identsRaw : identsRaw ? [identsRaw] : []).map(cleanText);
          const linkUrl = idents.map(safeExternalUrl).find(Boolean) ?? "";
          const doiIdent = idents.find((x) => x.includes("10.") && x.includes("/")) ?? null;
          const doi = doiIdent ? doiIdent.replace(/^https?:\/\/(dx\.)?doi\.org\//, "") : null;
          if (!linkUrl) return;
          const { score, matchedTerms } = computeRelevance(
            title,
            summary,
            `${creators} ${publisher} ${inst}`,
            query,
            expandedTerms
          );
          if (score < 8) return;
          results.push({
            id: makeId("idoai", linkUrl, idx),
            title,
            summary,
            authors: creators,
            venue: label,
            publishedDate: pubDate,
            year: extractYear(pubDate),
            category: "JURNAL",
            url: linkUrl,
            doi,
            publisher,
            language: lang,
            sourceName: label,
            relevanceScore: score,
            matchedTerms,
            countryCode: "ID",
          });
        });
      } catch (err) {
        errors.push(`${label}: ${err instanceof Error ? err.message : String(err)}`);
      }
    })
  );

  return {
    results,
    status: {
      sourceName,
      category: "JURNAL",
      status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
      rssStage: "API",
      count: results.length,
      rawItemsReceived: rawTotal,
      parsedItemsCount: parsedTotal,
      relevantCount: results.length,
      duplicateCount: 0,
      errorMessage: errors.join("; "),
      supportsPagination: false,
      paginationNote: "OAI-PMH repositori & jurnal perguruan tinggi Indonesia",
      elapsedMs: Date.now() - t0,
    },
  };
}

export async function searchGaruda(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL" = "JURNAL",
  page = 1
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "GARUDA Kemdikbud";
  try {
    const html = await fetchAdaptiveText(
      `https://garuda.kemdikbud.go.id/documents?q=${encodeURIComponent(query)}&page=${page}`,
      { connectTimeoutMs: 3500, readTimeoutMs: 4500, maxRetries: 0, sourceKey: sourceName }
    );
    const blocks = html.split(/class="[^"]*(?:article-item|document-item)[^"]*"/i).slice(1, 31);
    const results: SearchResultItem[] = [];
    blocks.forEach((chunk, idx) => {
      const aMatch = chunk.match(/<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/i);
      if (!aMatch) return;
      const rawHref = aMatch[1].trim();
      const url = safeExternalUrl(rawHref.startsWith("/") ? `https://garuda.kemdikbud.go.id${rawHref}` : rawHref);
      const title = cleanText(aMatch[2]);
      if (!title || !url) return;
      const summary = cleanText(chunk.slice(0, 1400));
      const { score, matchedTerms } = computeRelevance(title, summary, "GARUDA Kemdikbud", query, expandedTerms);
      if (score <= 0) return;
      const pubDate = extractOjsDate(summary);
      results.push({
        id: makeId("garuda", url, idx),
        title,
        summary,
        authors: "",
        venue: "Portal GARUDA Kemdikbud",
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi: null,
        publisher: "GARUDA Kemdikbud",
        language: "ID",
        sourceName,
        relevanceScore: score,
        matchedTerms,
        countryCode: "ID",
      });
    });
    return {
      results,
      status: {
        sourceName,
        category,
        status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
        rssStage: "API",
        count: results.length,
        rawItemsReceived: blocks.length,
        parsedItemsCount: blocks.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchSinta(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL" = "JURNAL",
  page = 1
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "SINTA Kemdikbud";
  try {
    const html = await fetchAdaptiveText(
      `https://sinta.kemdikbud.go.id/journals?q=${encodeURIComponent(query)}&page=${page}`,
      {
        connectTimeoutMs: 3500,
        readTimeoutMs: 4500,
        maxRetries: 0,
        sourceKey: sourceName,
        userAgent: "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)",
      }
    );
    const blocks = html.split(/class="[^"]*(?:list-item|journal-item)[^"]*"/i).slice(1, 31);
    const results: SearchResultItem[] = [];
    blocks.forEach((chunk, idx) => {
      const aMatch = chunk.match(/<a[^>]+href="([^"]*\/journals\/profile\/[^"]*)"[^>]*>([\s\S]*?)<\/a>/i);
      if (!aMatch) return;
      const rawHref = aMatch[1].trim();
      const url = safeExternalUrl(rawHref.startsWith("/") ? `https://sinta.kemdikbud.go.id${rawHref}` : rawHref);
      const title = cleanText(aMatch[2]);
      if (!title || !url) return;
      const summary = cleanText(chunk.slice(0, 1200));
      const { score, matchedTerms } = computeRelevance(title, summary, "SINTA Kemdikbud", query, expandedTerms);
      if (score <= 0) return;
      const pubDate = extractOjsDate(summary);
      results.push({
        id: makeId("sinta", url, idx),
        title,
        summary: "Jurnal terakreditasi SINTA Kemdikbud.",
        authors: "",
        venue: title,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi: null,
        publisher: "SINTA Kemdikbud",
        language: "ID",
        sourceName,
        relevanceScore: score,
        matchedTerms,
        countryCode: "ID",
      });
    });
    return {
      results,
      status: {
        sourceName,
        category,
        status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
        rssStage: "API",
        count: results.length,
        rawItemsReceived: blocks.length,
        parsedItemsCount: blocks.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchNeliti(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL" = "JURNAL",
  page = 1
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Neliti Indonesia";
  try {
    const html = await fetchAdaptiveText(
      `https://www.neliti.com/id/search?q=${encodeURIComponent(query)}&page=${page}`,
      { connectTimeoutMs: 3500, readTimeoutMs: 5000, maxRetries: 0, sourceKey: sourceName }
    );
    const blocks = html.split(/class="[^"]*(?:search-result|publication-item)[^"]*"/i).slice(1, 31);
    const results: SearchResultItem[] = [];
    blocks.forEach((chunk, idx) => {
      const aMatch = chunk.match(/<a[^>]+href="([^"]*publications[^"]*)"[^>]*>([\s\S]*?)<\/a>/i);
      if (!aMatch) return;
      const rawHref = aMatch[1].trim();
      const url = safeExternalUrl(rawHref.startsWith("/") ? `https://www.neliti.com${rawHref}` : rawHref);
      const title = cleanText(aMatch[2]);
      if (!title || !url) return;
      const summary = cleanText(chunk.slice(0, 1400));
      const { score, matchedTerms } = computeRelevance(title, summary, "Neliti Indonesia", query, expandedTerms);
      if (score <= 0) return;
      const pubDate = extractOjsDate(summary);
      results.push({
        id: makeId("neliti", url, idx),
        title,
        summary,
        authors: "",
        venue: "Neliti Repositori Riset Indonesia",
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi: null,
        publisher: "Neliti Indonesia",
        language: "ID",
        sourceName,
        relevanceScore: score,
        matchedTerms,
        countryCode: "ID",
      });
    });
    return {
      results,
      status: {
        sourceName,
        category,
        status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
        rssStage: "API",
        count: results.length,
        rawItemsReceived: blocks.length,
        parsedItemsCount: blocks.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export const RSS_FEEDS = [
  { name: "ANTARA News (Terkini)", url: "https://www.antaranews.com/rss/terkini.xml", lang: "ID" },
  { name: "ANTARA News (Ekonomi)", url: "https://www.antaranews.com/rss/ekonomi.xml", lang: "ID" },
  { name: "ANTARA News (Tekno)", url: "https://www.antaranews.com/rss/tekno.xml", lang: "ID" },
  { name: "ANTARA News (Olahraga)", url: "https://www.antaranews.com/rss/olahraga.xml", lang: "ID" },
  { name: "ANTARA News (Sepakbola)", url: "https://www.antaranews.com/rss/sepakbola.xml", lang: "ID" },
  { name: "ANTARA News (Hiburan)", url: "https://www.antaranews.com/rss/hiburan.xml", lang: "ID" },
  { name: "ANTARA News (Dunia)", url: "https://www.antaranews.com/rss/dunia.xml", lang: "ID" },
  { name: "detikNews", url: "https://news.detik.com/berita/rss", lang: "ID" },
  { name: "detikFinance", url: "https://finance.detik.com/rss", lang: "ID" },
  { name: "detikInet", url: "https://inet.detik.com/rss", lang: "ID" },
  { name: "detikHealth", url: "https://health.detik.com/rss", lang: "ID" },
  { name: "detikSport", url: "https://sport.detik.com/rss", lang: "ID" },
  { name: "detikSepakbola", url: "https://sport.detik.com/sepakbola/rss", lang: "ID" },
  { name: "CNN Indonesia (Nasional)", url: "https://www.cnnindonesia.com/nasional/rss", lang: "ID" },
  { name: "CNN Indonesia (Ekonomi)", url: "https://www.cnnindonesia.com/ekonomi/rss", lang: "ID" },
  { name: "CNN Indonesia (Teknologi)", url: "https://www.cnnindonesia.com/teknologi/rss", lang: "ID" },
  { name: "CNN Indonesia (Olahraga)", url: "https://www.cnnindonesia.com/olahraga/rss", lang: "ID" },
  { name: "CNN Indonesia (Hiburan)", url: "https://www.cnnindonesia.com/hiburan/rss", lang: "ID" },
  { name: "CNN Indonesia (Internasional)", url: "https://www.cnnindonesia.com/internasional/rss", lang: "ID" },
  { name: "CNBC Indonesia (News)", url: "https://www.cnbcindonesia.com/news/rss", lang: "ID" },
  { name: "CNBC Indonesia (Market)", url: "https://www.cnbcindonesia.com/market/rss", lang: "ID" },
  { name: "CNBC Indonesia (Tech)", url: "https://www.cnbcindonesia.com/tech/rss", lang: "ID" },
  { name: "Tempo (Nasional)", url: "https://rss.tempo.co/nasional", lang: "ID" },
  { name: "Tempo (Bisnis)", url: "https://rss.tempo.co/bisnis", lang: "ID" },
  { name: "Republika", url: "https://www.republika.co.id/rss", lang: "ID" },
  { name: "Media Indonesia", url: "https://mediaindonesia.com/feed", lang: "ID" },
  { name: "Liputan6", url: "https://feed.liputan6.com/rss/news", lang: "ID" },
  { name: "Katadata", url: "https://katadata.co.id/rss", lang: "ID" },
  { name: "Kumparan", url: "https://lapi.kumparan.com/v2.0/rss/", lang: "ID" },
  { name: "Okezone", url: "https://sindikasi.okezone.com/index.php/rss/0/RSS2.0", lang: "ID" },
  { name: "Sindonews", url: "https://nasional.sindonews.com/rss", lang: "ID" },
  { name: "VIVA", url: "https://www.viva.co.id/get/all", lang: "ID" },
];

async function executeThreeStageRss(
  feedName: string,
  feedUrl: string,
  lang: string,
  originalQuery: string,
  expandedTerms: string[],
  minRelevance: number,
  supportsPagination: boolean,
  paginationNote: string
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  let xml = "";
  try {
    xml = await fetchAdaptiveText(feedUrl, {
      connectTimeoutMs: 3500,
      readTimeoutMs: 6000,
      maxRetries: 1,
      sourceKey: feedName,
      cacheTtlSec: supportsPagination ? 0 : 90,
      userAgent: "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)",
    });
  } catch (err) {
    return { results: [], status: makeErrorStatus(feedName, "BERITA", err, Date.now() - t0, supportsPagination) };
  }

  let rawItemsList: unknown[] = [];
  try {
    const trimmed = xml.trim();
    if (!trimmed.startsWith("<")) {
      throw new Error("Respons bukan dokumen XML/RSS yang valid");
    }
    const parsed = xmlParser.parse(trimmed) as {
      rss?: { channel?: { item?: unknown } };
      "rdf:RDF"?: { item?: unknown };
      feed?: { entry?: unknown };
    };
    const rawItems = parsed.rss?.channel?.item ?? parsed["rdf:RDF"]?.item ?? parsed.feed?.entry ?? [];
    rawItemsList = Array.isArray(rawItems) ? rawItems : rawItems ? [rawItems] : [];
  } catch (err) {
    return {
      results: [],
      status: {
        sourceName: feedName,
        category: "BERITA",
        status: "PARSE ERROR",
        rssStage: "PARSE ERROR",
        count: 0,
        rawItemsReceived: 0,
        parsedItemsCount: 0,
        relevantCount: 0,
        duplicateCount: 0,
        errorMessage: `Gagal parse XML/RSS: ${err instanceof Error ? err.message : String(err)}`,
        supportsPagination,
        paginationNote,
        elapsedMs: Date.now() - t0,
      },
    };
  }

  if (rawItemsList.length === 0) {
    return {
      results: [],
      status: {
        sourceName: feedName,
        category: "BERITA",
        status: "TIDAK ADA HASIL RELEVAN",
        rssStage: "TIDAK ADA ARTIKEL",
        count: 0,
        rawItemsReceived: 0,
        parsedItemsCount: 0,
        relevantCount: 0,
        duplicateCount: 0,
        errorMessage: "Feed berhasil diambil tetapi berisi 0 artikel",
        supportsPagination,
        paginationNote,
        elapsedMs: Date.now() - t0,
      },
    };
  }

  let parsedValidCount = 0;
  const results: SearchResultItem[] = [];
  const rejectedLog: RejectedSourceRecord[] = [];

  rawItemsList.forEach((rawObj, idx) => {
    const raw = rawObj as Record<string, unknown>;
    const title = cleanText(raw.title);
    let linkCandidate = "";
    if (typeof raw.link === "string") {
      linkCandidate = raw.link;
    } else if (raw.link && typeof raw.link === "object") {
      const lObj = Array.isArray(raw.link) ? raw.link[0] : raw.link;
      linkCandidate =
        (lObj as { "@_href"?: string; "#text"?: string })["@_href"] ??
        (lObj as { "#text"?: string })["#text"] ??
        "";
    }
    const url = safeExternalUrl(linkCandidate);
    if (!title || !url) return;

    parsedValidCount++;
    const description = cleanText(raw.description);
    const summaryText = cleanText(raw.summary || raw["content:encoded"]);
    const fullSummary = summaryText && summaryText !== description ? `${description} ${summaryText}`.trim() : description || summaryText;
    const authors = cleanText(raw.author || raw["dc:creator"]);
    const pubDate = cleanText(raw.pubDate || raw.published || raw.updated || raw["dc:date"]).slice(0, 25);

    const sourceObj = raw.source as { "#text"?: string; "@_url"?: string } | string | undefined;
    const mediaName = cleanText(typeof sourceObj === "string" ? sourceObj : sourceObj?.["#text"]);
    const sourceHref = typeof sourceObj === "object" && sourceObj ? safeExternalUrl(sourceObj["@_url"]) : "";
    const resolvedSource = mediaName || feedName;
    const catText = Array.isArray(raw.category) ? raw.category.map(cleanText).join(" ") : cleanText(raw.category);

    const metaForMatch = `${resolvedSource} ${catText} ${pubDate} ${url}`;
    const { score, matchedTerms } = computeRelevance(
      title,
      fullSummary,
      metaForMatch,
      originalQuery,
      expandedTerms
    );
    if (score < minRelevance) return;

    const candItem: SearchResultItem = {
      id: makeId("rss", url, idx),
      title,
      summary: fullSummary,
      authors,
      venue: resolvedSource,
      publishedDate: pubDate,
      year: extractYear(pubDate),
      category: "BERITA",
      url,
      doi: null,
      publisher: resolvedSource,
      language: lang,
      sourceName: resolvedSource,
      relevanceScore: score,
      matchedTerms,
      ...(sourceHref ? { sourceUrl: sourceHref } : {}),
    };

    const verdict = validateIndonesianSource(candItem);
    if (verdict.accepted) {
      results.push(candItem);
    } else {
      rejectedLog.push({
        sourceName: candItem.sourceName,
        publisher: candItem.publisher,
        url: candItem.url,
        domain: verdict.domain,
        reason: verdict.reason,
      });
    }
  });

  return {
    results,
    status: {
      sourceName: feedName,
      category: "BERITA",
      status: results.length > 0 ? "BERHASIL" : "TIDAK ADA HASIL RELEVAN",
      rssStage: results.length > 0 ? "BERHASIL" : "TIDAK ADA ARTIKEL RELEVAN",
      count: results.length,
      rawItemsReceived: rawItemsList.length,
      parsedItemsCount: parsedValidCount,
      relevantCount: results.length,
      duplicateCount: 0,
      errorMessage: "",
      supportsPagination,
      paginationNote,
      elapsedMs: Date.now() - t0,
      rejectedSources: rejectedLog,
    },
  };
}

const INDONESIAN_MEDIA_SITE_ROTATION = [
  "(site:kompas.com OR site:tribunnews.com OR site:bisnis.com OR site:kontan.co.id OR site:tirto.id OR site:idntimes.com OR site:tempo.co OR site:detik.com)",
  "(site:antaranews.com OR site:cnnindonesia.com OR site:cnbcindonesia.com OR site:republika.co.id OR site:mediaindonesia.com OR site:liputan6.com OR site:kumparan.com)",
  "(site:katadata.co.id OR site:okezone.com OR site:sindonews.com OR site:viva.co.id OR site:jawapos.com OR site:suara.com OR site:merdeka.com OR site:beritasatu.com)",
  "(site:thejakartapost.com OR site:metrotvnews.com OR site:inews.id OR site:pikiran-rakyat.com OR site:rmol.id OR site:jpnn.com OR site:hukumonline.com)",
];

export async function searchAllNews(
  query: string,
  expandedTerms: string[],
  page: number
): Promise<{
  results: SearchResultItem[];
  statuses: SourceExecutionStatus[];
  batchesExhausted: boolean;
}> {
  const batches = buildQueryBatches(query, expandedTerms);
  const startIdx = (page - 1) * 2;
  const batchesExhausted = startIdx >= batches.length && page > INDONESIAN_MEDIA_SITE_ROTATION.length;

  const jobs: Array<Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }>> = [];

  if (startIdx < batches.length) {
    const primaryTerm = batches[startIdx];
    const secondaryTerm = batches[startIdx + 1] ?? null;

    jobs.push(
      executeThreeStageRss(
        `Media Berita Indonesia (${primaryTerm})`,
        `https://news.google.com/rss/search?q=${encodeURIComponent(primaryTerm)}&hl=id&gl=ID&ceid=ID:id`,
        "ID",
        query,
        expandedTerms,
        4,
        true,
        `Batch berita Indonesia #${startIdx + 1}`
      )
    );

    const siteGroup = INDONESIAN_MEDIA_SITE_ROTATION[(page - 1) % INDONESIAN_MEDIA_SITE_ROTATION.length];
    const idMediaQ = `${primaryTerm} ${siteGroup}`;
    jobs.push(
      executeThreeStageRss(
        `Media Nasional Indonesia (${primaryTerm})`,
        `https://news.google.com/rss/search?q=${encodeURIComponent(idMediaQ)}&hl=id&gl=ID&ceid=ID:id`,
        "ID",
        query,
        expandedTerms,
        4,
        true,
        `Batch media nasional #${page}`
      )
    );

    if (secondaryTerm) {
      jobs.push(
        executeThreeStageRss(
          `Media Berita Indonesia (${secondaryTerm})`,
          `https://news.google.com/rss/search?q=${encodeURIComponent(secondaryTerm)}&hl=id&gl=ID&ceid=ID:id`,
          "ID",
          query,
          expandedTerms,
          4,
          true,
          `Batch berita Indonesia #${startIdx + 2}`
        )
      );
    }
  } else if (page <= INDONESIAN_MEDIA_SITE_ROTATION.length) {
    const siteGroup = INDONESIAN_MEDIA_SITE_ROTATION[(page - 1) % INDONESIAN_MEDIA_SITE_ROTATION.length];
    const idMediaQ = `${query} ${siteGroup}`;
    jobs.push(
      executeThreeStageRss(
        `Media Nasional Indonesia (Rotasi #${page})`,
        `https://news.google.com/rss/search?q=${encodeURIComponent(idMediaQ)}&hl=id&gl=ID&ceid=ID:id`,
        "ID",
        query,
        expandedTerms,
        3.5,
        page < INDONESIAN_MEDIA_SITE_ROTATION.length,
        `Rotasi media nasional #${page}`
      )
    );
  }

  if (page === 1) {
    const rankedFeeds = sourceMonitor.rankSources(RSS_FEEDS, (f) => f.name);
    for (const feed of rankedFeeds) {
      jobs.push(
        executeThreeStageRss(
          feed.name,
          feed.url,
          feed.lang,
          query,
          expandedTerms,
          5,
          false,
          "RSS media Indonesia langsung"
        )
      );
    }
  }

  const settled = await Promise.all(jobs);
  return {
    results: settled.flatMap((s) => s.results),
    statuses: settled.map((s) => s.status),
    batchesExhausted,
  };
}
