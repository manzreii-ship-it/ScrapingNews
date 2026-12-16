from __future__ import annotations

from typing import Dict, List, Set

from modules.models import SearchResult, SourceExecutionStatus
from modules.search_engine import run_live_search

PAGE_SIZE = 50


class SessionPaginationState:
    def __init__(self, query: str, category: str) -> None:
        self.query: str = query
        self.category: str = category
        self.all_results: List[SearchResult] = []
        self.statuses: List[SourceExecutionStatus] = []
        self.expanded_terms: List[str] = []
        self.duplicate_count: int = 0
        self.seen_keys: Set[str] = set()
        self.upstream_pages_fetched: int = 0
        self.current_ui_page: int = 1
        self.page_batches: Dict[int, List[SearchResult]] = {}
        self.news_batches_exhausted: bool = False
        self.upstream_exhausted: bool = False

    def fetch_next_upstream_page(self) -> int:
        next_up = self.upstream_pages_fetched + 1
        output = run_live_search(
            query=self.query,
            category=self.category,
            upstream_page=next_up,
            existing_seen_keys=self.seen_keys,
        )
        self.expanded_terms = output.expanded_terms
        self.seen_keys = output.seen_keys
        self.duplicate_count += output.duplicate_count
        self.upstream_pages_fetched = next_up
        self.page_batches[next_up] = output.results
        self.all_results.extend(output.results)
        self.statuses = output.statuses
        self.news_batches_exhausted = output.news_batches_exhausted
        if len(output.results) == 0:
            self.upstream_exhausted = True
        return len(output.results)

    def ensure_page_filled(self, current_filtered_count: int, target_page: int, per_page: int = PAGE_SIZE) -> int:
        """Fetch additional upstream batch(es) if needed to populate target_page with up to 50 items."""
        needed = target_page * per_page
        if current_filtered_count >= needed or self.upstream_exhausted:
            return 0
        total_added = 0
        for _ in range(2):
            added = self.fetch_next_upstream_page()
            total_added += added
            if added == 0 or len(self.all_results) >= needed or self.upstream_exhausted:
                break
        return total_added

    def get_ui_slice(self, filtered_results: List[SearchResult], per_page: int = PAGE_SIZE) -> List[SearchResult]:
        start = max(0, (self.current_ui_page - 1) * per_page)
        end = start + per_page
        return filtered_results[start:end]
