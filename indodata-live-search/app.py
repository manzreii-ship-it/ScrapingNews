from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from modules.export import export_csv_bytes, export_xlsx_bytes, make_export_filename
from modules.models import CATEGORY_ALL
from modules.pagination import PAGE_SIZE, SessionPaginationState

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

st.set_page_config(
    page_title="INDODATA LIVE SEARCH",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _render_html(html_markup: str) -> None:
    """Strip leading indentation/blank lines so Markdown never treats HTML/SVG as code blocks."""
    compact = "\n".join(line.lstrip() for line in html_markup.splitlines() if line.strip())
    st.markdown(compact, unsafe_allow_html=True)


def _load_asset(filename: str) -> str:
    asset_path = ASSETS_DIR / filename
    if asset_path.exists():
        return asset_path.read_text(encoding="utf-8")
    return ""


def _inject_styles() -> None:
    css_text = _load_asset("style.css")
    if css_text:
        st.markdown(f"<style>{css_text}</style>", unsafe_allow_html=True)


def _logo_svg(size_px: int = 96, uid: str = "hero") -> str:
    return (
        f'<svg class="indodata-logo-svg" width="{size_px}" height="{size_px}" '
        f'style="display:block;width:{size_px}px;height:{size_px}px;margin:0 auto;" '
        f'viewBox="0 0 120 120" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<defs>'
        f'<linearGradient id="lensGrad_{uid}" x1="25" y1="22" x2="88" y2="85" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0%" stop-color="#0266D6" />'
        f'<stop offset="100%" stop-color="#38BDF8" />'
        f'</linearGradient>'
        f'<linearGradient id="handleGrad_{uid}" x1="78" y1="74" x2="103" y2="99" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0%" stop-color="#0266D6" />'
        f'<stop offset="100%" stop-color="#0E86F5" />'
        f'</linearGradient>'
        f'</defs>'
        f'<path d="M17 61C15 33 36 12 65 15C50 18 32 32 25 59L17 61Z" fill="#D71920" />'
        f'<path d="M20 66C20 43 35 23 59 19C43 26 30 43 27 65L20 66Z" fill="#F1F5F9" />'
        f'<circle cx="58" cy="54" r="29" stroke="url(#lensGrad_{uid})" stroke-width="8" fill="#F8FBFF" />'
        f'<path d="M35 46C38 44 43 49 46 53C43 55 38 51 35 46ZM47 57C51 56 56 57 59 59C55 61 50 60 47 57ZM60 59C63 59 66 59 68 60C66 61 62 61 60 59ZM55 46C59 44 65 45 66 50C63 54 57 53 55 46ZM67 48C71 46 74 49 72 54C69 54 67 51 67 48ZM74 52C78 51 83 53 85 58C80 59 76 57 74 52Z" fill="#0266D6" />'
        f'<path d="M79 75L99 95" stroke="url(#handleGrad_{uid})" stroke-width="12" stroke-linecap="round" />'
        f'</svg>'
    )


def _start_new_search(clean_query: str) -> None:
    st.session_state.is_loading_page = True
    try:
        state = SessionPaginationState(query=clean_query, category=CATEGORY_ALL)
        with st.spinner("Mencari artikel, jurnal, dan berita langsung..."):
            state.fetch_next_upstream_page()
            state.current_ui_page = 1
        sessions = st.session_state.setdefault("search_sessions", {})
        sessions[clean_query.lower()] = state
        st.session_state.search_state = state
    finally:
        st.session_state.is_loading_page = False


def _render_homepage() -> None:
    _render_html(
        f"""
        <div class="indodata-home-shell">
          <div class="indodata-brand-box">
            {_logo_svg(96, "hero")}
            <div class="indodata-brand-title">INDODATA</div>
            <div class="indodata-brand-sub">LIVE SEARCH</div>
          </div>
        </div>
        """
    )

    with st.form("home_search_form", clear_on_submit=False):
        col_q, col_btn = st.columns([5.2, 1.35])
        with col_q:
            query_input = st.text_input(
                "Kata Kunci",
                placeholder="",
                label_visibility="collapsed",
            )
        with col_btn:
            submitted = st.form_submit_button("🔎 Search", type="primary", use_container_width=True)

    waves_markup = _load_asset("waves.svg")
    if waves_markup:
        _render_html(waves_markup)

    if submitted and not st.session_state.get("is_loading_page", False):
        clean = query_input.strip()
        if not clean:
            st.warning("Masukkan kata kunci terlebih dahulu sebelum menekan Search.")
        else:
            _start_new_search(clean)
            st.rerun()


def main() -> None:
    _inject_styles()

    if "search_state" not in st.session_state:
        st.session_state.search_state = None
    if "search_sessions" not in st.session_state:
        st.session_state.search_sessions = {}
    if "is_loading_page" not in st.session_state:
        st.session_state.is_loading_page = False

    state: SessionPaginationState | None = st.session_state.search_state
    if state is None:
        _render_homepage()
        return

    # Compact Header (Logo + Kembali ke Beranda + Search Bar)
    top_left, top_right = st.columns([5, 1.6])
    with top_left:
        _render_html(
            f"""
            <div style="display:flex;align-items:center;gap:10px;margin-bottom:0.25rem;">
              {_logo_svg(38, "compact")}
              <div style="line-height:1.05;">
                <div style="font-size:1.1rem;font-weight:800;color:#0B2A5B;">INDODATA</div>
                <div style="font-size:0.68rem;font-weight:700;color:#0266D6;letter-spacing:0.12em;">LIVE SEARCH</div>
              </div>
            </div>
            """
        )
    with top_right:
        if st.button("Kembali ke Beranda", use_container_width=True, disabled=st.session_state.is_loading_page):
            st.session_state.search_state = None
            st.rerun()

    with st.form("results_search_form", clear_on_submit=False):
        col_q, col_btn = st.columns([5.2, 1.35])
        with col_q:
            query_input = st.text_input(
                "Kata Kunci Pencarian",
                value=state.query,
                placeholder="Cari artikel, jurnal, atau berita...",
                label_visibility="collapsed",
            )
        with col_btn:
            submitted = st.form_submit_button("🔎 Search", type="primary", use_container_width=True)

    if submitted and not st.session_state.is_loading_page:
        clean = query_input.strip()
        if not clean:
            st.warning("Masukkan kata kunci terlebih dahulu sebelum menekan Search.")
        else:
            _start_new_search(clean)
            st.rerun()

    # 1. Keyword yang sedang dicari
    active_page = getattr(state, "current_ui_page", 1)
    if hasattr(state, "get_current_page_items"):
        visible = state.get_current_page_items()[:PAGE_SIZE]
    else:
        visible = state.get_ui_slice(state.all_results, PAGE_SIZE)[:PAGE_SIZE]
    page_start_index = (active_page - 1) * PAGE_SIZE + 1

    st.markdown(f"### Hasil pencarian: **{html.escape(state.query)}**")

    # 2. Daftar hasil pencarian (card sederhana & ringkas)
    if not visible:
        st.info("Tidak ada hasil ditemukan untuk kata kunci tersebut.")
    else:
        for idx, item in enumerate(visible):
            global_idx = page_start_index + idx
            safe_title = html.escape(item.title or "")
            raw_summary = (item.summary or "").strip()
            if len(raw_summary) > 220:
                raw_summary = raw_summary[:220].rstrip() + "..."
            safe_summary = html.escape(raw_summary)

            meta_pieces = [html.escape(item.source_name or "Sumber Web")]
            if item.published_date:
                meta_pieces.append(html.escape(item.published_date))
            authors_clean = (item.authors or "").strip()
            if authors_clean and authors_clean.lower() != "tidak dicantumkan":
                meta_pieces.append(html.escape(authors_clean))

            summary_block = f'<div class="result-summary">{safe_summary}</div>' if safe_summary else ""
            _render_html(
                f"""
                <div class="result-card">
                    <div class="result-title">{global_idx}. {safe_title}</div>
                    {summary_block}
                    <div class="result-meta">{' · '.join(meta_pieces)}</div>
                </div>
                """
            )
            st.link_button("Baca Sumber Asli", item.url)

    exhausted_msg = getattr(state, "exhausted_message", "")
    total_loaded = getattr(
        state,
        "total_loaded_pages",
        max(1, (len(state.all_results) + PAGE_SIZE - 1) // PAGE_SIZE),
    )
    is_exhausted = bool(getattr(state, "upstream_exhausted", False))

    if exhausted_msg and active_page >= total_loaded and is_exhausted:
        st.info(exhausted_msg)

    # 3. True Live Pagination (Previous | Halaman X | Next)
    pages_dict = getattr(state, "pages", None)
    is_next_cached = (
        (active_page + 1) in pages_dict
        if isinstance(pages_dict, dict)
        else len(state.all_results) > active_page * PAGE_SIZE
    )
    disable_next = st.session_state.is_loading_page or (not is_next_cached and is_exhausted)

    p1, p2, p3 = st.columns([1.4, 3.2, 1.4])
    with p1:
        if st.button(
            "Previous",
            disabled=(active_page <= 1 or st.session_state.is_loading_page),
            use_container_width=True,
        ):
            if hasattr(state, "go_previous"):
                state.go_previous()
            elif state.current_ui_page > 1:
                state.current_ui_page -= 1
            st.rerun()
    with p2:
        st.markdown(
            f"<div style='text-align:center;padding-top:0.45rem;font-size:0.9rem;color:#475569;'>"
            f"Halaman <b>{active_page}</b>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with p3:
        if st.button("Next", disabled=disable_next, use_container_width=True):
            st.session_state.is_loading_page = True
            try:
                if is_next_cached:
                    state.current_ui_page = active_page + 1
                elif hasattr(state, "go_next"):
                    with st.spinner("Mengambil data baru halaman berikutnya..."):
                        state.go_next()
                else:
                    with st.spinner("Mengambil data baru halaman berikutnya..."):
                        added = state.fetch_next_upstream_page()
                    if added > 0:
                        state.current_ui_page += 1
            finally:
                st.session_state.is_loading_page = False
            st.rerun()

    # 4 & 5. Download CSV & Excel Per Halaman (maksimal 50 data halaman aktif)
    if visible:
        st.markdown("")
        q_slug = make_export_filename(state.query, active_page, "csv").replace(f"_page_{active_page}.csv", "")
        ex1, ex2, _ = st.columns([2.2, 2.2, 5.6])
        with ex1:
            st.download_button(
                label=f"Download CSV Halaman {active_page}",
                data=export_csv_bytes(visible, start_index=page_start_index),
                file_name=make_export_filename(state.query, active_page, "csv"),
                mime="text/csv",
                key=f"dl_csv_{q_slug}_p{active_page}_{len(visible)}",
                use_container_width=True,
            )
        with ex2:
            st.download_button(
                label=f"Download Excel Halaman {active_page}",
                data=export_xlsx_bytes(visible, start_index=page_start_index),
                file_name=make_export_filename(state.query, active_page, "xlsx"),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"dl_xlsx_{q_slug}_p{active_page}_{len(visible)}",
                use_container_width=True,
            )


if __name__ == "__main__":
    main()
