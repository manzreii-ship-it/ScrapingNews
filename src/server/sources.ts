import { getRollingSevenYearCutoffIso } from "./dateFilter";
import { XMLParser } from "fast-xml-parser";
import {
  ConnectionError,
  RateLimitedError,
  ServerHttpError,
  TimeoutError,
  fetchAdaptiveText,
} from "./httpClient";
import { buildQueryBatches, computeRelevance } from "./keywordExpansion";
import { SearchResultItem, SourceExecutionStatus, SourceStatusCode } from "./types";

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

function classifyError(err: unknown): { status: SourceStatusCode; message: string } {
  if (err instanceof RateLimitedError) return { status: "RATE LIMITED", message: err.message };
  if (err instanceof TimeoutError) return { status: "TIMEOUT", message: err.message };
  if (err instanceof ServerHttpError) return { status: "SERVER ERROR", message: err.message };
  if (err instanceof ConnectionError) return { status: "CONNECTION ERROR", message: err.message };
  return { status: "CONNECTION ERROR", message: err instanceof Error ? err.message : String(err) };
}

function makeErrorStatus(
  sourceName: string,
  category: "ARTIKEL" | "JURNAL" | "BERITA",
  err: unknown,
  elapsedMs: number,
  supportsPagination = true
): SourceExecutionStatus {
  const { status, message } = classifyError(err);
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
    errorMessage: message,
    supportsPagination,
    paginationNote: "",
    elapsedMs,
  };
}

export async function searchCrossref(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  rows = 45
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Crossref";
  const offset = Math.max(0, (page - 1) * rows);
  const cutoffIso = getRollingSevenYearCutoffIso();
  const qs = new URLSearchParams({
    query,
    rows: String(Math.min(rows, 100)),
    offset: String(offset),
    mailto: "indodata.search@gmail.com",
    filter:
      category === "JURNAL"
        ? `type:journal-article,from-pub-date:${cutoffIso}`
        : `from-pub-date:${cutoffIso}`,
  });

  try {
    const body = await fetchAdaptiveText(`https://api.crossref.org/works?${qs.toString()}`, {
      connectTimeoutMs: 4500,
      readTimeoutMs: 9000,
      maxRetries: 1,
    });
    const data = JSON.parse(body) as { message?: { items?: Array<Record<string, unknown>> } };
    const items = data.message?.items ?? [];
    const results: SearchResultItem[] = [];
    items.forEach((raw, idx) => {
      const titles = Array.isArray(raw.title) ? raw.title : [];
      const title = cleanText(titles[0]);
      if (!title) return;
      const summary = cleanText(raw.abstract);
      const authorArr = Array.isArray(raw.author) ? (raw.author as Array<{ given?: string; family?: string }>) : [];
      const authors = authorArr
        .slice(0, 8)
        .map((a) => [a.given, a.family].filter(Boolean).join(" ").trim())
        .filter(Boolean)
        .join(", ");
      const container = Array.isArray(raw["container-title"]) ? raw["container-title"] : [];
      const venue = cleanText(container[0]);
      const doi = typeof raw.DOI === "string" ? raw.DOI : null;
      const url = safeExternalUrl(raw.URL) || (doi ? `https://doi.org/${doi}` : "");
      if (!url) return;

      let pubDate = "";
      for (const key of ["published-print", "published-online", "issued", "created"]) {
        const dp = (raw[key] as { "date-parts"?: number[][] } | undefined)?.["date-parts"]?.[0];
        if (Array.isArray(dp) && dp.length > 0) {
          pubDate = dp.slice(0, 3).map((n) => String(n).padStart(2, "0")).join("-");
          break;
        }
      }
      const publisher = cleanText(raw.publisher);
      const language = cleanText(raw.language).toUpperCase();
      const { score, matchedTerms } = computeRelevance(
        title,
        summary,
        `${authors} ${venue} ${publisher}`,
        query,
        expandedTerms
      );
      if (score <= 0) return;
      results.push({
        id: makeId("cr", url, idx),
        title,
        summary,
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher,
        language,
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Offset ${offset}, rows ${rows}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchDoaj(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  pageSize = 45
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "DOAJ";
  const url = `https://doaj.org/api/search/articles/${encodeURIComponent(query)}?page=${page}&pageSize=${Math.min(pageSize, 100)}`;

  try {
    const body = await fetchAdaptiveText(url, { connectTimeoutMs: 4000, readTimeoutMs: 7500, maxRetries: 1 });
    const data = JSON.parse(body) as { results?: Array<{ bibjson?: Record<string, unknown> }> };
    const items = data.results ?? [];
    const results: SearchResultItem[] = [];
    items.forEach((raw, idx) => {
      const bib = raw.bibjson ?? {};
      const title = cleanText(bib.title);
      if (!title) return;
      const summary = cleanText(bib.abstract);
      const authorArr = Array.isArray(bib.author) ? (bib.author as Array<{ name?: string }>) : [];
      const authors = authorArr.slice(0, 8).map((a) => cleanText(a.name)).filter(Boolean).join(", ");
      const journal = (bib.journal as { title?: string; publisher?: string; language?: string[] } | undefined) ?? {};
      const venue = cleanText(journal.title);
      const publisher = cleanText(journal.publisher);
      const langs = Array.isArray(journal.language) ? journal.language.slice(0, 2).join(", ") : "";
      const idents = Array.isArray(bib.identifier) ? (bib.identifier as Array<{ type?: string; id?: string }>) : [];
      const doi = idents.find((x) => x.type === "doi" && x.id)?.id ?? null;
      const links = Array.isArray(bib.link) ? (bib.link as Array<{ url?: string }>) : [];
      const linkUrl = safeExternalUrl(links.find((l) => l.url)?.url) || (doi ? `https://doi.org/${doi}` : "");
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
      results.push({
        id: makeId("doaj", linkUrl, idx),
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
        language: langs.toUpperCase(),
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}, pageSize ${pageSize}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchEuropePmc(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  pageSize = 35
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Europe PMC";
  // Use resultType=lite to prevent EBI 503/timeouts on heavy full-XML payloads
  const qs = new URLSearchParams({
    query,
    format: "json",
    resultType: "lite",
    page: String(page),
    pageSize: String(Math.min(pageSize, 50)),
  });

  try {
    const body = await fetchAdaptiveText(
      `https://www.ebi.ac.uk/europepmc/webservices/rest/search?${qs.toString()}`,
      { connectTimeoutMs: 4000, readTimeoutMs: 7000, maxRetries: 1 }
    );
    const data = JSON.parse(body) as { resultList?: { result?: Array<Record<string, unknown>> } };
    const items = data.resultList?.result ?? [];
    const results: SearchResultItem[] = [];
    items.forEach((raw, idx) => {
      const title = cleanText(raw.title);
      if (!title) return;
      const summary = cleanText(raw.abstractText);
      const authors = cleanText(raw.authorString);
      const venue = cleanText(raw.journalTitle) || "Europe PMC";
      const doi = typeof raw.doi === "string" ? raw.doi : null;
      const pmcid = typeof raw.pmcid === "string" ? raw.pmcid : "";
      const pmid = typeof raw.pmid === "string" ? raw.pmid : "";
      const url = doi
        ? `https://doi.org/${doi}`
        : pmcid
        ? `https://europepmc.org/article/PMC/${pmcid}`
        : pmid
        ? `https://europepmc.org/article/MED/${pmid}`
        : "";
      if (!url) return;
      const pubDate = cleanText(raw.firstPublicationDate || raw.pubYear);
      const language = cleanText(raw.language || "EN").toUpperCase();
      const { score, matchedTerms } = computeRelevance(title, summary, `${authors} ${venue}`, query, expandedTerms);
      if (score <= 0) return;
      results.push({
        id: makeId("epmc", url, idx),
        title,
        summary,
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher: "Europe PMC",
        language,
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}, pageSize ${pageSize} (lite)`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchOpenAire(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  size = 25
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "OpenAIRE";
  const qs = new URLSearchParams({
    keywords: query,
    format: "json",
    page: String(page),
    size: String(Math.min(size, 50)),
  });

  try {
    const body = await fetchAdaptiveText(`https://api.openaire.eu/search/publications?${qs.toString()}`, {
      connectTimeoutMs: 4000,
      readTimeoutMs: 7500,
      maxRetries: 1,
    });
    const data = JSON.parse(body) as {
      response?: { results?: { result?: Array<Record<string, unknown>> } };
    };
    const rawList = data.response?.results?.result;
    const items = Array.isArray(rawList) ? rawList : rawList ? [rawList] : [];
    const results: SearchResultItem[] = [];
    items.forEach((entry, idx) => {
      const entity = ((entry.metadata as Record<string, unknown> | undefined)?.["oaf:entity"] as Record<string, unknown> | undefined) ?? {};
      const resObj = (entity["oaf:result"] as Record<string, unknown> | undefined) ?? {};
      const titleRaw = Array.isArray(resObj.title) ? resObj.title[0] : resObj.title;
      const title = cleanText((titleRaw as { $?: string } | undefined)?.$ ?? titleRaw);
      if (!title) return;
      const descRaw = Array.isArray(resObj.description) ? resObj.description[0] : resObj.description;
      const summary = cleanText((descRaw as { $?: string } | undefined)?.$ ?? descRaw);
      const creatorsRaw = Array.isArray(resObj.creator) ? resObj.creator : resObj.creator ? [resObj.creator] : [];
      const authors = creatorsRaw
        .slice(0, 6)
        .map((c: unknown) => cleanText((c as { $?: string } | undefined)?.$ ?? c))
        .filter(Boolean)
        .join(", ");
      const pubDate = cleanText((resObj.dateofacceptance as { $?: string } | undefined)?.$ ?? resObj.dateofacceptance);
      const publisher = cleanText((resObj.publisher as { $?: string } | undefined)?.$ ?? resObj.publisher) || "OpenAIRE";
      const pidRaw = Array.isArray(resObj.pid) ? resObj.pid : resObj.pid ? [resObj.pid] : [];
      const doiObj = pidRaw.find((p: unknown) => (p as { "@classid"?: string })?.["@classid"] === "doi") as { $?: string } | undefined;
      const doi = doiObj?.$ ? cleanText(doiObj.$) : null;
      const instRaw = Array.isArray(resObj.children) ? resObj.children[0] : resObj.children;
      const webRef = ((instRaw as Record<string, unknown> | undefined)?.instance as Record<string, unknown> | undefined)?.webresource;
      const firstWeb = Array.isArray(webRef) ? webRef[0] : webRef;
      const url = safeExternalUrl((firstWeb as { url?: { $?: string } } | undefined)?.url?.$) || (doi ? `https://doi.org/${doi}` : "");
      if (!url) return;
      const { score, matchedTerms } = computeRelevance(title, summary, `${authors} ${publisher}`, query, expandedTerms);
      if (score <= 0) return;
      results.push({
        id: makeId("oaire", url, idx),
        title,
        summary,
        authors,
        venue: publisher,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher,
        language: "EN",
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}, size ${size}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchOpenAlex(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  perPage = 35,
  indonesianOnly = false
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = indonesianOnly ? "OpenAlex (ID Journals)" : "OpenAlex";
  const qs = new URLSearchParams({
    search: query,
    page: String(page),
    "per-page": String(Math.min(perPage, 100)),
    mailto: "indodata.search@gmail.com",
  });
  if (indonesianOnly) {
    qs.set("filter", "primary_location.source.country_code:ID");
  }

  try {
    const body = await fetchAdaptiveText(`https://api.openalex.org/works?${qs.toString()}`, {
      connectTimeoutMs: 3500,
      readTimeoutMs: 6500,
      maxRetries: 1,
    });
    const data = JSON.parse(body) as { results?: Array<Record<string, unknown>> };
    const items = data.results ?? [];
    const results: SearchResultItem[] = [];
    items.forEach((raw, idx) => {
      const title = cleanText(raw.title);
      if (!title) return;
      const inv = raw.abstract_inverted_index as Record<string, number[]> | undefined;
      let summary = "";
      if (inv && typeof inv === "object") {
        const words: Array<[number, string]> = [];
        for (const [w, positions] of Object.entries(inv)) {
          if (Array.isArray(positions)) {
            for (const p of positions) words.push([p, w]);
          }
        }
        words.sort((a, b) => a[0] - b[0]);
        summary = words.map((x) => x[1]).join(" ");
      }
      const authorships = Array.isArray(raw.authorships)
        ? (raw.authorships as Array<{ author?: { display_name?: string } }>)
        : [];
      const authors = authorships.slice(0, 8).map((a) => cleanText(a.author?.display_name)).filter(Boolean).join(", ");
      const prim =
        (raw.primary_location as
          | { landing_page_url?: string; source?: { display_name?: string; host_organization_name?: string } }
          | undefined) ?? {};
      const venue = cleanText(prim.source?.display_name);
      const publisher = cleanText(prim.source?.host_organization_name);
      const doiRaw = typeof raw.doi === "string" ? raw.doi : "";
      const doi = doiRaw ? doiRaw.replace(/^https?:\/\/doi\.org\//, "") : null;
      const url = safeExternalUrl(prim.landing_page_url) || safeExternalUrl(doiRaw) || safeExternalUrl(raw.id);
      if (!url) return;
      const pubDate = cleanText(raw.publication_date || raw.publication_year);
      const language = cleanText(raw.language).toUpperCase();
      const { score, matchedTerms } = computeRelevance(
        title,
        summary,
        `${authors} ${venue} ${publisher}`,
        query,
        expandedTerms
      );
      if (score <= 0) return;
      results.push({
        id: makeId("oa", url, idx),
        title,
        summary,
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher,
        language,
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}, per-page ${perPage}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchSemanticScholar(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  limit = 30
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Semantic Scholar";
  const offset = Math.max(0, (page - 1) * limit);
  const qs = new URLSearchParams({
    query,
    offset: String(offset),
    limit: String(Math.min(limit, 50)),
    fields: "title,abstract,authors,venue,year,publicationDate,externalIds,url,journal",
  });

  try {
    const body = await fetchAdaptiveText(
      `https://api.semanticscholar.org/graph/v1/paper/search?${qs.toString()}`,
      { connectTimeoutMs: 3500, readTimeoutMs: 6500, maxRetries: 0 }
    );
    const data = JSON.parse(body) as { data?: Array<Record<string, unknown>> };
    const items = data.data ?? [];
    const results: SearchResultItem[] = [];
    items.forEach((raw, idx) => {
      const title = cleanText(raw.title);
      if (!title) return;
      const summary = cleanText(raw.abstract);
      const authorArr = Array.isArray(raw.authors) ? (raw.authors as Array<{ name?: string }>) : [];
      const authors = authorArr.slice(0, 8).map((a) => cleanText(a.name)).filter(Boolean).join(", ");
      const journal = raw.journal as { name?: string } | undefined;
      const venue = cleanText(raw.venue || journal?.name);
      const extIds = (raw.externalIds as { DOI?: string } | undefined) ?? {};
      const doi = extIds.DOI ?? null;
      const url = safeExternalUrl(raw.url) || (doi ? `https://doi.org/${doi}` : "");
      if (!url) return;
      const pubDate = cleanText(raw.publicationDate || raw.year);
      const { score, matchedTerms } = computeRelevance(title, summary, `${authors} ${venue}`, query, expandedTerms);
      if (score <= 0) return;
      results.push({
        id: makeId("s2", url, idx),
        title,
        summary,
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher: "",
        language: "EN",
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: items.length,
        parsedItemsCount: items.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Offset ${offset}, limit ${limit}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchArxiv(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  maxResults = 25
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "arXiv";
  const start = Math.max(0, (page - 1) * maxResults);
  const qs = new URLSearchParams({
    search_query: `all:${query}`,
    start: String(start),
    max_results: String(Math.min(maxResults, 40)),
  });

  try {
    const xml = await fetchAdaptiveText(`https://export.arxiv.org/api/query?${qs.toString()}`, {
      connectTimeoutMs: 4000,
      readTimeoutMs: 7500,
      maxRetries: 1,
    });
    const parsed = xmlParser.parse(xml) as { feed?: { entry?: unknown } };
    const rawEntries = parsed.feed?.entry;
    const entries = Array.isArray(rawEntries) ? rawEntries : rawEntries ? [rawEntries] : [];
    const results: SearchResultItem[] = [];
    entries.forEach((e: Record<string, unknown>, idx: number) => {
      const title = cleanText(e.title);
      const url = safeExternalUrl(cleanText(e.id));
      if (!title || !url) return;
      const summary = cleanText(e.summary);
      const rawAuthors = Array.isArray(e.author) ? e.author : e.author ? [e.author] : [];
      const authors = rawAuthors
        .slice(0, 8)
        .map((a: Record<string, unknown>) => cleanText(a.name))
        .filter(Boolean)
        .join(", ");
      const pubDate = cleanText(e.published).slice(0, 10);
      const { score, matchedTerms } = computeRelevance(title, summary, authors, query, expandedTerms);
      if (score <= 0) return;
      results.push({
        id: makeId("arxiv", url, idx),
        title,
        summary,
        authors,
        venue: "arXiv Preprint",
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi: null,
        publisher: "Cornell University / arXiv",
        language: "EN",
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: entries.length,
        parsedItemsCount: entries.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Start ${start}, max_results ${maxResults}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchPubMed(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  retmax = 25
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "PubMed";
  const retstart = Math.max(0, (page - 1) * retmax);

  try {
    const searchUrl = `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=${encodeURIComponent(query)}&retstart=${retstart}&retmax=${Math.min(retmax, 50)}&retmode=json`;
    const searchBody = await fetchAdaptiveText(searchUrl, { connectTimeoutMs: 3500, readTimeoutMs: 6500, maxRetries: 1 });
    const searchJson = JSON.parse(searchBody) as { esearchresult?: { idlist?: string[] } };
    const ids = searchJson.esearchresult?.idlist ?? [];
    if (ids.length === 0) {
      return {
        results: [],
        status: {
          sourceName,
          category,
          status: "TIDAK ADA HASIL RELEVAN",
          rssStage: "API",
          count: 0,
          rawItemsReceived: 0,
          parsedItemsCount: 0,
          relevantCount: 0,
          duplicateCount: 0,
          errorMessage: "",
          supportsPagination: true,
          paginationNote: `retstart ${retstart}`,
          elapsedMs: Date.now() - t0,
        },
      };
    }

    const sumUrl = `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id=${ids.join(",")}&retmode=json`;
    const sumBody = await fetchAdaptiveText(sumUrl, { connectTimeoutMs: 3500, readTimeoutMs: 6500, maxRetries: 1 });
    const sumJson = JSON.parse(sumBody) as { result?: Record<string, Record<string, unknown>> };
    const recMap = sumJson.result ?? {};
    const results: SearchResultItem[] = [];
    ids.forEach((pmid, idx) => {
      const rec = recMap[pmid];
      if (!rec || typeof rec !== "object") return;
      const title = cleanText(rec.title);
      if (!title) return;
      const authorArr = Array.isArray(rec.authors) ? (rec.authors as Array<{ name?: string }>) : [];
      const authors = authorArr.slice(0, 8).map((a) => cleanText(a.name)).filter(Boolean).join(", ");
      const venue = cleanText(rec.fulljournalname || rec.source) || "PubMed";
      const pubDate = cleanText(rec.pubdate);
      const articleIds = Array.isArray(rec.articleids) ? (rec.articleids as Array<{ idtype?: string; value?: string }>) : [];
      const doi = articleIds.find((x) => x.idtype === "doi")?.value ?? null;
      const url = `https://pubmed.ncbi.nlm.nih.gov/${pmid}/`;
      const { score, matchedTerms } = computeRelevance(title, "", `${authors} ${venue}`, query, expandedTerms);
      if (score <= 0) return;
      results.push({
        id: makeId("pm", url, idx),
        title,
        summary: "",
        authors,
        venue,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher: "National Library of Medicine",
        language: "EN",
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: ids.length,
        parsedItemsCount: ids.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `retstart ${retstart}, retmax ${retmax}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchZenodo(
  query: string,
  expandedTerms: string[],
  category: "ARTIKEL" | "JURNAL",
  page: number,
  size = 25
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Zenodo";
  const qs = new URLSearchParams({ q: query, page: String(page), size: String(Math.min(size, 50)) });

  try {
    const body = await fetchAdaptiveText(`https://zenodo.org/api/records?${qs.toString()}`, {
      connectTimeoutMs: 3500,
      readTimeoutMs: 6500,
      maxRetries: 1,
    });
    const data = JSON.parse(body) as {
      hits?: { hits?: Array<{ metadata?: Record<string, unknown>; links?: { html?: string }; doi?: string }> };
    };
    const hits = data.hits?.hits ?? [];
    const results: SearchResultItem[] = [];
    hits.forEach((raw, idx) => {
      const meta = raw.metadata ?? {};
      const title = cleanText(meta.title);
      if (!title) return;
      const summary = cleanText(meta.description);
      const creators = Array.isArray(meta.creators) ? (meta.creators as Array<{ name?: string }>) : [];
      const authors = creators.slice(0, 8).map((c) => cleanText(c.name)).filter(Boolean).join(", ");
      const doi = typeof meta.doi === "string" ? meta.doi : typeof raw.doi === "string" ? raw.doi : null;
      const url = safeExternalUrl(raw.links?.html) || (doi ? `https://doi.org/${doi}` : "");
      if (!url) return;
      const pubDate = cleanText(meta.publication_date);
      const journalTitle = cleanText((meta.journal as { title?: string } | undefined)?.title) || "Zenodo Repository";
      const { score, matchedTerms } = computeRelevance(title, summary, `${authors} ${journalTitle}`, query, expandedTerms);
      if (score <= 0) return;
      results.push({
        id: makeId("zen", url, idx),
        title,
        summary,
        authors,
        venue: journalTitle,
        publishedDate: pubDate,
        year: extractYear(pubDate),
        category,
        url,
        doi,
        publisher: "CERN / Zenodo",
        language: cleanText(meta.language || "EN").toUpperCase(),
        sourceName,
        relevanceScore: score,
        matchedTerms,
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
        rawItemsReceived: hits.length,
        parsedItemsCount: hits.length,
        relevantCount: results.length,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}, size ${size}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, category, err, Date.now() - t0, true) };
  }
}

export async function searchGaruda(
  query: string,
  page: number
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "GARUDA";
  try {
    await fetchAdaptiveText(
      `https://garuda.kemdikbud.go.id/documents?q=${encodeURIComponent(query)}&page=${page}`,
      { connectTimeoutMs: 3000, readTimeoutMs: 4000, maxRetries: 0 }
    );
    return {
      results: [],
      status: {
        sourceName,
        category: "JURNAL",
        status: "TIDAK ADA HASIL RELEVAN",
        rssStage: "API",
        count: 0,
        rawItemsReceived: 0,
        parsedItemsCount: 0,
        relevantCount: 0,
        duplicateCount: 0,
        errorMessage: "",
        supportsPagination: true,
        paginationNote: `Page ${page}`,
        elapsedMs: Date.now() - t0,
      },
    };
  } catch (err) {
    return { results: [], status: makeErrorStatus(sourceName, "JURNAL", err, Date.now() - t0, true) };
  }
}

export async function searchIndonesianUniversityOai(
  query: string,
  expandedTerms: string[]
): Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }> {
  const t0 = Date.now();
  const sourceName = "Jurnal Universitas ID (OAI)";
  const endpoints = [
    { label: "UI ScholarHub", url: "https://scholarhub.ui.ac.id/do/oai/?verb=ListRecords&metadataPrefix=oai_dc" },
    { label: "Jurnal UGM", url: "https://jurnal.ugm.ac.id/index/oai?verb=ListRecords&metadataPrefix=oai_dc" },
  ];

  const results: SearchResultItem[] = [];
  const errors: string[] = [];
  let rawTotal = 0;
  let parsedTotal = 0;
  let hadTimeout = false;

  await Promise.all(
    endpoints.map(async ({ label, url }) => {
      try {
        const xml = await fetchAdaptiveText(url, { connectTimeoutMs: 3500, readTimeoutMs: 6000, maxRetries: 0 });
        const parsed = xmlParser.parse(xml) as {
          "OAI-PMH"?: { ListRecords?: { record?: unknown } };
        };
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
            cleanText(Array.isArray(meta["dc:publisher"]) ? meta["dc:publisher"][0] : meta["dc:publisher"]) || label;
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
            `${creators} ${publisher}`,
            query,
            expandedTerms
          );
          if (score < 10) return;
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
            sourceName,
            relevanceScore: score,
            matchedTerms,
          });
        });
      } catch (err) {
        if (err instanceof TimeoutError) hadTimeout = true;
        errors.push(`${label}: ${err instanceof Error ? err.message : String(err)}`);
      }
    })
  );

  let status: SourceStatusCode;
  if (results.length > 0) status = "BERHASIL";
  else if (parsedTotal > 0) status = "TIDAK ADA HASIL RELEVAN";
  else if (hadTimeout) status = "TIMEOUT";
  else if (errors.length === endpoints.length) status = "CONNECTION ERROR";
  else status = "TIDAK ADA HASIL RELEVAN";

  return {
    results,
    status: {
      sourceName,
      category: "JURNAL",
      status,
      rssStage: "API",
      count: results.length,
      rawItemsReceived: rawTotal,
      parsedItemsCount: parsedTotal,
      relevantCount: results.length,
      duplicateCount: 0,
      errorMessage: errors.join("; "),
      supportsPagination: false,
      paginationNote: "OAI-PMH batch terbaru (tanpa offset halaman)",
      elapsedMs: Date.now() - t0,
    },
  };
}

export const RSS_FEEDS = [
  { name: "Antara News (Terkini)", url: "https://www.antaranews.com/rss/terkini.xml", lang: "ID" },
  { name: "Antara News (Dunia)", url: "https://www.antaranews.com/rss/dunia.xml", lang: "ID" },
  { name: "Antara News (Ekonomi)", url: "https://www.antaranews.com/rss/ekonomi.xml", lang: "ID" },
  { name: "Antara News (Tekno)", url: "https://www.antaranews.com/rss/tekno.xml", lang: "ID" },
  { name: "Antara News (Hiburan)", url: "https://www.antaranews.com/rss/hiburan.xml", lang: "ID" },
  { name: "CNN Indonesia (Nasional)", url: "https://www.cnnindonesia.com/nasional/rss", lang: "ID" },
  { name: "CNN Indonesia (Internasional)", url: "https://www.cnnindonesia.com/internasional/rss", lang: "ID" },
  { name: "CNN Indonesia (Ekonomi)", url: "https://www.cnnindonesia.com/ekonomi/rss", lang: "ID" },
  { name: "CNN Indonesia (Teknologi)", url: "https://www.cnnindonesia.com/teknologi/rss", lang: "ID" },
  { name: "CNN Indonesia (Hiburan)", url: "https://www.cnnindonesia.com/hiburan/rss", lang: "ID" },
  { name: "CNBC Indonesia (News)", url: "https://www.cnbcindonesia.com/news/rss", lang: "ID" },
  { name: "CNBC Indonesia (Market)", url: "https://www.cnbcindonesia.com/market/rss", lang: "ID" },
  { name: "CNBC Indonesia (Tech)", url: "https://www.cnbcindonesia.com/tech/rss", lang: "ID" },
  { name: "Tempo (Nasional)", url: "https://rss.tempo.co/nasional", lang: "ID" },
  { name: "Tempo (Bisnis)", url: "https://rss.tempo.co/bisnis", lang: "ID" },
  { name: "Republika", url: "https://www.republika.co.id/rss", lang: "ID" },
  { name: "Liputan6", url: "https://feed.liputan6.com/rss/news", lang: "ID" },
  { name: "Okezone", url: "https://sindikasi.okezone.com/index.php/rss/0/RSS2.0", lang: "ID" },
  { name: "Sindonews", url: "https://nasional.sindonews.com/rss", lang: "ID" },
  { name: "Viva", url: "https://www.viva.co.id/get/all", lang: "ID" },
  { name: "Kumparan", url: "https://lapi.kumparan.com/v2.0/rss/", lang: "ID" },
  { name: "BBC World", url: "https://feeds.bbci.co.uk/news/world/rss.xml", lang: "EN" },
  { name: "BBC Tech", url: "https://feeds.bbci.co.uk/news/technology/rss.xml", lang: "EN" },
  { name: "Al Jazeera", url: "https://www.aljazeera.com/xml/rss/all.xml", lang: "EN" },
  { name: "NYT World", url: "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", lang: "EN" },
  { name: "DW World", url: "https://rss.dw.com/rdf/rss-en-world", lang: "EN" },
];

/**
 * Separated 3-stage RSS pipeline:
 * A. FETCH RSS -> checks network/HTTP/timeout/429
 * B. PARSE RSS -> parses XML/RSS/Atom/RDF -> checks PARSE ERROR or TIDAK ADA ARTIKEL
 * C. KEYWORD MATCHING -> checks title, description, summary, category, publishedDate, link
 */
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

  // Stage A: FETCH RSS
  let xml = "";
  try {
    xml = await fetchAdaptiveText(feedUrl, {
      connectTimeoutMs: 3500,
      readTimeoutMs: 6000,
      maxRetries: 1,
      userAgent: "Mozilla/5.0 (compatible; IndoDataLiveSearch/1.0)",
    });
  } catch (err) {
    return {
      results: [],
      status: makeErrorStatus(feedName, "BERITA", err, Date.now() - t0, supportsPagination),
    };
  }

  // Stage B: PARSE RSS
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
    const rawItems =
      parsed.rss?.channel?.item ?? parsed["rdf:RDF"]?.item ?? parsed.feed?.entry ?? [];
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

  // Parse valid items & Stage C: KEYWORD MATCHING
  let parsedValidCount = 0;
  const results: SearchResultItem[] = [];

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
    const sourceObj = raw.source as { "#text"?: string } | string | undefined;
    const mediaName = cleanText(typeof sourceObj === "string" ? sourceObj : sourceObj?.["#text"]);
    const venue = mediaName || feedName;
    const catText = Array.isArray(raw.category) ? raw.category.map(cleanText).join(" ") : cleanText(raw.category);

    // Match across title, description/summary, category, publishedDate, link, and venue
    const metaForMatch = `${venue} ${catText} ${pubDate} ${url}`;
    const { score, matchedTerms } = computeRelevance(
      title,
      fullSummary,
      metaForMatch,
      originalQuery,
      expandedTerms
    );
    if (score < minRelevance) return;

    results.push({
      id: makeId("rss", url, idx),
      title,
      summary: fullSummary,
      authors,
      venue,
      publishedDate: pubDate,
      year: extractYear(pubDate),
      category: "BERITA",
      url,
      doi: null,
      publisher: venue,
      language: lang,
      sourceName: feedName,
      relevanceScore: score,
      matchedTerms,
    });
  });

  const elapsedMs = Date.now() - t0;
  if (parsedValidCount === 0) {
    return {
      results: [],
      status: {
        sourceName: feedName,
        category: "BERITA",
        status: "PARSE ERROR",
        rssStage: "PARSE ERROR",
        count: 0,
        rawItemsReceived: rawItemsList.length,
        parsedItemsCount: 0,
        relevantCount: 0,
        duplicateCount: 0,
        errorMessage: "Item XML tidak memiliki title/link yang valid",
        supportsPagination,
        paginationNote,
        elapsedMs,
      },
    };
  }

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
      elapsedMs,
    },
  };
}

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
  // 2 distinct query terms per page across Google News ID, Google News Global, and Bing News RSS
  const startIdx = (page - 1) * 2;
  const batchesExhausted = startIdx >= batches.length;

  const jobs: Array<Promise<{ results: SearchResultItem[]; status: SourceExecutionStatus }>> = [];

  if (!batchesExhausted) {
    const primaryTerm = batches[startIdx];
    const secondaryTerm = batches[startIdx + 1] ?? null;

    jobs.push(
      executeThreeStageRss(
        `Google News ID (${primaryTerm})`,
        `https://news.google.com/rss/search?q=${encodeURIComponent(primaryTerm)}&hl=id&gl=ID&ceid=ID:id`,
        "ID",
        query,
        expandedTerms,
        4,
        true,
        `Query batch #${startIdx + 1} dari ${batches.length}`
      )
    );

    jobs.push(
      executeThreeStageRss(
        `Google News Global (${primaryTerm})`,
        `https://news.google.com/rss/search?q=${encodeURIComponent(primaryTerm)}&hl=en&gl=US&ceid=US:en`,
        "EN",
        query,
        expandedTerms,
        4,
        true,
        `Query batch #${startIdx + 1} dari ${batches.length}`
      )
    );

    jobs.push(
      executeThreeStageRss(
        `Bing News RSS (${primaryTerm})`,
        `https://www.bing.com/news/search?q=${encodeURIComponent(primaryTerm)}&format=rss`,
        "EN",
        query,
        expandedTerms,
        4,
        true,
        `Query batch #${startIdx + 1} dari ${batches.length}`
      )
    );

    if (secondaryTerm) {
      jobs.push(
        executeThreeStageRss(
          `Google News ID (${secondaryTerm})`,
          `https://news.google.com/rss/search?q=${encodeURIComponent(secondaryTerm)}&hl=id&gl=ID&ceid=ID:id`,
          "ID",
          query,
          expandedTerms,
          4,
          true,
          `Query batch #${startIdx + 2} dari ${batches.length}`
        )
      );
    }
  }

  if (page === 1) {
    for (const feed of RSS_FEEDS) {
      jobs.push(
        executeThreeStageRss(
          feed.name,
          feed.url,
          feed.lang,
          query,
          expandedTerms,
          6,
          false,
          "RSS feed terkini (halaman 1; batch berikutnya via variasi Google & Bing News)"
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
