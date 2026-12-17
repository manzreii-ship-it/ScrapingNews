import React, { useMemo, useState } from "react";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Search,
} from "lucide-react";
import { AnimatedWaves } from "./components/AnimatedWaves";
import { IndoDataLogo } from "./components/IndoDataLogo";
import {
  SearchResponsePayload,
  SearchResultItem,
} from "./server/types";

const PAGE_SIZE = 50;

function makeExportFilename(query: string, page: number, ext: "csv" | "xlsx"): string {
  const slug =
    query
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "") || "hasil";
  return `${slug}_page_${Math.max(1, page)}.${ext}`;
}

export default function App() {
  const [hasSearched, setHasSearched] = useState(false);
  const [queryInput, setQueryInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");

  const [pages, setPages] = useState<Record<number, SearchResultItem[]>>({});
  const [seenKeys, setSeenKeys] = useState<string[]>([]);
  const [upstreamPagesFetched, setUpstreamPagesFetched] = useState(0);
  const [upstreamExhausted, setUpstreamExhausted] = useState(false);

  const [isSearching, setIsSearching] = useState(false);
  const [isFetchingNext, setIsFetchingNext] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [exhaustedMessage, setExhaustedMessage] = useState("");
  const [uiPage, setUiPage] = useState<number>(1);
  const [exportingType, setExportingType] = useState<"csv" | "xlsx" | null>(null);

  async function fetchBatch(
    targetQuery: string,
    upstreamPage: number,
    currentSeenKeys: string[],
    maxResults: number
  ): Promise<SearchResponsePayload> {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: targetQuery,
        category: "SEMUA",
        upstreamPage,
        seenKeys: currentSeenKeys,
        maxResults,
      }),
    });
    if (!response.ok) {
      const errPayload = (await response.json().catch(() => ({}))) as { error?: string };
      throw new Error(errPayload.error || `Permintaan gagal (HTTP ${response.status})`);
    }
    return (await response.json()) as SearchResponsePayload;
  }

  async function collectLivePage(
    targetQuery: string,
    startUpstreamPage: number,
    initialSeen: string[]
  ): Promise<{
    items: SearchResultItem[];
    nextSeen: string[];
    lastUpstreamPage: number;
    exhausted: boolean;
  }> {
    const collected: SearchResultItem[] = [];
    let runningSeen = [...initialSeen];
    let currentUpstream = startUpstreamPage;
    let consecutiveEmpty = 0;
    let exhausted = false;

    for (let round = 0; round < 3; round++) {
      const remaining = PAGE_SIZE - collected.length;
      if (remaining <= 0) break;
      currentUpstream += 1;
      const data = await fetchBatch(targetQuery, currentUpstream, runningSeen, remaining);
      runningSeen = data.seenKeys;
      if (data.results.length > 0) {
        collected.push(...data.results.slice(0, remaining));
        consecutiveEmpty = 0;
      } else {
        consecutiveEmpty += 1;
        if (consecutiveEmpty >= 2) {
          exhausted = true;
          break;
        }
      }
      const anyMoreUpstream =
        !data.newsBatchesExhausted ||
        data.statuses.some((s) => s.supportsPagination && s.status === "BERHASIL");
      if (!anyMoreUpstream && collected.length < PAGE_SIZE) {
        exhausted = true;
        break;
      }
    }

    return {
      items: collected.slice(0, PAGE_SIZE),
      nextSeen: runningSeen,
      lastUpstreamPage: currentUpstream,
      exhausted,
    };
  }

  async function executeInitialSearch(targetQuery: string) {
    const clean = targetQuery.trim();
    if (!clean) {
      setSearchError("Masukkan kata kunci terlebih dahulu sebelum menekan Search.");
      return;
    }

    setHasSearched(true);
    setSearchError("");
    setExhaustedMessage("");
    setIsSearching(true);
    setActiveQuery(clean);
    setPages({});
    setSeenKeys([]);
    setUpstreamPagesFetched(0);
    setUiPage(1);
    setUpstreamExhausted(false);

    try {
      const res = await collectLivePage(clean, 0, []);
      setPages(res.items.length > 0 ? { 1: res.items } : {});
      setSeenKeys(res.nextSeen);
      setUpstreamPagesFetched(res.lastUpstreamPage);
      setUpstreamExhausted(res.exhausted || res.items.length === 0);
      if (res.items.length === 0) {
        setExhaustedMessage("Tidak ada hasil ditemukan untuk kata kunci tersebut.");
      }
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Gagal terhubung ke mesin pencari.");
    } finally {
      setIsSearching(false);
    }
  }

  async function handleNextPage() {
    const targetPage = safeUiPage + 1;

    // Return cached page if user previously went Previous -> Next
    if (pages[targetPage] && pages[targetPage].length > 0) {
      setUiPage(targetPage);
      setExhaustedMessage("");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }

    if (!activeQuery || isFetchingNext || upstreamExhausted) return;

    setIsFetchingNext(true);
    setSearchError("");
    setExhaustedMessage("");

    try {
      const res = await collectLivePage(activeQuery, upstreamPagesFetched, seenKeys);
      setSeenKeys(res.nextSeen);
      setUpstreamPagesFetched(res.lastUpstreamPage);

      if (res.items.length > 0) {
        setPages((prev) => ({ ...prev, [targetPage]: res.items }));
        setUiPage(targetPage);
        setUpstreamExhausted(res.exhausted);
        window.scrollTo({ top: 0, behavior: "smooth" });
      } else {
        setUpstreamExhausted(true);
        setExhaustedMessage("Tidak ada hasil baru untuk halaman berikutnya.");
      }
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Gagal mengambil halaman berikutnya.");
    } finally {
      setIsFetchingNext(false);
    }
  }

  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    executeInitialSearch(queryInput);
  }

  function handleReturnHome() {
    setHasSearched(false);
    setSearchError("");
  }

  const loadedPageNumbers = useMemo(
    () =>
      Object.keys(pages)
        .map(Number)
        .filter((n) => Number.isFinite(n) && pages[n]?.length > 0)
        .sort((a, b) => a - b),
    [pages]
  );
  const totalPages = Math.max(1, loadedPageNumbers.length > 0 ? loadedPageNumbers[loadedPageNumbers.length - 1] : 1);
  const safeUiPage = Math.min(uiPage, totalPages);
  const pageStartIndex = (safeUiPage - 1) * PAGE_SIZE + 1;

  const visibleResults = useMemo(() => {
    return (pages[safeUiPage] ?? []).slice(0, PAGE_SIZE);
  }, [pages, safeUiPage]);

  async function handleExportActivePage(kind: "csv" | "xlsx") {
    if (visibleResults.length === 0) return;
    setExportingType(kind);
    try {
      const res = await fetch(`/api/export/${kind}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          results: visibleResults,
          query: activeQuery,
          page: safeUiPage,
          startIndex: pageStartIndex,
        }),
      });
      if (!res.ok) throw new Error("Ekspor halaman aktif gagal diproses.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = makeExportFilename(activeQuery, safeUiPage, kind);
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Gagal mengekspor halaman aktif.");
    } finally {
      setExportingType(null);
    }
  }

  // =====================================================================
  // 1. MINIMALIST HOMEPAGE (ONLY Logo + LIVE SEARCH + Pill Bar + Waves)
  // =====================================================================
  if (!hasSearched) {
    return (
      <div className="relative min-h-screen w-full overflow-hidden bg-white flex flex-col items-center justify-center px-4 pb-28 sm:pb-32">
        <main className="relative z-10 w-full max-w-[680px] flex flex-col items-center">
          <IndoDataLogo />

          <form
            onSubmit={handleFormSubmit}
            className="mt-7 sm:mt-8 w-full flex items-center rounded-full border border-slate-200/90 bg-white pl-5 pr-1.5 py-1.5 shadow-[0_8px_30px_rgba(2,102,214,0.10)] focus-within:border-[#0266D6]/60 focus-within:shadow-[0_10px_34px_rgba(2,102,214,0.16)] transition-shadow"
          >
            <input
              type="text"
              value={queryInput}
              onChange={(e) => {
                setQueryInput(e.target.value);
                if (searchError) setSearchError("");
              }}
              placeholder=""
              aria-label="Masukkan kata kunci pencarian"
              autoFocus
              className="flex-1 min-w-0 bg-transparent py-2.5 sm:py-3 pr-3 text-base text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={isSearching}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#0266D6] hover:bg-[#0255B5] active:bg-[#014697] px-6 sm:px-7 py-2.5 sm:py-3 text-sm sm:text-base font-semibold text-white shadow-sm transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Search className="h-4 w-4 sm:h-[18px] sm:w-[18px]" strokeWidth={2.3} />
              <span>Search</span>
            </button>
          </form>

          {searchError && (
            <p role="alert" className="mt-3 text-xs sm:text-sm font-medium text-red-600 text-center">
              {searchError}
            </p>
          )}
        </main>

        <AnimatedWaves />
      </div>
    );
  }

  // =====================================================================
  // 2. CLEAN MINIMALIST SEARCH RESULTS UI
  // =====================================================================
  return (
    <div className="min-h-screen bg-white text-slate-900 flex flex-col">
      {/* Compact Sticky Top Search Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto max-w-[960px] px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <button
            type="button"
            onClick={handleReturnHome}
            title="Kembali ke beranda INDODATA LIVE SEARCH"
            className="text-left cursor-pointer hover:opacity-85 transition-opacity shrink-0"
          >
            <IndoDataLogo compact />
          </button>

          <form
            onSubmit={handleFormSubmit}
            className="order-3 md:order-2 w-full md:w-auto md:flex-1 md:max-w-[520px] flex items-center rounded-full border border-slate-200 bg-white pl-4 pr-1 py-1 shadow-[0_3px_14px_rgba(2,102,214,0.08)] focus-within:border-[#0266D6]/60"
          >
            <input
              type="text"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              placeholder="Cari artikel, jurnal, atau berita..."
              aria-label="Kata kunci pencarian"
              className="flex-1 min-w-0 bg-transparent py-1.5 pr-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={isSearching}
              className="inline-flex items-center justify-center gap-1.5 rounded-full bg-[#0266D6] hover:bg-[#0255B5] px-4 sm:px-5 py-1.5 text-xs sm:text-sm font-semibold text-white transition-colors whitespace-nowrap shrink-0 cursor-pointer disabled:opacity-60"
            >
              <Search className="h-3.5 w-3.5" strokeWidth={2.3} />
              <span>{isSearching ? "Mencari..." : "Search"}</span>
            </button>
          </form>

          <a
            href="/api/download-zip"
            className="order-2 md:order-3 inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
          >
            <Download className="h-3.5 w-3.5 text-[#0266D6]" />
            <span>Download ZIP</span>
          </a>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[960px] flex-1 px-4 sm:px-6 py-6 space-y-5">
        {searchError && (
          <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{searchError}</span>
          </div>
        )}

        {/* 1. Keyword yang sedang dicari */}
        {activeQuery && (
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
            <h1 className="text-base sm:text-lg font-semibold text-slate-900">
              Hasil pencarian: <span className="text-[#0266D6]">{activeQuery}</span>
            </h1>
            {!isSearching && visibleResults.length > 0 && (
              <span className="text-xs text-slate-500 font-mono tabular-nums">
                Halaman {safeUiPage} dari {totalPages} · {pageStartIndex}–
                {pageStartIndex + visibleResults.length - 1}
              </span>
            )}
          </div>
        )}

        {/* Loading skeleton */}
        {isSearching && (
          <div className="space-y-3" aria-label="Memuat hasil pencarian">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="rounded-lg border border-slate-200 bg-white p-4 space-y-2.5 animate-pulse">
                <div className="h-4 w-3/4 rounded bg-slate-200" />
                <div className="h-3 w-full rounded bg-slate-100" />
                <div className="h-3 w-1/2 rounded bg-slate-100" />
              </div>
            ))}
          </div>
        )}

        {/* 2. Daftar hasil pencarian (card sederhana & ringkas) */}
        {activeQuery && !isSearching && (
          <>
            {visibleResults.length === 0 ? (
              <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
                <p className="text-sm font-medium text-slate-800">
                  Tidak ada hasil ditemukan untuk kata kunci tersebut.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {visibleResults.map((item, idx) => {
                  const globalNum = pageStartIndex + idx;
                  const hasAuthors =
                    Boolean(item.authors?.trim()) &&
                    item.authors.trim().toLowerCase() !== "tidak dicantumkan";

                  return (
                    <article
                      key={item.id}
                      className="rounded-lg border border-slate-200 bg-white p-4 sm:p-5 transition-colors hover:border-slate-300"
                    >
                      <h2 className="text-base font-semibold text-slate-900 leading-snug">
                        <span className="font-mono text-xs text-slate-400 mr-2 tabular-nums">
                          {globalNum}.
                        </span>
                        {item.title}
                      </h2>

                      {item.summary && (
                        <p className="mt-1.5 text-sm text-slate-600 leading-relaxed line-clamp-2">
                          {item.summary}
                        </p>
                      )}

                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-3">
                        <div className="text-xs text-slate-500">
                          <span className="font-medium text-slate-700">{item.sourceName}</span>
                          {item.publishedDate && (
                            <>
                              <span aria-hidden="true"> · </span>
                              <span className="font-mono tabular-nums">{item.publishedDate}</span>
                            </>
                          )}
                          {hasAuthors && (
                            <>
                              <span aria-hidden="true"> · </span>
                              <span>{item.authors}</span>
                            </>
                          )}
                        </div>

                        <a
                          href={item.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-md bg-[#0266D6] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0255B5] transition-colors whitespace-nowrap shrink-0"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          Baca Sumber Asli
                        </a>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}

            {exhaustedMessage && visibleResults.length > 0 && upstreamExhausted && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600 text-center">
                {exhaustedMessage}
              </div>
            )}

            {/* 3. Tombol Previous dan Next + Nomor Halaman (50 data per halaman) */}
            <div className="pt-2 flex flex-col sm:flex-row items-center justify-between gap-3 border-t border-slate-200">
              <button
                type="button"
                disabled={safeUiPage <= 1}
                onClick={() => {
                  setUiPage((p) => Math.max(1, p - 1));
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-45 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                <ChevronLeft className="h-4 w-4" />
                Previous
              </button>

              <div className="flex flex-wrap items-center justify-center gap-1.5">
                {Array.from({ length: Math.min(totalPages, 10) }, (_, i) => i + 1).map((pageNum) => (
                  <button
                    key={pageNum}
                    type="button"
                    onClick={() => {
                      setUiPage(pageNum);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                    className={`h-8 min-w-[32px] rounded-md px-2 text-xs font-mono tabular-nums transition-colors cursor-pointer ${
                      safeUiPage === pageNum
                        ? "bg-[#0266D6] text-white font-semibold"
                        : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {pageNum}
                  </button>
                ))}
                <span className="ml-2 text-xs text-slate-500 font-mono tabular-nums">
                  Halaman {safeUiPage} / {totalPages}
                </span>
              </div>

              <button
                type="button"
                disabled={isFetchingNext || (safeUiPage >= totalPages && upstreamExhausted)}
                onClick={handleNextPage}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#0266D6] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0255B5] disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                {isFetchingNext ? "Memuat..." : "Next"}
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>

            {/* 4 & 5. Tombol Download CSV & Download Excel Per Halaman */}
            {visibleResults.length > 0 && (
              <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2.5 pb-4">
                <button
                  type="button"
                  disabled={exportingType !== null}
                  onClick={() => handleExportActivePage("csv")}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <FileText className="h-3.5 w-3.5 text-[#0266D6]" />
                  {exportingType === "csv"
                    ? `Menyiapkan CSV Halaman ${safeUiPage}...`
                    : `Download CSV Halaman ${safeUiPage}`}
                </button>
                <button
                  type="button"
                  disabled={exportingType !== null}
                  onClick={() => handleExportActivePage("xlsx")}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-700" />
                  {exportingType === "xlsx"
                    ? `Menyiapkan Excel Halaman ${safeUiPage}...`
                    : `Download Excel Halaman ${safeUiPage}`}
                </button>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
