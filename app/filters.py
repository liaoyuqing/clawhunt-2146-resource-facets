"""Filter value object.

One instance is shared by the list endpoint and the facet endpoint, so both
sides always see the exact same filter set. Values inside a group are
de-duplicated and sorted, which also makes the cache key canonical: the same
selection always hashes to the same key regardless of query string order.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

GROUP_TYPE = "type"
GROUP_CATEGORY = "category"
GROUP_INDUSTRY = "industry"
GROUP_STREET = "street"

# Groups that participate in the facet self-exclusion rule.
FILTER_GROUPS: frozenset[str] = frozenset(
    {GROUP_TYPE, GROUP_CATEGORY, GROUP_INDUSTRY, GROUP_STREET}
)


def normalize_values(values: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    """Accept repeated params and comma separated params, then sort/dedupe."""
    if not values:
        return ()
    out: list[str] = []
    for raw in values:
        for piece in str(raw).split(","):
            piece = piece.strip()
            if piece and piece not in out:
                out.append(piece)
    return tuple(sorted(out))


@dataclass(frozen=True)
class ResourceFilters:
    types: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    industry_tags: tuple[str, ...] = ()
    streets: tuple[str, ...] = ()
    keyword: str | None = None
    site_id: uuid.UUID | None = None

    def canonical_items(self) -> tuple[tuple[str, str], ...]:
        items: list[tuple[str, str]] = []
        if self.types:
            items.append((GROUP_TYPE, ",".join(self.types)))
        if self.categories:
            items.append((GROUP_CATEGORY, ",".join(self.categories)))
        if self.industry_tags:
            items.append((GROUP_INDUSTRY, ",".join(self.industry_tags)))
        if self.streets:
            items.append((GROUP_STREET, ",".join(self.streets)))
        if self.keyword:
            items.append(("q", self.keyword.strip().lower()))
        if self.site_id is not None:
            items.append(("site_id", str(self.site_id)))
        return tuple(sorted(items))

    def canonical_string(self) -> str:
        return "&".join(f"{key}={value}" for key, value in self.canonical_items())

    def cache_fingerprint(self) -> str:
        """sha256 of the sorted parameter set, hex encoded."""
        return hashlib.sha256(self.canonical_string().encode("utf-8")).hexdigest()

    def has_any_group_filter(self) -> bool:
        return any((self.types, self.categories, self.industry_tags, self.streets))
