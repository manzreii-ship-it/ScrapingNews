import { isWithinRollingSevenYears } from "./dateFilter";
import { deduplicateResults } from "./deduplication";
import { buildQueryBatches, expandKeywords, normalizeQuery } from "./keywordExpansion";
import {
  searchAllNews,
  searchArxiv,
  searchCrossref,
  searchDoaj,
  searchEuropePmc,
  searchGaruda,
  searchIndonesianUniversityOai,
  searchOpenAire,
  searchOpenAlex,
  searchPubMed,
  searchSemanticScholar,
  searchZenodo,
} from "./sources";
import { SearchCategory, SearchResponsePayload, SearchResultItem, SourceExecutionStatus } from "./types";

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
  perSource: number
): Promise<{ results: SearchResultItem[]; statuses: SourceExecutionStatus[] }> {
  const batches = buildQueryBatches(query, expanded);
  const altQuery = batches[1] && batches[1].toLowerCase() !== query.toLowerCase() ? batches[1] : null;

  const jobs = [
    searchCrossref(query, expanded, "ARTIKEL", page, perSource),
    searchDoaj(query, expanded, "ARTIKEL", page, perSource),
    searchEuropePmc(query, expanded, "ARTIKEL", page, perSource),
    searchOpenAire(query, expanded, "ARTIKEL", page, 25),
    searchOpenAlex(query, expanded, "ARTIKEL", page, perSource, false),
    searchSemanticScholar(query, expanded, "ARTIKEL", page, Math.min(perSource, 35)),
    searchArxiv(query, expanded, "ARTIKEL", page, Math.min(perSource, 30)),
    searchPubMed(query, expanded, "ARTIKEL", page, Math.min(perSource, 30)),
    searchZenodo(query, expanded, "ARTIKEL", page, Math.min(perSource, 25)),
  ];

  if (altQuery) {
    jobs.push(searchDoaj(altQuery, expanded, "ARTIKEL", page, 25));
  }

  const settled = await Promise.all(jobs);
  return {
    results: settled.flatMap((s) => s.results),
    statuses: settled.map((s) => s.status),
  };
}

async function runJournals(
  query: string,
  expanded: string[],
  page: number,
  perSource: number,
  skipOpenAlex: boolean
): Promise<{ results: SearchResultItem[]; statuses: SourceExecutionStatus[] }> {
  const batches = buildQueryBatches(query, expanded);
  const altQuery = batches[1] && batches[1].toLowerCase() !== query.toLowerCase() ? batches[1] : null;

  const jobs = [
    searchCrossref(query, expanded, "JURNAL", page, perSource),
    searchDoaj(query, expanded, "JURNAL", page, perSource),
    searchEuropePmc(query, expanded, "JURNAL", page, perSource),
    searchOpenAire(query, expanded, "JURNAL", page, 25),
    searchGaruda(query, page),
  ];

  if (!skipOpenAlex) {
    jobs.push(searchOpenAlex(query, expanded, "JURNAL", page, perSource, false));
    jobs.push(searchOpenAlex(query, expanded, "JURNAL", page, 25, true));
  }

  if (page === 1) {
    jobs.push(searchIndonesianUniversityOai(query, expanded));
  }
  if (altQuery) {
    jobs.push(searchDoaj(altQuery, expanded, "JURNAL", page, 25));
  }

  const settled = await Promise.all(jobs);
  return {
    results: settled.flatMap((s) => s.results),
    statuses: settled.map((s) => s.status),
  };
}

export async function runLiveSearchEngine(params: {
  query: string;
  category: SearchCategory;
  upstreamPage: number;
  seenKeys: string[];
}): Promise<SearchResponsePayload> {
  const cleanQuery = normalizeQuery(params.query);
  const expandedTerms = expandKeywords(cleanQuery);
  const page = Math.max(1, params.upstreamPage);

  let rawResults: SearchResultItem[] = [];
  let rawStatuses: SourceExecutionStatus[] = [];
  let newsBatchesExhausted = false;

  if (params.category === "SEMUA") {
    // Run Articles & News first alongside Journals without overlapping OpenAlex bursts
    const [art, jur, news] = await Promise.all([
      runArticles(cleanQuery, expandedTerms, page, 40),
      runJournals(cleanQuery, expandedTerms, page, 35, false),
      searchAllNews(cleanQuery, expandedTerms, page),
    ]);
    rawResults = [...art.results, ...jur.results, ...news.results];
    rawStatuses = [...art.statuses, ...jur.statuses, ...news.statuses];
    newsBatchesExhausted = news.batchesExhausted;
  } else if (params.category === "ARTIKEL") {
    const art = await runArticles(cleanQuery, expandedTerms, page, 50);
    rawResults = art.results;
    rawStatuses = art.statuses;
  } else if (params.category === "JURNAL") {
    const jur = await runJournals(cleanQuery, expandedTerms, page, 50, false);
    rawResults = jur.results;
    rawStatuses = jur.statuses;
  } else {
    const news = await searchAllNews(cleanQuery, expandedTerms, page);
    rawResults = news.results;
    rawStatuses = news.statuses;
    newsBatchesExhausted = news.batchesExhausted;
  }

  const relevant = rawResults
    .filter((r) => r.relevanceScore > 0 && isWithinRollingSevenYears(r.publishedDate, r.year))
    .sort((a, b) => b.relevanceScore - a.relevanceScore || (b.publishedDate || "").localeCompare(a.publishedDate || ""));

  const deduped = deduplicateResults(relevant, params.seenKeys);

  return {
    query: cleanQuery,
    category: params.category,
    upstreamPage: page,
    expandedTerms,
    results: deduped.results,
    statuses: mergeStatuses(rawStatuses, deduped.duplicatesBySource),
    duplicateCount: deduped.duplicateCount,
    seenKeys: deduped.seenKeys,
    newsBatchesExhausted,
  };
}
