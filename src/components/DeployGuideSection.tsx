import React from "react";
import { Download } from "lucide-react";

const AUDITED_SOURCES = [
  { name: "Crossref API", scope: "Artikel & Jurnal", endpoint: "api.crossref.org/works", pagination: "Native offset + rows" },
  { name: "DOAJ API", scope: "Jurnal Open Access", endpoint: "doaj.org/api/search/articles", pagination: "Native page + pageSize" },
  { name: "Europe PMC REST", scope: "Artikel & Jurnal", endpoint: "ebi.ac.uk/europepmc/webservices/rest/search", pagination: "Native page + pageSize" },
  { name: "OpenAlex API", scope: "Artikel, Jurnal & ID Filter", endpoint: "api.openalex.org/works", pagination: "Native page + per-page (deteksi 429)" },
  { name: "Semantic Scholar", scope: "Artikel Riset", endpoint: "api.semanticscholar.org/graph/v1/paper/search", pagination: "Native offset + limit (deteksi 429)" },
  { name: "arXiv, PubMed & Zenodo", scope: "Preprint, Biomedis & Repositori", endpoint: "export.arxiv.org / eutils.ncbi / zenodo.org", pagination: "Native start / retstart / page" },
  { name: "GARUDA & OAI-PMH ID", scope: "Jurnal Indonesia", endpoint: "garuda.kemdikbud.go.id / UGM & UI OAI", pagination: "OAI-PMH batch & fallback otomatis" },
  { name: "Berita RSS Indonesia & Global", scope: "Berita Langsung", endpoint: "Google News RSS, Antara, CNN ID, CNBC ID, Tempo, Republika, Liputan6, Okezone, BBC, Al Jazeera, NYT, DW", pagination: "Rotasi query batch RSS per halaman" },
];

export function DeployGuideSection() {
  return (
    <section id="panduan-deploy" className="mt-14 border-t border-slate-200 pt-10 space-y-8">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            Paket Python & Streamlit Community Cloud
          </h2>
          <p className="mt-1 text-sm text-slate-600 max-w-2xl">
            Unduh kode sumber lengkap berstruktur <span className="font-mono text-xs">indodata-live-search/</span> untuk dijalankan secara lokal maupun di-deploy gratis ke GitHub dan Streamlit Community Cloud.
          </p>
        </div>
        <a
          href="/api/download-zip"
          className="inline-flex items-center gap-2 rounded-lg bg-[#0F4C81] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#0c3c66] transition-colors whitespace-nowrap shrink-0 self-start"
        >
          <Download className="h-4 w-4" />
          Download indodata-live-search.zip
        </a>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-3">
          <h3 className="text-base font-semibold text-slate-900">01. Upload ke GitHub</h3>
          <ol className="list-decimal list-inside space-y-2 text-sm text-slate-700 leading-relaxed">
            <li>Unduh dan ekstrak arsip <span className="font-mono text-xs">indodata-live-search.zip</span>.</li>
            <li>Buat repository baru di GitHub (misalnya <span className="font-mono text-xs">indodata-live-search</span>).</li>
            <li>Jalankan <span className="font-mono text-xs">git init</span>, <span className="font-mono text-xs">git add .</span>, lalu <span className="font-mono text-xs">git commit -m "Initial commit"</span>.</li>
            <li>Tambahkan remote repository Anda dan jalankan <span className="font-mono text-xs">git push -u origin main</span>.</li>
          </ol>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-3">
          <h3 className="text-base font-semibold text-slate-900">02. Deploy di Streamlit Community Cloud</h3>
          <ol className="list-decimal list-inside space-y-2 text-sm text-slate-700 leading-relaxed">
            <li>Masuk ke <span className="font-mono text-xs">share.streamlit.io</span> dengan akun GitHub Anda.</li>
            <li>Klik <strong>New app</strong> lalu pilih repository dan branch <span className="font-mono text-xs">main</span>.</li>
            <li>Isi <strong>Main file path</strong> dengan <span className="font-mono text-xs">app.py</span> (atau <span className="font-mono text-xs">indodata-live-search/app.py</span> jika folder induk ikut di-push).</li>
            <li>Klik <strong>Deploy</strong>. Seluruh dependensi pada <span className="font-mono text-xs">requirements.txt</span> terpasang otomatis tanpa database eksternal.</li>
          </ol>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4">
          <h3 className="text-base font-semibold text-slate-900">Daftar API & Sumber Data Terverifikasi</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-6 py-3">Sumber</th>
                <th className="px-6 py-3">Cakupan</th>
                <th className="px-6 py-3">Endpoint</th>
                <th className="px-6 py-3">Mekanisme Pagination</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {AUDITED_SOURCES.map((src) => (
                <tr key={src.name} className="hover:bg-slate-50/70">
                  <td className="px-6 py-3 font-medium text-slate-900 whitespace-nowrap">{src.name}</td>
                  <td className="px-6 py-3 whitespace-nowrap">{src.scope}</td>
                  <td className="px-6 py-3 font-mono text-xs text-slate-600">{src.endpoint}</td>
                  <td className="px-6 py-3 text-slate-600">{src.pagination}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
