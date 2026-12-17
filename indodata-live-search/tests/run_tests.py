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


if __name__ == "__main__":
    unittest.main(verbosity=2)
