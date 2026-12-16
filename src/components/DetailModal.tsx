import React from "react";
import { Check, Copy, ExternalLink, X } from "lucide-react";
import { SearchResultItem } from "../server/types";

interface DetailModalProps {
  item: SearchResultItem | null;
  copiedId: string | null;
  onCopy: (url: string, id: string) => void;
  onClose: () => void;
}

export function DetailModal({ item, copiedId, onCopy, onClose }: DetailModalProps) {
  if (!item) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="detail-modal-title"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl rounded-xl border border-slate-200 bg-white shadow-xl max-h-[88vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div className="min-w-0">
            <div className="text-xs font-medium text-slate-500">
              {item.category} · {item.sourceName} · Relevansi {item.relevanceScore}%
            </div>
            <h2 id="detail-modal-title" className="mt-1 text-lg font-semibold text-slate-900 leading-snug">
              {item.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors shrink-0"
            aria-label="Tutup detail"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="overflow-y-auto px-6 py-5 space-y-5 text-sm text-slate-700">
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 border-b border-slate-100 pb-4">
            <div>
              <dt className="text-xs font-medium text-slate-500">Penulis</dt>
              <dd className="mt-0.5 text-slate-900">{item.authors || "Tidak dicantumkan"}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Jurnal / Media</dt>
              <dd className="mt-0.5 text-slate-900">{item.venue || "-"}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Tanggal Publikasi</dt>
              <dd className="mt-0.5 font-mono text-xs text-slate-900 tabular-nums">
                {item.publishedDate || "Tidak tersedia"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Penerbit</dt>
              <dd className="mt-0.5 text-slate-900">{item.publisher || "-"}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">DOI</dt>
              <dd className="mt-0.5 font-mono text-xs text-slate-900 break-all">{item.doi || "-"}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Bahasa</dt>
              <dd className="mt-0.5 text-slate-900">{item.language || "-"}</dd>
            </div>
          </dl>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Abstrak / Ringkasan
            </h3>
            <p className="mt-2 leading-relaxed text-slate-700">
              {item.summary || "Abstrak atau ringkasan tidak disediakan oleh sumber asli."}
            </p>
          </div>

          {item.matchedTerms.length > 0 && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Kata Kunci Kontekstual yang Cocok
              </h3>
              <p className="mt-1.5 text-slate-700">{item.matchedTerms.join(" · ")}</p>
            </div>
          )}

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              URL Sumber Asli
            </h3>
            <p className="mt-1 font-mono text-xs text-slate-600 break-all">{item.url}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-slate-200 px-6 py-4 bg-slate-50 rounded-b-xl">
          <button
            type="button"
            onClick={() => onCopy(item.url, item.id)}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
          >
            {copiedId === item.id ? <Check className="h-4 w-4 text-emerald-600" /> : <Copy className="h-4 w-4" />}
            {copiedId === item.id ? "Link Tersalin" : "SALIN LINK"}
          </button>
          <a
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-lg bg-[#0F4C81] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0c3c66] transition-colors whitespace-nowrap shrink-0"
          >
            <ExternalLink className="h-4 w-4" />
            BACA SUMBER ASLI
          </a>
        </div>
      </div>
    </div>
  );
}
