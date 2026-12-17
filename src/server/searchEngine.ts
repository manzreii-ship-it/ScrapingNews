import { isWithinRollingSevenYears } from "./dateFilter";
import { deduplicateResults } from "./deduplication";
import { filterIndonesianResults } from "./indonesiaValidator";
import { buildQueryBatches, expandKeywords, normalizeQuery } from "./keywordExpansion";
import { classifyExecutionStatus } from "./sourceReliability";
import {
  searchAllNews,
  searchGaruda,
  searchIndonesianInstitutionArticles,
  searchIndonesianInstitutionWebArticles,
  searchIndonesianJournalDirectoryIdOnly,
  searchIndonesianOjsPortals,
  searchIndonesianUniversityOai,
  searchNeliti,
  searchSinta,
} from "./sources";
import {
  RejectedSourceRecord,
  SearchCategory,
  SearchResponsePayload,
  SearchResultItem,
  SourceExecutionStatus,
} from "./types";

function mergeStatuses(
  statuses: SourceExecutionStatus[],
  duplicatesBySource: Record<string, number>
): SourceExecutionStatus[] {
  const map = new Map<string, SourceExecutionStatus>();
  for (const st of statuses) {
    const key = `${st.category}:${st.sourceName}`;
    const prev = map.get(key);
    if (!prev) {
      map.set(key, {
        ...st,
        duplicateCount: duplicatesBySource[key] ?? st.duplicateCount,
      });
    } else {
      prev.count += st.count;
      prev.rawItemsReceived += st.rawItemsReceived;
      prev.parsedItemsCount += st.parsedItemsCount;
      prev.relevantCount += st.relevantCount;
      prev.duplicateCount = duplicatesBySource[key] ?? prev.duplicateCount;
      prev.elapsedMs = Math.max(prev.elapsedMs, st.elapsedMs);
      if (st.status === "BERHASIL") {
        prev.status = "BERHASIL";
        prev.rssStage = st.rssStage;
      } else if (prev.status !== "BERHASIL" && st.status === "RATE LIMITED") {
        prev.status = "RATE LIMITED";
        prev.rssStage = st.rssStage;
        prev.errorMessage = st.errorMessage;
      }
    }
  }
  return Array.from(map.values()).sort((a, b) =>
    a.category === b.category ? a.sourceName.localeCompare(b.sourceName) : a.category.localeCompare(b.category)
  );
}

async function runArticles(
  query: string,
  expanded: string[],
  page: number,
  perSource: number,
  includeJournals: boolean
): Promise<{ results: SearchResultItem[]; statuses: SourceExecutionStatus[] }> {
  const batches = buildQueryBatches(query, expanded);
  const altQuery = batches[1] && batches[1].toLowerCase() !== query.toLowerCase() ? batches[1] : null;

  const [instWeb, instFeeds, neliti, ojs, dirId, altDir] = await Promise.all([
    searchIndonesianInstitutionWebArticles(query, expanded, page),
    page === 1 ? searchIndonesianInstitutionArticles(query, expanded) : Promise.resolve({ results: [], statuses: [] }),
    searchNeliti(query, expanded, "ARTIKEL", page),
    includeJournals
      ? searchIndonesianOjsPortals(query, expanded, "ARTIKEL", page)
      : Promise.resolve({ results: [], statuses: [] }),
    includeJournals
      ? searchIndonesianJournalDirectoryIdOnly(query, expanded, "ARTIKEL", page, perSource)
      : Promise.resolve({ results: [], status: null }),
    includeJournals && altQuery
      ? searchIndonesianJournalDirectoryIdOnly(altQuery, expanded, "ARTIKEL", page, 25)
      : Promise.resolve({ results: [], status: null }),
  ]);

  const statuses: SourceExecutionStatus[] = [instWeb.status, ...instFeeds.statuses, neliti.status, ...ojs.statuses];
  if (dirId.status) statuses.push(dirId.status);
  if (altDir.status) statuses.push(altDir.status);

  return {
    results: [...instWeb.results, ...instFeeds.results, ...neliti.results, ...ojs.results, ...dirId.results, ...altDir.results],
    statuses,
  };
}

async function runJournals(
  query: string,
  expanded: string[],
  page: number,
  perSource: number
): Promise<{ results: SearchResultItem[]; statuses: SourceExecutionStatus[] }> {
  const batches = buildQueryBatches(query, expanded);
  const altIdx = Math.min(page, Math.max(0, batches.length - 1));
  const altQuery = batches.length > 1 && batches[altIdx].toLowerCase() !== query.toLowerCase() ? batches[altIdx] : null;

  const [ojs, dirId, garuda, sinta, neliti, oai, altDir] = await Promise.all([
    searchIndonesianOjsPortals(query, expanded, "JURNAL", page),
    searchIndonesianJournalDirectoryIdOnly(query, expanded, "JURNAL", page, perSource),
    searchGaruda(query, expanded, "JURNAL", page),
    searchSinta(query, expanded, "JURNAL", page),
    searchNeliti(query, expanded, "JURNAL", page),
    page === 1 ? searchIndonesianUniversityOai(query, expanded) : Promise.resolve({ results: [], status: null }),
    altQuery
      ? searchIndonesianJournalDirectoryIdOnly(altQuery, expanded, "JURNAL", page, 25)
      : Promise.resolve({ results: [], status: null }),
  ]);

  const statuses: SourceExecutionStatus[] = [
    ...ojs.statuses,
    dirId.status,
    garuda.status,
    sinta.status,
    neliti.status,
  ];
  if (oai.status) statuses.push(oai.status);
  if (altDir.status) statuses.push(altDir.status);

  return {
    results: [
      ...ojs.results,
      ...dirId.results,
      ...garuda.results,
      ...sinta.results,
      ...neliti.results,
      ...oai.results,
      ...altDir.results,
    ],
    statuses,
  };
}

export async function runLiveSearchEngine(params: {
  query: string;
  category: SearchCategory;
  upstreamPage: number;
  seenKeys: string[];
  maxResults?: number;
}): Promise<SearchResponsePayload> {
  const cleanQuery = normalizeQuery(params.query);
  const expandedTerms = expandKeywords(cleanQuery);
  const page = Math.max(1, params.upstreamPage);
  const maxResults = params.maxResults ?? 50;

  let rawResults: SearchResultItem[] = [];
  let rawStatuses: SourceExecutionStatus[] = [];
  let newsBatchesExhausted = false;

  if (params.category === "SEMUA") {
    const [art, jur, news] = await Promise.all([
      runArticles(cleanQuery, expandedTerms, page, 35, false),
      runJournals(cleanQuery, expandedTerms, page, 35),
      searchAllNews(cleanQuery, expandedTerms, page),
    ]);
    rawResults = [...art.results, ...jur.results, ...news.results];
    rawStatuses = [...art.statuses, ...jur.statuses, ...news.statuses];
    newsBatchesExhausted = news.batchesExhausted;
  } else if (params.category === "ARTIKEL") {
    const art = await runArticles(cleanQuery, expandedTerms, page, 45, true);
    rawResults = art.results;
    rawStatuses = art.statuses;
  } else if (params.category === "JURNAL") {
    const jur = await runJournals(cleanQuery, expandedTerms, page, 45);
    rawResults = jur.results;
    rawStatuses = jur.statuses;
  } else {
    const news = await searchAllNews(cleanQuery, expandedTerms, page);
    rawResults = news.results;
    rawStatuses = news.statuses;
    newsBatchesExhausted = news.batchesExhausted;
  }

  // Indonesian fallback if primary round returned zero raw candidates
  if (rawResults.length === 0 && params.category !== "BERITA") {
    const batches = buildQueryBatches(cleanQuery, expandedTerms);
    if (batches.length > 1) {
      const fb = await searchIndonesianJournalDirectoryIdOnly(
        batches[batches.length - 1],
        expandedTerms,
        "JURNAL",
        page,
        25
      );
      rawResults.push(...fb.results);
      rawStatuses.push(fb.status);
    }
  }

  const relevant = rawResults.filter(
    (r) => r.relevanceScore > 0 && isWithinRollingSevenYears(r.publishedDate, r.year)
  );

  // Strict Indonesia-only publication origin filter before sorting & deduplication
  const { accepted: indonesianOnly, rejected: rejectedFromGate } = filterIndonesianResults(relevant);
  const rejectedSources: RejectedSourceRecord[] = [...rejectedFromGate];
  for (const st of rawStatuses) {
    if (Array.isArray(st.rejectedSources) && st.rejectedSources.length > 0) {
      rejectedSources.push(...st.rejectedSources);
    }
  }

  indonesianOnly.sort(
    (a, b) => b.relevanceScore - a.relevanceScore || (b.publishedDate || "").localeCompare(a.publishedDate || "")
  );

  const deduped = deduplicateResults(indonesianOnly, params.seenKeys, maxResults);
  const mergedStatuses = mergeStatuses(rawStatuses, deduped.duplicatesBySource);
  const healthSummary: Record<string, number> = {};
  for (const st of mergedStatuses) {
    const h = classifyExecutionStatus(st);
    healthSummary[h] = (healthSummary[h] ?? 0) + 1;
  }

  return {
    query: cleanQuery,
    category: params.category,
    upstreamPage: page,
    expandedTerms,
    results: deduped.results,
    statuses: mergedStatuses,
    duplicateCount: deduped.duplicateCount,
    seenKeys: deduped.seenKeys,
    newsBatchesExhausted,
    rejectedSources,
    healthSummary,
  };
}
