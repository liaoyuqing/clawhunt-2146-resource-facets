"""Fixed vocabularies shared by the API and the tests."""

from __future__ import annotations

# 8 fixed categories of the member space resource hall. Order is part of the
# response contract: the panel renders the options in this order.
CATEGORIES: tuple[tuple[str, str], ...] = (
    ("venue", "场地空间"),
    ("service", "企业服务"),
    ("capital", "资本对接"),
    ("talent", "人才服务"),
    ("policy", "政策申报"),
    ("tech", "技术合作"),
    ("channel", "渠道商机"),
    ("other", "其他资源"),
)

CATEGORY_CODES: tuple[str, ...] = tuple(code for code, _ in CATEGORIES)
CATEGORY_NAMES: dict[str, str] = dict(CATEGORIES)

RESOURCE_TYPES: tuple[tuple[str, str], ...] = (
    ("supply", "供给"),
    ("demand", "需求"),
)

TYPE_CODES: tuple[str, ...] = tuple(code for code, _ in RESOURCE_TYPES)
TYPE_NAMES: dict[str, str] = dict(RESOURCE_TYPES)

# Facet cache lives for 10 minutes, as required by the ticket.
CACHE_TTL_SECONDS = 600

# industry_tags only exposes the 30 most used tags of the current slice.
INDUSTRY_TAG_LIMIT = 30

# Events that change the on-shelf set and therefore must drop the facet cache.
CACHE_INVALIDATING_EVENTS: frozenset[str] = frozenset(
    {
        "resource.published",
        "resource.unpublished",
        "resource.expired",
        "resource.deleted",
    }
)

CACHE_NAMESPACE = "mini:facets"
