from __future__ import annotations

import datetime as dt
import importlib.util
import os
import sys
import unittest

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
from modules.models import SearchResult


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

    def test_deduplication_preserves_distinct_and_removes_dupes(self) -> None:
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
            ),
            SearchResult(
                title="Climate Change Impact on Southeast Asian Rice Yields",
                summary="Duplicate via canonical URL and DOI",
                authors="A. Author",
                venue="Journal A",
                published_date="2025-01-10",
                category="JURNAL",
                url="https://www.example.org/paper/1/",
                doi="https://doi.org/10.1000/XYZ.1",
                source_name="DOAJ",
            ),
            SearchResult(
                title="Climate Change Impact on European Wheat Yields",
                summary="Distinct paper sharing some title words",
                authors="B. Author",
                venue="Journal B",
                published_date="2025-02-11",
                category="JURNAL",
                url="https://example.org/paper/2",
                doi="10.1000/xyz.2",
                source_name="DOAJ",
            ),
        ]
        deduped, dups, _, dup_by_src = deduplicate_results(items)
        self.assertEqual(dups, 1)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(dup_by_src.get("JURNAL:DOAJ"), 1)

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

    def test_per_page_export_filenames_and_distinct_contents(self) -> None:
        if not (HAS_PANDAS and HAS_OPENPYXL):
            self.skipTest("pandas/openpyxl tidak terpasang di container Node-only ini")

        import io
        import pandas as pd
        from modules.export import export_csv_bytes, export_xlsx_bytes, make_export_filename

        self.assertEqual(make_export_filename("conflict", 1, "csv"), "conflict_page_1.csv")
        self.assertEqual(make_export_filename("Artificial Intelligence!", 2, "xlsx"), "artificial_intelligence_page_2.xlsx")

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
        self.assertEqual(df_p1["Judul"].iloc[0], "Article Title #1")
        self.assertEqual(df_p2["Judul"].iloc[0], "Article Title #51")


if __name__ == "__main__":
    unittest.main(verbosity=2)
