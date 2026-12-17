from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Set

from modules.models import SearchResult, SourceExecutionStatus

if TYPE_CHECKING:
    from modules.search_engine import EngineSearchOutput

PAGE_SIZE = 50
PER_SOURCE_LIVE_BATCH = 15
MAX_UPSTREAM_ROUNDS_PER_PAGE = 3
MAX_UPSTREAM_PAGE_LIMIT = 30


class SessionPaginationState:
    """Per-keyword isolated session state implementing True Live Pagination (50 unique items/page)."""

    def __init__(
        self,
        query: str,
        category: str,
        search_fn: Optional[Callable[..., "EngineSearchOutput"]] = None,
    ) -> None:
        self.query: str = query
        self.category: str = category
        self._search_fn: Optional[Callable[..., Any]] = search_fn

        # Page cache: page_num (1-indexed) -> up to 50 unique SearchResult items
        self.pages: Dict[int, List[SearchResult]] = {}
        self.seen_result_ids: Set[str] = set()

        # Internal diagnostic state (kept out of simplified user UI)
        self.statuses: List[SourceExecutionStatus] = []
        self.source_capabilities: Dict[str, Dict[str, object]] = {}
        self.expanded_terms: List[str] = []
        self.duplicate_count: int = 0
        self.upstream_pages_fetched: int = 0
        self.current_ui_page: int = 1
        self.news_batches_exhausted: bool = False
        self.upstream_exhausted: bool = False
        self.exhausted_message: str = ""
        self.rejected_sources: List[Any] = []

    @property
    def seen_keys(self) -> Set[str]:
        return self.seen_result_ids

    @seen_keys.setter
    def seen_keys(self, value: Set[str]) -> None:
        self.seen_result_ids = value

    @property
    def all_results(self) -> List[SearchResult]:
        combined: List[SearchResult] = []
        for p_idx in sorted(self.pages.keys()):
            combined.extend(self.pages[p_idx])
        return combined

    @property
    def total_loaded_pages(self) -> int:
        return len(self.pages)

    def _record_source_capabilities(self, statuses: List[SourceExecutionStatus]) -> bool:
        """Update internal pagination/exhaustion state per source; return True if any source may have more."""
        any_paginatable_remaining = False
        for st in statuses:
            key = f"{st.category}:{st.source_name}"
            still_has_more = bool(st.supports_pagination and st.has_more)
            self.source_capabilities[key] = {
                "source_name": st.source_name,
                "category": st.category,
                "supports_pagination": st.supports_pagination,
                "has_more": still_has_more,
                "status": st.status,
                "note": st.pagination_note or st.error_message,
            }
            if still_has_more:
                any_paginatable_remaining = True
        return any_paginatable_remaining

    def _fetch_one_upstream_round(self, remaining_slots: int) -> List[SearchResult]:
        next_up = self.upstream_pages_fetched + 1
        if next_up > MAX_UPSTREAM_PAGE_LIMIT:
            self.upstream_exhausted = True
            return []

        search_callable = self._search_fn
        if search_callable is None:
            from modules.search_engine import run_live_search

            search_callable = run_live_search

        output = search_callable(
            query=self.query,
            category=self.category,
            upstream_page=next_up,
            existing_seen_keys=self.seen_result_ids,
            per_source=PER_SOURCE_LIVE_BATCH,
            max_results=remaining_slots,
        )
        self.expanded_terms = output.expanded_terms
        self.seen_result_ids = output.seen_keys
        self.duplicate_count += output.duplicate_count
        self.upstream_pages_fetched = next_up
        self.statuses = output.statuses
        self.news_batches_exhausted = output.news_batches_exhausted
        if getattr(output, "rejected_sources", None):
            self.rejected_sources.extend(output.rejected_sources)

        any_more = self._record_source_capabilities(output.statuses)
        if not any_more and output.news_batches_exhausted:
            self.upstream_exhausted = True
        return output.results[:remaining_slots]

    def _collect_unique_page(self, page_number: int) -> List[SearchResult]:
        collected: List[SearchResult] = []
        consecutive_empty = 0

        for _ in range(MAX_UPSTREAM_ROUNDS_PER_PAGE):
            remaining = PAGE_SIZE - len(collected)
            if remaining <= 0 or self.upstream_exhausted:
                break

            batch = self._fetch_one_upstream_round(remaining)
            if batch:
                collected.extend(batch)
                consecutive_empty = 0
            else:
                consecutive_empty += 1
                if self.upstream_exhausted or consecutive_empty >= 2:
                    self.upstream_exhausted = True
                    break

        if collected:
            self.pages[page_number] = collected[:PAGE_SIZE]
            self.exhausted_message = ""
        else:
            self.upstream_exhausted = True
            self.exhausted_message = "Tidak ada hasil baru untuk halaman berikutnya."

        return self.pages.get(page_number, [])

    def load_first_page(self) -> List[SearchResult]:
        """Initial live search: collect up to 50 unique items for Page 1."""
        if 1 in self.pages:
            self.current_ui_page = 1
            return self.pages[1]
        items = self._collect_unique_page(1)
        self.current_ui_page = 1
        return items

    def go_previous(self) -> bool:
        """Return to cached previous page WITHOUT re-querying upstream sources."""
        if self.current_ui_page > 1:
            self.current_ui_page -= 1
            self.exhausted_message = ""
            return True
        return False

    def go_next(self) -> List[SearchResult]:
        """Advance to cached next page OR trigger on-demand live upstream retrieval for up to 50 new items."""
        target_page = self.current_ui_page + 1

        if target_page in self.pages:
            self.current_ui_page = target_page
            self.exhausted_message = ""
            return self.pages[target_page]

        if self.upstream_exhausted:
            self.exhausted_message = "Tidak ada hasil baru untuk halaman berikutnya."
            return []

        new_items = self._collect_unique_page(target_page)
        if new_items:
            self.current_ui_page = target_page
            return new_items

        self.upstream_exhausted = True
        self.exhausted_message = "Tidak ada hasil baru untuk halaman berikutnya."
        return []

    def get_current_page_items(self) -> List[SearchResult]:
        return self.pages.get(self.current_ui_page, [])

    # Backward-compatible helpers kept for any external callers/tests
    def fetch_next_upstream_page(self) -> int:
        target = self.total_loaded_pages + 1
        items = self._collect_unique_page(target)
        if target == 1:
            self.current_ui_page = 1
        return len(items)

    def ensure_page_filled(
        self,
        current_filtered_count: int = 0,
        target_page: Optional[int] = None,
        per_page: int = PAGE_SIZE,
    ) -> int:
        del current_filtered_count, per_page
        tgt = target_page if target_page is not None else self.current_ui_page + 1
        if tgt in self.pages:
            return len(self.pages[tgt])
        items = self._collect_unique_page(tgt)
        return len(items)

    def get_ui_slice(self, filtered_results: List[SearchResult], per_page: int = PAGE_SIZE) -> List[SearchResult]:
        if self.current_ui_page in self.pages:
            return self.pages[self.current_ui_page]
        start = max(0, (self.current_ui_page - 1) * per_page)
        return filtered_results[start : start + per_page]
