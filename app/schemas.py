"""Response models.

The facet payload deliberately contains only codes, display names and counts:
no company, contact or per resource field can leak through this endpoint.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FacetOption(BaseModel):
    code: str
    name: str
    count: int = Field(ge=0)


class StreetFacetOption(FacetOption):
    district: str


class FacetResponse(BaseModel):
    types: list[FacetOption]
    categories: list[FacetOption]
    industry_tags: list[FacetOption]
    streets: list[StreetFacetOption]
    total: int = Field(ge=0)


class StreetRef(BaseModel):
    code: str
    name: str
    district: str


class ResourceItem(BaseModel):
    id: str
    title: str
    type: str
    category: str
    industry_tags: list[str]
    street: StreetRef | None = None
    published_at: datetime | None = None


class ResourceListResponse(BaseModel):
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    items: list[ResourceItem]
