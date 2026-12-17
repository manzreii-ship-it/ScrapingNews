import express from "express";
import fs from "fs";
import path from "path";
import { createServer as createViteServer } from "vite";
import { runLiveSearchEngine } from "./src/server/searchEngine";
import { SearchCategory, SearchResultItem } from "./src/server/types";
import { buildXlsxBuffer } from "./src/server/xlsxWriter";

const VALID_CATEGORIES = new Set<SearchCategory>(["SEMUA", "ARTIKEL", "JURNAL", "BERITA"]);

function escapeCsvCell(val: unknown): string {
  const s = String(val ?? "");
  if (s.includes(",") || s.includes('"') || s.includes("\n") || s.includes("\r")) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function makeExportFilename(query: unknown, page: unknown, ext: string): string {
  const rawQ = typeof query === "string" ? query : "hasil";
  const slug = rawQ.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "hasil";
  const safePage = typeof page === "number" && Number.isFinite(page) ? Math.max(1, Math.floor(page)) : 1;
  return `${slug}_page_${safePage}.${ext}`;
}

async function startServer() {
  const app = express();
  const PORT = 3000;

  app.use(express.json({ limit: "15mb" }));

  app.post("/api/search", async (req, res) => {
    try {
      const rawQuery = typeof req.body?.query === "string" ? req.body.query.trim() : "";
      if (!rawQuery || rawQuery.length > 240) {
        return res.status(400).json({ error: "Kata kunci pencarian tidak valid." });
      }
      const rawCategory = typeof req.body?.category === "string" ? req.body.category.toUpperCase() : "SEMUA";
      const category: SearchCategory = VALID_CATEGORIES.has(rawCategory as SearchCategory)
        ? (rawCategory as SearchCategory)
        : "SEMUA";
      const upstreamPage =
        typeof req.body?.upstreamPage === "number" && Number.isFinite(req.body.upstreamPage)
          ? Math.max(1, Math.min(50, Math.floor(req.body.upstreamPage)))
          : 1;
      const seenKeys = Array.isArray(req.body?.seenKeys)
        ? req.body.seenKeys.filter((k: unknown): k is string => typeof k === "string").slice(0, 20000)
        : [];
      const maxResults =
        typeof req.body?.maxResults === "number" && Number.isFinite(req.body.maxResults)
          ? Math.max(1, Math.min(50, Math.floor(req.body.maxResults)))
          : 50;

      const payload = await runLiveSearchEngine({
        query: rawQuery,
        category,
        upstreamPage,
        seenKeys,
        maxResults,
      });
      return res.json(payload);
    } catch (err) {
      return res.status(500).json({
        error: err instanceof Error ? err.message : "Terjadi kesalahan saat melakukan pencarian langsung.",
      });
    }
  });

  app.post("/api/export/csv", (req, res) => {
    const items = Array.isArray(req.body?.results) ? (req.body.results as SearchResultItem[]) : [];
    if (items.length === 0) {
      return res.status(400).json({ error: "Tidak ada data hasil untuk diekspor." });
    }
    const startIndex =
      typeof req.body?.startIndex === "number" && Number.isFinite(req.body.startIndex)
        ? Math.max(1, Math.floor(req.body.startIndex))
        : 1;
    const filename = makeExportFilename(req.body?.query, req.body?.page, "csv");
    const headers = [
      "No",
      "Judul",
      "Ringkasan",
      "Penulis",
      "Jurnal / Media",
      "Tanggal Publikasi",
      "Tahun",
      "Kategori",
      "URL Sumber Asli",
      "DOI",
      "Penerbit",
      "Bahasa",
      "Sumber Data",
      "Relevansi (%)",
      "Kata Kunci Cocok",
    ];
    const lines = [headers.map(escapeCsvCell).join(",")];
    items.forEach((item, idx) => {
      lines.push(
        [
          startIndex + idx,
          item.title,
          item.summary,
          item.authors,
          item.venue,
          item.publishedDate,
          item.year ?? "",
          item.category,
          item.url,
          item.doi ?? "",
          item.publisher,
          item.language,
          item.sourceName,
          item.relevanceScore,
          (item.matchedTerms ?? []).join(", "),
        ]
          .map(escapeCsvCell)
          .join(",")
      );
    });
    const csvWithBom = "\uFEFF" + lines.join("\r\n");
    res.setHeader("Content-Type", "text/csv; charset=utf-8");
    res.setHeader("Content-Disposition", `attachment; filename="${filename}"`);
    return res.send(csvWithBom);
  });

  app.post("/api/export/xlsx", (req, res) => {
    try {
      const items = Array.isArray(req.body?.results) ? (req.body.results as SearchResultItem[]) : [];
      if (items.length === 0) {
        return res.status(400).json({ error: "Tidak ada data hasil untuk diekspor." });
      }
      const startIndex =
        typeof req.body?.startIndex === "number" && Number.isFinite(req.body.startIndex)
          ? Math.max(1, Math.floor(req.body.startIndex))
          : 1;
      const filename = makeExportFilename(req.body?.query, req.body?.page, "xlsx");
      const headers = [
        "No",
        "Judul",
        "Ringkasan",
        "Penulis",
        "Jurnal / Media",
        "Tanggal Publikasi",
        "Tahun",
        "Kategori",
        "URL Sumber Asli",
        "DOI",
        "Penerbit",
        "Bahasa",
        "Sumber Data",
        "Relevansi (%)",
        "Kata Kunci Cocok",
      ];
      const rows = items.map((item, idx) => [
        startIndex + idx,
        item.title,
        item.summary,
        item.authors,
        item.venue,
        item.publishedDate,
        item.year ?? "",
        item.category,
        item.url,
        item.doi ?? "",
        item.publisher,
        item.language,
        item.sourceName,
        item.relevanceScore,
        (item.matchedTerms ?? []).join(", "),
      ]);
      const buffer = buildXlsxBuffer(headers, rows);
      res.setHeader(
        "Content-Type",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
      );
      res.setHeader("Content-Disposition", `attachment; filename="${filename}"`);
      return res.send(buffer);
    } catch (err) {
      return res.status(500).json({
        error: err instanceof Error ? err.message : "Gagal membuat file Excel.",
      });
    }
  });

  app.get("/api/download-zip", (_req, res) => {
    const zipPath = path.resolve(process.cwd(), "indodata-live-search.zip");
    if (!fs.existsSync(zipPath)) {
      return res.status(404).json({ error: "Archive indodata-live-search.zip belum tersedia." });
    }
    return res.download(zipPath, "indodata-live-search.zip");
  });

  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(process.cwd(), "dist");
    app.use(express.static(distDir));
    app.get("/{*path}", (_req, res) => {
      res.sendFile(path.join(distDir, "index.html"));
    });
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`INDODATA LIVE SEARCH server listening on http://localhost:${PORT}`);
  });
}

startServer();
