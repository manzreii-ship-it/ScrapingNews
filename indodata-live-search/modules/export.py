from __future__ import annotations

import io
import re
from typing import List

import pandas as pd

from modules.models import SearchResult


def make_export_filename(query: str, page: int, ext: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (query or "hasil").strip().lower()).strip("_") or "hasil"
    safe_page = max(1, int(page))
    clean_ext = ext.lstrip(".").lower()
    return f"{slug}_page_{safe_page}.{clean_ext}"


def results_to_dataframe(results: List[SearchResult], start_index: int = 1) -> pd.DataFrame:
    rows = []
    for idx, item in enumerate(results, start=start_index):
        rows.append(
            {
                "No": idx,
                "Judul": item.title,
                "Ringkasan": item.summary,
                "Penulis": item.authors,
                "Jurnal / Media": item.venue,
                "Tanggal Publikasi": item.published_date,
                "Tahun": item.year if item.year is not None else "",
                "Kategori": item.category,
                "URL Sumber Asli": item.url,
                "DOI": item.doi or "",
                "Penerbit": item.publisher,
                "Bahasa": item.language,
                "Sumber Data": item.source_name,
                "Relevansi (%)": item.relevance_score,
                "Kata Kunci Cocok": ", ".join(item.matched_terms),
            }
        )
    return pd.DataFrame(rows)


def export_csv_bytes(results: List[SearchResult], start_index: int = 1) -> bytes:
    df = results_to_dataframe(results[:50], start_index=start_index)
    return df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


def export_xlsx_bytes(results: List[SearchResult], start_index: int = 1) -> bytes:
    df = results_to_dataframe(results[:50], start_index=start_index)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Hasil Pencarian")
        worksheet = writer.sheets["Hasil Pencarian"]
        for col_idx, col_name in enumerate(df.columns, start=1):
            max_len = max(
                [len(str(col_name))]
                + [min(len(str(val)), 60) for val in df[col_name].tolist()[:200]]
            )
            col_letter = worksheet.cell(row=1, column=col_idx).column_letter
            worksheet.column_dimensions[col_letter].width = min(max_len + 4, 65)
    output.seek(0)
    return output.getvalue()
