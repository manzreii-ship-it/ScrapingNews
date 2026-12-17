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

## Daftar Sumber Data Khusus Indonesia (Indonesia-Only)
1. **Berita Nasional Indonesia (RSS & Media Indonesia Terverifikasi)**: ANTARA News, detikcom (detikNews, Finance, Inet, Health, Sport, Sepakbola), CNN Indonesia, CNBC Indonesia, Tempo, Republika, Media Indonesia, Liputan6, Katadata, Kumparan, Okezone, Sindonews, VIVA, serta penelusuran media Indonesia terverifikasi (Kompas, Tribunnews, Bisnis Indonesia, Kontan, Tirto, IDN Times, Suara, Merdeka, Jawa Pos, dll.).
2. **Jurnal & Repositori Perguruan Tinggi Indonesia (OJS & OAI-PMH)**: BRIN E-Journal, UNDIP, IPB University, UNS, UMM, UNY, UII, UIN Syarif Hidayatullah Jakarta, UNHAS, USU TALENTA, UNAND, UI ScholarHub, ITB Journals, UB Journal, Telkom University OpenLibrary, GARUDA Kemdikbud, Neliti, serta Jurnal Nasional Indonesia terverifikasi (`country:ID`).
3. **Artikel Institusi & Universitas Indonesia**: Feed resmi UGM, UNDIP, Universitas Brawijaya, UII, Telkom University, serta publikasi ilmiah institusi Indonesia terverifikasi.
4. **Validasi Asal Sumber**: Seluruh media & sumber akademik internasional (`BBC`, `Al Jazeera`, `NYT`, `DW`, `Google News Global`, `Bing News Global`, `arXiv`, `PubMed`, `Europe PMC`, `OpenAIRE`, `Semantic Scholar`, `OpenAlex`, `Crossref`, `Zenodo`) dinonaktifkan. Setiap hasil melewati validator asal penerbit/institusi Indonesia sebelum ditampilkan.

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
