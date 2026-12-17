from __future__ import annotations

import datetime as dt
import importlib.util
import os
import sys
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Set

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

HAS_PANDAS = importlib.util.find_spec("pandas") is not None
HAS_OPENPYXL = importlib.util.find_spec("openpyxl") is not None

from modules.date_filter import (
    get_rolling_seven_year_cutoff,
    is_within_rolling_seven_years,
    parse_valid_publication_date,
)
from modules.deduplication import deduplicate_results
from modules.keyword_expansion import compute_relevance, expand_keywords
from modules.models import STATUS_NO_RELEVANT, STATUS_SUCCESS, SearchResult, SourceExecutionStatus
from modules.pagination import PAGE_SIZE, SessionPaginationState


@dataclass
class _StubEngineOutput:
    query: str
    expanded_terms: List[str]
    category: str
    upstream_page: int
    results: List[SearchResult] = field(default_factory=list)
    statuses: List[SourceExecutionStatus] = field(default_factory=list)
    duplicate_count: int = 0
    seen_keys: Set[str] = field(default_factory=set)
    news_batches_exhausted: bool = False


class TestCoreModules(unittest.TestCase):
    def test_keyword_expansion_cosplay(self) -> None:
        terms = expand_keywords("cosplay")
        lowered = [t.lower() for t in terms]
        self.assertIn("cosplay indonesia", lowered)
        self.assertIn("cosplay event", lowered)
        self.assertIn("costume play", lowered)

    def test_keyword_expansion_conflict(self) -> None:
        terms = expand_keywords("conflict")
        lowered = [t.lower() for t in terms]
        self.assertIn("konflik", lowered)
        self.assertIn("war", lowered)
        self.assertIn("armed conflict", lowered)

    def test_keyword_expansion_ai(self) -> None:
        terms = expand_keywords("artificial intelligence")
        lowered = [t.lower() for t in terms]
        self.assertIn("kecerdasan buatan", lowered)
        self.assertIn("machine learning", lowered)

    def test_keyword_expansion_pendidikan_teknologi(self) -> None:
        p_terms = [t.lower() for t in expand_keywords("pendidikan")]
        t_terms = [t.lower() for t in expand_keywords("teknologi")]
        self.assertIn("kurikulum", p_terms)
        self.assertIn("digital transformation", t_terms)

    def test_deduplication_combined_identities(self) -> None:
        items = [
            SearchResult(
                title="Climate Change Impact on Southeast Asian Rice Yields",
                summary="Study 1",
                authors="A. Author",
                venue="Journal A",
                published_date="2025-01-10",
                category="ARTIKEL",
                url="https://example.org/paper/1?utm_source=twitter",
                doi="10.1000/xyz.1",
                source_name="Crossref",
                result_id="oa:W1",
            ),
            SearchResult(
                title="Completely Different Title Duplicate via Article ID",
                summary="Duplicate via result_id",
                authors="A. Author",
                venue="Journal A",
                published_date="2025-01-10",
                category="JURNAL",
                url="https://another.org/paper/999",
                source_name="OpenAlex",
                result_id="oa:W1",
            ),
            SearchResult(
                title="News Item Duplicate via RSS GUID",
                summary="News 1",
                authors="",
                venue="Antara",
                published_date="2026-05-01",
                category="BERITA",
                url="https://example.org/news/10",
                source_name="Antara News",
                rss_guid="guid-abc-123",
            ),
            SearchResult(
                title="News Item Mirror URL Same GUID",
                summary="News 1 mirror",
                authors="",
                venue="Antara",
                published_date="2026-05-01",
                category="BERITA",
                url="https://mirror.example.org/news/10",
                source_name="Google News ID",
                rss_guid="guid-abc-123",
            ),
            SearchResult(
                title="Climate Change Impact on European Wheat Yields",
                summary="Distinct paper",
                authors="B. Author",
                venue="Journal B",
                published_date="2025-02-11",
                category="JURNAL",
                url="https://example.org/paper/2",
                doi="10.1000/xyz.2",
                source_name="DOAJ",
            ),
        ]
        deduped, dups, _, _ = deduplicate_results(items)
        self.assertEqual(dups, 2)
        self.assertEqual(len(deduped), 3)

    def test_relevance_scoring(self) -> None:
        terms = expand_keywords("climate change")
        score_rel, _ = compute_relevance(
            "Global warming and climate change mitigation in Indonesia",
            "Analysis of greenhouse gases and environmental change.",
            "Journal of Climate",
            "climate change",
            terms,
        )
        score_irrel, _ = compute_relevance(
            "Cooking recipes for traditional pasta",
            "Tomato sauce and basil instructions.",
            "Food Blog",
            "climate change",
            terms,
        )
        self.assertGreater(score_rel, 30.0)
        self.assertEqual(score_irrel, 0.0)

    def test_rolling_seven_year_filter_and_no_fake_dates(self) -> None:
        ref = dt.datetime(2026, 12, 16, 12, 0, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(
            get_rolling_seven_year_cutoff(ref),
            dt.datetime(2019, 12, 16, 0, 0, 0, tzinfo=dt.timezone.utc),
        )
        self.assertTrue(is_within_rolling_seven_years("2026-05-01", now=ref))
        self.assertTrue(is_within_rolling_seven_years("2019-12-16", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2019-12-15", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2015-03-01", now=ref))
        self.assertFalse(is_within_rolling_seven_years("", now=ref))
        self.assertFalse(is_within_rolling_seven_years("Tanggal tidak tersedia", now=ref))
        self.assertIsNone(parse_valid_publication_date(""))

    def test_true_live_pagination_no_duplicates_and_cached_previous(self) -> None:
        calls: List[int] = []

        def fake_live_search(
            query: str,
            category: str,
            upstream_page: int,
            existing_seen_keys: Set[str] | None,
            per_source: int,
            max_results: int,
        ) -> _StubEngineOutput:
            del per_source
            calls.append(upstream_page)
            if upstream_page > 3:
                return _StubEngineOutput(
                    query=query,
                    expanded_terms=[query],
                    category=category,
                    upstream_page=upstream_page,
                    results=[],
                    statuses=[
                        SourceExecutionStatus(
                            source_name="Crossref",
                            category="ARTIKEL",
                            status=STATUS_NO_RELEVANT,
                            supports_pagination=True,
                            has_more=False,
                        )
                    ],
                    seen_keys=set(existing_seen_keys or set()),
                    news_batches_exhausted=True,
                )

            # Generate 55 candidate items with overlap from previous batch to verify dedup across pages
            base = (upstream_page - 1) * 50
            raw_batch: List[SearchResult] = []
            for i in range(max(1, base - 4), base + 56):
                raw_batch.append(
                    SearchResult(
                        title=f"{query} Article Title Unique #{i}",
                        summary=f"Summary for item {i}",
                        authors=f"Author {i}",
                        venue="Crossref Journal",
                        published_date="2026-01-15",
                        year=2026,
                        category="ARTIKEL",
                        url=f"https://example.org/item/{query}/{i}",
                        doi=f"10.1234/{query}.{i}",
                        source_name="Crossref",
                        result_id=f"{query}-id-{i}",
                    )
                )
            deduped, dup_c, updated_keys, _ = deduplicate_results(
                raw_batch, existing_keys=existing_seen_keys, max_items=max_results
            )
            return _StubEngineOutput(
                query=query,
                expanded_terms=[query],
                category=category,
                upstream_page=upstream_page,
                results=deduped,
                statuses=[
                    SourceExecutionStatus(
                        source_name="Crossref",
                        category="ARTIKEL",
                        status=STATUS_SUCCESS,
                        count=len(deduped),
                        supports_pagination=True,
                        has_more=(upstream_page < 3),
                    )
                ],
                duplicate_count=dup_c,
                seen_keys=updated_keys,
                news_batches_exhausted=(upstream_page >= 3),
            )

        state = SessionPaginationState("Bola", "SEMUA", search_fn=fake_live_search)
        added_p1 = state.fetch_next_upstream_page()
        self.assertEqual(added_p1, PAGE_SIZE)
        p1 = state.get_current_page_items()
        self.assertEqual(len(p1), PAGE_SIZE)
        self.assertEqual(calls, [1])
        self.assertEqual(state.current_ui_page, 1)

        # Next -> triggers live upstream_page=2 fetch
        p2 = state.go_next()
        self.assertEqual(len(p2), PAGE_SIZE)
        self.assertEqual(calls, [1, 2])
        self.assertEqual(state.current_ui_page, 2)

        # Strict zero overlap between Page 1 and Page 2
        urls_p1 = {x.url for x in p1}
        urls_p2 = {x.url for x in p2}
        self.assertEqual(len(urls_p1 & urls_p2), 0)

        # Next -> triggers live upstream_page=3 fetch
        p3 = state.go_next()
        self.assertEqual(len(p3), PAGE_SIZE)
        self.assertEqual(calls, [1, 2, 3])
        self.assertEqual(state.current_ui_page, 3)
        urls_p3 = {x.url for x in p3}
        self.assertEqual(len((urls_p1 | urls_p2) & urls_p3), 0)

        # Previous -> reads cached Page 2 and Page 1 WITHOUT extra upstream calls!
        self.assertTrue(state.go_previous())
        self.assertEqual(state.current_ui_page, 2)
        self.assertEqual(state.get_current_page_items(), p2)
        self.assertEqual(calls, [1, 2, 3])

        self.assertTrue(state.go_previous())
        self.assertEqual(state.current_ui_page, 1)
        self.assertEqual(state.get_current_page_items(), p1)
        self.assertEqual(calls, [1, 2, 3])

        # Advancing back through cached pages uses cache; trying beyond Page 3 hits exhaustion cleanly
        self.assertEqual(state.go_next(), p2)
        self.assertEqual(state.go_next(), p3)
        self.assertEqual(calls, [1, 2, 3])
        p4 = state.go_next()
        self.assertEqual(p4, [])
        self.assertTrue(state.upstream_exhausted)
        self.assertEqual(state.exhausted_message, "Tidak ada hasil baru untuk halaman berikutnya.")

    def test_less_than_50_results_returned_as_is_no_padding(self) -> None:
        def niche_search(
            query: str,
            category: str,
            upstream_page: int,
            existing_seen_keys: Set[str] | None,
            per_source: int,
            max_results: int,
        ) -> _StubEngineOutput:
            del per_source, max_results
            items = []
            if upstream_page == 1:
                items = [
                    SearchResult(
                        title=f"Niche Result {i}",
                        summary="Summary",
                        authors="Author",
                        venue="Venue",
                        published_date="2026-02-01",
                        year=2026,
                        category="ARTIKEL",
                        url=f"https://example.org/niche/{i}",
                        source_name="Crossref",
                    )
                    for i in range(1, 24)
                ]
            deduped, dup_c, updated_keys, _ = deduplicate_results(items, existing_keys=existing_seen_keys)
            return _StubEngineOutput(
                query=query,
                expanded_terms=[query],
                category=category,
                upstream_page=upstream_page,
                results=deduped,
                statuses=[
                    SourceExecutionStatus(
                        source_name="Crossref",
                        category="ARTIKEL",
                        status=STATUS_SUCCESS if items else STATUS_NO_RELEVANT,
                        supports_pagination=True,
                        has_more=False,
                    )
                ],
                duplicate_count=dup_c,
                seen_keys=updated_keys,
                news_batches_exhausted=True,
            )

        state = SessionPaginationState("niche", "SEMUA", search_fn=niche_search)
        p1 = state.load_first_page()
        self.assertEqual(len(p1), 23)
        self.assertTrue(state.upstream_exhausted)

    def test_visual_assets_and_streamlit_css_rules_present(self) -> None:
        root = Path(__file__).resolve().parent.parent
        app_src = (root / "app.py").read_text(encoding="utf-8")
        css_src = (root / "assets" / "style.css").read_text(encoding="utf-8")
        waves_src = (root / "assets" / "waves.svg").read_text(encoding="utf-8")

        self.assertIn("def _logo_svg", app_src)
        self.assertIn("fetch_next_upstream_page()", app_src)
        self.assertNotIn("load_first_page()", app_src)
        self.assertIn("#D71920", app_src)
        self.assertIn("#0266D6", app_src)
        self.assertIn('header[data-testid="stHeader"]', css_src)
        self.assertIn('div[data-testid="stToolbar"]', css_src)
        self.assertIn(".block-container", css_src)
        self.assertIn("indodata-wave-4", waves_src)
        self.assertIn("indodata-wave-3", waves_src)
        self.assertIn("indodata-wave-2", waves_src)
        self.assertIn("indodata-wave-1", waves_src)
        self.assertIn("indodata-bubble", waves_src)
        self.assertIn("@keyframes stWaveSlideLeft", css_src)
        self.assertIn("@keyframes stBubbleRise", css_src)

    def test_per_page_export_filenames_and_distinct_contents(self) -> None:
        if not (HAS_PANDAS and HAS_OPENPYXL):
            self.skipTest("pandas/openpyxl tidak terpasang di container Node-only ini")

        import io
        import pandas as pd
        from modules.export import export_csv_bytes, export_xlsx_bytes, make_export_filename

        self.assertEqual(make_export_filename("bola", 1, "csv"), "bola_page_1.csv")
        self.assertEqual(make_export_filename("bola", 2, "xlsx"), "bola_page_2.xlsx")

        sample_items = [
            SearchResult(
                title=f"Article Title #{i}",
                summary=f"Summary {i}",
                authors=f"Author {i}",
                venue="Test Journal",
                published_date="2025-05-01",
                year=2025,
                category="ARTIKEL",
                url=f"https://example.org/item/{i}",
                source_name="Crossref",
            )
            for i in range(1, 101)
        ]
        page1_items = sample_items[:50]
        page2_items = sample_items[50:100]

        csv_p1 = export_csv_bytes(page1_items, start_index=1).decode("utf-8-sig")
        csv_p2 = export_csv_bytes(page2_items, start_index=51).decode("utf-8-sig")
        self.assertNotEqual(csv_p1, csv_p2)
        self.assertIn("Article Title #1,", csv_p1)
        self.assertNotIn("Article Title #51,", csv_p1)
        self.assertIn("Article Title #51,", csv_p2)
        self.assertNotIn("Article Title #1,", csv_p2)

        xlsx_p1 = export_xlsx_bytes(page1_items, start_index=1)
        xlsx_p2 = export_xlsx_bytes(page2_items, start_index=51)
        df_p1 = pd.read_excel(io.BytesIO(xlsx_p1))
        df_p2 = pd.read_excel(io.BytesIO(xlsx_p2))
        self.assertEqual(len(df_p1), 50)
        self.assertEqual(len(df_p2), 50)
        self.assertEqual(int(df_p1["No"].iloc[0]), 1)
        self.assertEqual(int(df_p2["No"].iloc[0]), 51)

    def test_indonesia_source_origin_validation_and_rejection_log(self) -> None:
        from modules.indonesia_validator import filter_indonesian_results, validate_indonesian_source

        valid_items = [
            SearchResult(
                title="Timnas Indonesia Latihan Jelang Laga",
                summary="Berita sepak bola nasional",
                authors="",
                venue="Kompas.com",
                published_date="2026-12-10",
                year=2026,
                category="BERITA",
                url="https://news.google.com/rss/articles/abc123",
                publisher="Kompas.com",
                source_name="Kompas.com",
                raw_metadata={"source_url": "https://bola.kompas.com"},
            ),
            SearchResult(
                title="Inovasi Kurikulum Pendidikan Jasmani",
                summary="Penelitian di UPI Bandung",
                authors="R. Pratama",
                venue="Jurnal Pendidikan Jasmani Indonesia",
                published_date="2025-06-01",
                year=2025,
                category="JURNAL",
                url="https://ejournal.upi.edu/index.php/jpji/article/view/101",
                publisher="Universitas Pendidikan Indonesia",
                source_name="Jurnal Pendidikan Jasmani Indonesia",
                raw_metadata={"country_code": "ID"},
            ),
            SearchResult(
                title="Indonesia Economic Outlook",
                summary="Laporan ekonomi Jakarta",
                authors="",
                venue="The Jakarta Post",
                published_date="2026-11-20",
                year=2026,
                category="BERITA",
                url="https://www.thejakartapost.com/business/2026/11/20/outlook.html",
                publisher="The Jakarta Post",
                source_name="The Jakarta Post",
            ),
            SearchResult(
                title="Riset Teknologi Pangan BRIN",
                summary="Publikasi BRIN",
                authors="S. Aminah",
                venue="Berita Biologi",
                published_date="2025-08-12",
                year=2025,
                category="JURNAL",
                url="https://ejournal.brin.go.id/berita_biologi/article/view/5706",
                publisher="Badan Riset dan Inovasi Nasional (BRIN)",
                source_name="BRIN E-Journal",
                raw_metadata={"country_code": "ID"},
            ),
        ]

        for it in valid_items:
            verdict = validate_indonesian_source(it)
            self.assertTrue(verdict.accepted, f"Expected valid Indonesian item to pass: {it.url} -> {verdict.reason}")

        invalid_items = [
            # Foreign company using .id domain
            SearchResult(
                title="Promo Layanan Digital",
                summary="Portal asing domain .co.id",
                authors="",
                venue="Yahoo Indonesia",
                published_date="2026-10-01",
                year=2026,
                category="BERITA",
                url="https://id.news.yahoo.com/artikel-1",
                publisher="Yahoo",
                source_name="Yahoo Indonesia",
            ),
            SearchResult(
                title="Analisis Saham TradingView",
                summary="Subdomain id. pada platform AS",
                authors="",
                venue="TradingView",
                published_date="2026-12-01",
                year=2026,
                category="BERITA",
                url="https://news.google.com/rss/articles/tv1",
                publisher="TradingView",
                source_name="TradingView",
                raw_metadata={"source_url": "https://id.tradingview.com"},
            ),
            # Foreign media (Goal.com / BBC / Al Jazeera / NYT / DW / Bernama)
            SearchResult(
                title="Liga Inggris Pekan Ini",
                summary="Sepak bola luar negeri",
                authors="",
                venue="Goal.com",
                published_date="2026-12-12",
                year=2026,
                category="BERITA",
                url="https://news.google.com/rss/articles/goal1",
                publisher="Goal.com",
                source_name="Goal.com",
                raw_metadata={"source_url": "https://www.goal.com"},
            ),
            SearchResult(
                title="Berita Malaysia",
                summary="Media Malaysia",
                authors="",
                venue="Berita Harian",
                published_date="2026-12-12",
                year=2026,
                category="BERITA",
                url="https://www.bharian.com.my/sukan/bola/1",
                publisher="Berita Harian Malaysia",
                source_name="Berita Harian",
            ),
            # Forbidden international academic aggregators / spoofed publisher name
            SearchResult(
                title="Paper Tentang Indonesia",
                summary="Topik Indonesia tapi penerbit asing",
                authors="J. Doe",
                venue="arXiv Preprint",
                published_date="2026-01-10",
                year=2026,
                category="ARTIKEL",
                url="https://arxiv.org/abs/2601.0001",
                publisher="Cornell University / arXiv",
                source_name="arXiv",
            ),
            SearchResult(
                title="Spoofed Crossref Item",
                summary="Tidak boleh lewat meski label publisher diubah",
                authors="A. Author",
                venue="International Journal",
                published_date="2026-02-01",
                year=2026,
                category="JURNAL",
                url="https://link.springer.com/article/10.1007/test",
                publisher="Universitas Indonesia",
                source_name="Jurnal Indonesia",
            ),
            SearchResult(
                title="Google News Tanpa Sumber Penerbit",
                summary="Tidak dapat diverifikasi asalnya",
                authors="",
                venue="Google News ID",
                published_date="2026-12-01",
                year=2026,
                category="BERITA",
                url="https://news.google.com/rss/articles/unknown",
                publisher="Google News",
                source_name="Google News",
            ),
            SearchResult(
                title="Domain .id Tidak Terverifikasi",
                summary="Blog anonim .web.id tanpa penerbit valid",
                authors="",
                venue="Blog Pribadi",
                published_date="2026-12-01",
                year=2026,
                category="ARTIKEL",
                url="https://randomblog.web.id/post",
                publisher="Anonim",
                source_name="Blog Pribadi",
            ),
        ]

        accepted, rejected = filter_indonesian_results(valid_items + invalid_items)
        self.assertEqual(len(accepted), len(valid_items))
        self.assertEqual(len(rejected), len(invalid_items))

    def test_disabled_international_source_wrappers(self) -> None:
        from modules.models import STATUS_DISABLED
        from sources.arxiv_pubmed import search_arxiv, search_openaire, search_pubmed, search_zenodo
        from sources.crossref import search_crossref
        from sources.doaj import search_doaj
        from sources.europe_pmc import search_europe_pmc
        from sources.openalex import search_openalex
        from sources.semantic_scholar import search_semantic_scholar

        for fn in (
            lambda: search_crossref("bola", ["bola"], "ARTIKEL"),
            lambda: search_openalex("bola", ["bola"], "JURNAL"),
            lambda: search_europe_pmc("bola", ["bola"], "JURNAL"),
            lambda: search_semantic_scholar("bola", ["bola"], "ARTIKEL"),
            lambda: search_arxiv("bola", ["bola"], "ARTIKEL"),
            lambda: search_pubmed("bola", ["bola"], "ARTIKEL"),
            lambda: search_zenodo("bola", ["bola"], "ARTIKEL"),
            lambda: search_openaire("bola", ["bola"], "JURNAL"),
            lambda: search_doaj("bola", ["bola"], "JURNAL"),
        ):
            res, st = fn()
            self.assertEqual(res, [])
            self.assertEqual(st.status, STATUS_DISABLED)
            self.assertFalse(st.has_more)

    def test_source_reliability_circuit_breaker_rotation_and_ttl_cache(self) -> None:
        from modules.models import STATUS_CONNECTION_ERROR, STATUS_RATE_LIMITED, STATUS_TIMEOUT
        from modules.source_reliability import (
            CIRCUIT_CLOSED,
            CIRCUIT_HALF_OPEN,
            CIRCUIT_OPEN,
            HEALTH_ACTIVE,
            HEALTH_DEGRADED,
            HEALTH_RATE_LIMITED,
            HEALTH_TEMPORARILY_UNAVAILABLE,
            HEALTH_UNSUPPORTED,
            SourceHealthMonitor,
            TTLResponseCache,
            classify_execution_status,
        )

        mon = SourceHealthMonitor(failure_threshold=2, circuit_open_seconds=0.15, degraded_latency_ms=3000.0)
        self.assertTrue(mon.allow_request("sinta", "sinta.kemdikbud.go.id")[0])
        mon.record_failure("sinta", "sinta.kemdikbud.go.id", 1200, http_status=503, reason="HTTP 503")
        self.assertEqual(mon.snapshot()["sinta"].health_state, HEALTH_DEGRADED)
        mon.record_failure("sinta", "sinta.kemdikbud.go.id", 1200, http_status=503, reason="HTTP 503")
        snap = mon.snapshot()["sinta"]
        self.assertEqual(snap.circuit_state, CIRCUIT_OPEN)
        self.assertEqual(snap.health_state, HEALTH_TEMPORARILY_UNAVAILABLE)
        self.assertFalse(mon.allow_request("sinta", "sinta.kemdikbud.go.id")[0])

        # Wait past recovery window (0.15s) -> note jitter adds 1-5s; manually test half-open transition via record
        mon._records["sinta"].open_until_ts = 0.0
        allowed, _ = mon.allow_request("sinta", "sinta.kemdikbud.go.id")
        self.assertTrue(allowed)
        self.assertEqual(mon.snapshot()["sinta"].circuit_state, CIRCUIT_HALF_OPEN)
        mon.record_success("sinta", "sinta.kemdikbud.go.id", 420, http_status=200, new_items=5)
        self.assertEqual(mon.snapshot()["sinta"].circuit_state, CIRCUIT_CLOSED)
        self.assertEqual(mon.snapshot()["sinta"].health_state, HEALTH_ACTIVE)

        # Rate-limit cooldown check
        mon.record_failure(
            "garuda",
            "garuda.kemdikbud.go.id",
            300,
            http_status=429,
            reason="HTTP 429",
            rate_limited=True,
            retry_after_sec=5.0,
        )
        self.assertEqual(mon.snapshot()["garuda"].health_state, HEALTH_RATE_LIMITED)
        self.assertFalse(mon.allow_request("garuda", "garuda.kemdikbud.go.id")[0])

        # Smart source rotation ranks healthy faster sources ahead of cooldown/open/slow sources
        mon.record_success("brin", "ejournal.brin.go.id", 210, http_status=200, new_items=10)
        mon.record_success("undip", "ejournal.undip.ac.id", 4200, http_status=200, new_items=4)
        ranked = mon.rank_sources(["garuda", "undip", "brin"], key_fn=lambda x: x)
        self.assertEqual(ranked[0], "brin")
        self.assertEqual(ranked[-1], "garuda")

        # Availability classifier checks
        self.assertEqual(
            classify_execution_status(SourceExecutionStatus(source_name="A", category="JURNAL", status=STATUS_SUCCESS, elapsed_ms=400)),
            HEALTH_ACTIVE,
        )
        self.assertEqual(
            classify_execution_status(SourceExecutionStatus(source_name="B", category="JURNAL", status=STATUS_RATE_LIMITED, elapsed_ms=200)),
            HEALTH_RATE_LIMITED,
        )
        self.assertEqual(
            classify_execution_status(SourceExecutionStatus(source_name="C", category="JURNAL", status=STATUS_TIMEOUT, elapsed_ms=4500)),
            HEALTH_TEMPORARILY_UNAVAILABLE,
        )
        self.assertEqual(
            classify_execution_status(SourceExecutionStatus(source_name="D", category="JURNAL", status=STATUS_CONNECTION_ERROR, error_message="HTTP 403 Forbidden", elapsed_ms=150)),
            HEALTH_UNSUPPORTED,
        )

        # TTL Cache verification
        cache = TTLResponseCache(max_entries=2)
        cache.set("k1", "payload-1", ttl_seconds=5.0)
        self.assertEqual(cache.get("k1"), "payload-1")
        cache.set("k2", "payload-2", ttl_seconds=0.0)
        self.assertIsNone(cache.get("k2"))

    def test_rolling_seven_year_boundary_and_dynamic_cutoff(self) -> None:
        # 1. Dynamic cutoff relative to actual system clock
        now_actual = dt.datetime.now(dt.timezone.utc)
        dynamic_cutoff = get_rolling_seven_year_cutoff()
        self.assertEqual(dynamic_cutoff.year, now_actual.year - 7)
        self.assertEqual(dynamic_cutoff.month, now_actual.month)

        # 2. Exact boundary on today's reference (2026-12-17 -> cutoff 2019-12-17)
        ref = dt.datetime(2026, 12, 17, 8, 0, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(get_rolling_seven_year_cutoff(ref), dt.datetime(2019, 12, 17, 0, 0, 0, tzinfo=dt.timezone.utc))
        self.assertTrue(is_within_rolling_seven_years("2019-12-17", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2019-12-16", now=ref))

        # 3. Leap-year boundary (2024-02-29 -> cutoff 2017-02-28)
        leap_ref = dt.datetime(2024, 2, 29, 12, 0, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(get_rolling_seven_year_cutoff(leap_ref), dt.datetime(2017, 2, 28, 0, 0, 0, tzinfo=dt.timezone.utc))
        self.assertTrue(is_within_rolling_seven_years("2017-02-28", now=leap_ref))
        self.assertFalse(is_within_rolling_seven_years("2017-02-27", now=leap_ref))

        # 4. Indonesian month names, leap-day validation, invalid calendar dates, & future-manipulated dates
        self.assertTrue(is_within_rolling_seven_years("17 Desember 2026", now=ref))
        self.assertTrue(is_within_rolling_seven_years("2024-02-29", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2025-02-29", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2026-02-30", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2026-04-31", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2027-06-15", now=ref))
        self.assertFalse(is_within_rolling_seven_years("2099-01-01", now=ref))
        self.assertFalse(is_within_rolling_seven_years(None, fallback_year=None, now=ref))

    def test_session_isolation_new_keyword_and_rerun_preservation(self) -> None:
        def stub_search(
            query: str,
            category: str,
            upstream_page: int,
            existing_seen_keys: Set[str] | None,
            per_source: int,
            max_results: int,
        ) -> _StubEngineOutput:
            del per_source
            base = (upstream_page - 1) * 50
            batch = [
                SearchResult(
                    title=f"{query} Item #{i}",
                    summary="Ringkasan",
                    authors="Penulis",
                    venue="Kompas.com",
                    published_date="2026-12-01",
                    year=2026,
                    category="BERITA",
                    url=f"https://www.kompas.com/{query.lower()}/{i}",
                    source_name="Kompas.com",
                    result_id=f"{query}:{i}",
                )
                for i in range(base + 1, base + 55)
            ]
            deduped, dup_c, updated_keys, _ = deduplicate_results(
                batch, existing_keys=existing_seen_keys, max_items=max_results
            )
            return _StubEngineOutput(
                query=query,
                expanded_terms=[query],
                category=category,
                upstream_page=upstream_page,
                results=deduped,
                statuses=[
                    SourceExecutionStatus(
                        source_name="Kompas.com",
                        category="BERITA",
                        status=STATUS_SUCCESS,
                        count=len(deduped),
                        supports_pagination=True,
                        has_more=True,
                    )
                ],
                duplicate_count=dup_c,
                seen_keys=updated_keys,
                news_batches_exhausted=False,
            )

        s_bola = SessionPaginationState("Bola", "SEMUA", search_fn=stub_search)
        s_bola.fetch_next_upstream_page()
        s_bola.go_next()
        # Simulate Streamlit rerun reading existing session state
        self.assertEqual(s_bola.current_ui_page, 2)
        self.assertEqual(len(s_bola.get_current_page_items()), 50)
        self.assertEqual(s_bola.upstream_pages_fetched, 2)

        # New keyword creates isolated session at page 1 without inheriting Bola's cursor or page
        s_pend = SessionPaginationState("Pendidikan", "SEMUA", search_fn=stub_search)
        s_pend.fetch_next_upstream_page()
        self.assertEqual(s_pend.current_ui_page, 1)
        self.assertEqual(s_pend.upstream_pages_fetched, 1)
        self.assertEqual(len(s_pend.get_current_page_items()), 50)
        self.assertTrue(all("Pendidikan" in item.title for item in s_pend.get_current_page_items()))
        self.assertEqual(s_bola.current_ui_page, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
