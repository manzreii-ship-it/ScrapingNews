# INDODATA LIVE SEARCH

Universal Live Article, Journal & News Search Engine berbasis **Python + Streamlit** yang mengambil data **secara langsung (real-time)** dari internet saat tombol **SEARCH** ditekan — tanpa database eksternal, tanpa crawler terjadwal, dan tanpa data dummy.

## Fitur Utama
- **Pencarian Langsung (Live)**: Buka web → masukkan kata kunci → klik **SEARCH** → hasil muncul langsung.
- **4 Kategori Pencarian**: `SEMUA` (paralel Artikel + Jurnal + Berita), `ARTIKEL`, `JURNAL`, `BERITA`.
- **Smart Keyword Expansion**: Perluasan kata kunci kontekstual dwibahasa (Indonesia & Inggris) serta penilaian relevansi pada judul, abstrak/ringkasan, dan metadata.
- **High-Performance Multi-Source Parallel Engine**: Pencarian paralel dengan timeout per sumber, retry terbatas, pagination asli (`offset`, `page`, `retstart`, `start`), dan fallback otomatis bila satu sumber gagal atau rate-limited.
- **Anti-Duplikat Sesi Aktif**: Deduplikasi 5 lapis (DOI, URL canonical, URL asli, judul ternormalisasi, kombinasi judul + tanggal publikasi).
- **Pagination Asli**: Tombol `Previous` dan `Next` yang mengambil batch halaman berikutnya langsung dari sumber asli sambil mempertahankan hasil halaman sebelumnya di `st.session_state`.
- **Export Lengkap**: Download **CSV** (UTF-8 BOM) dan **Excel XLSX** untuk seluruh hasil yang terkumpul selama sesi pencarian aktif.

## Daftar API & Sumber Data yang Digunakan
1. **Crossref API** (`https://api.crossref.org/works`) — Artikel & Jurnal ilmiah (pagination `offset` + `rows`).
2. **DOAJ API** (`https://doaj.org/api/search/articles/`) — Jurnal Open Access (pagination `page` + `pageSize`).
3. **Europe PMC REST API** (`https://www.ebi.ac.uk/europepmc/webservices/rest/search`) — Artikel & Jurnal riset biomedis/multidisiplin (pagination `page` + `pageSize`).
4. **OpenAlex API** (`https://api.openalex.org/works`) — Artikel, Jurnal global & filter Jurnal Indonesia (`primary_location.source.country_code:ID`).
5. **Semantic Scholar Graph API** (`https://api.semanticscholar.org/graph/v1/paper/search`) — Literatur ilmiah & sitasi (dengan deteksi `RATE LIMITED` otomatis).
6. **arXiv API** (`https://export.arxiv.org/api/query`) & **PubMed NCBI E-utilities** (`esearch.fcgi` + `esummary.fcgi`) & **Zenodo API** (`https://zenodo.org/api/records`).
7. **GARUDA & OAI-PMH Jurnal Universitas Indonesia** (`garuda.kemdikbud.go.id`, `jurnal.ugm.ac.id`, `scholarhub.ui.ac.id`) — dengan penanganan timeout/fallback otomatis.
8. **Berita Live RSS**: Google News RSS (Indonesia & Global), Antara News (Terkini, Dunia, Ekonomi, Tekno), CNN Indonesia (Nasional, Internasional, Ekonomi, Teknologi), CNBC Indonesia (News, Market, Tech), Tempo (Nasional, Bisnis), Republika, Liputan6, Okezone, BBC World, Al Jazeera, NYT World, DW World.

## Menjalankan Secara Lokal
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Petunjuk Upload ke GitHub
1. Buat repository baru di GitHub (misalnya `indodata-live-search`).
2. Ekstrak file `indodata-live-search.zip` atau buka folder proyek `indodata-live-search/`.
3. Jalankan perintah berikut di terminal:
```bash
git init
git add .
git commit -m "Initial commit: INDODATA LIVE SEARCH"
git branch -M main
git remote add origin https://github.com/<username>/indodata-live-search.git
git push -u origin main
```

## Petunjuk Deployment ke Streamlit Community Cloud
1. Login ke [share.streamlit.io](https://share.streamlit.io) menggunakan akun GitHub Anda.
2. Klik **New app**.
3. Pilih repository `<username>/indodata-live-search`, branch `main`, dan **Main file path**: `app.py`.
4. Klik **Deploy!** — Streamlit Community Cloud akan otomatis membaca `requirements.txt` dan `.streamlit/config.toml` tanpa memerlukan database eksternal atau konfigurasi server tambahan.
