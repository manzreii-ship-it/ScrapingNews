export type SearchCategory = "SEMUA" | "ARTIKEL" | "JURNAL" | "BERITA";

export type SourceStatusCode =
  | "BERHASIL"
  | "SEDANG MENCARI"
  | "TIDAK ADA HASIL RELEVAN"
  | "RATE LIMITED"
  | "TIMEOUT"
  | "SERVER ERROR"
  | "CONNECTION ERROR"
  | "PARSE ERROR"
  | "DINONAKTIFKAN (NON-INDONESIA)";

export type RssStageCode =
  | "BERHASIL"
  | "FETCH BERHASIL"
  | "FETCH ERROR"
  | "PARSE ERROR"
  | "TIDAK ADA ARTIKEL"
  | "TIDAK ADA ARTIKEL RELEVAN"
  | "RATE LIMITED"
  | "API";

export interface SearchResultItem {
  id: string;
  title: string;
  summary: string;
  authors: string;
  venue: string;
  publishedDate: string;
  year: number | null;
  category: Exclude<SearchCategory, "SEMUA">;
  url: string;
  doi: string | null;
  publisher: string;
  language: string;
  sourceName: string;
  relevanceScore: number;
  matchedTerms: string[];
  sourceUrl?: string;
  countryCode?: string;
}

export interface RejectedSourceRecord {
  sourceName: string;
  publisher: string;
  url: string;
  domain: string;
  reason: string;
}

export interface SourceExecutionStatus {
  sourceName: string;
  category: Exclude<SearchCategory, "SEMUA">;
  status: SourceStatusCode;
  rssStage: RssStageCode;
  count: number;
  rawItemsReceived: number;
  parsedItemsCount: number;
  relevantCount: number;
  duplicateCount: number;
  errorMessage: string;
  supportsPagination: boolean;
  paginationNote: string;
  elapsedMs: number;
  rejectedSources?: RejectedSourceRecord[];
}

export interface SearchResponsePayload {
  query: string;
  category: SearchCategory;
  upstreamPage: number;
  expandedTerms: string[];
  results: SearchResultItem[];
  statuses: SourceExecutionStatus[];
  duplicateCount: number;
  seenKeys: string[];
  newsBatchesExhausted?: boolean;
  rejectedSources?: RejectedSourceRecord[];
  healthSummary?: Record<string, number>;
}
