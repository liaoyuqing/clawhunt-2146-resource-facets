"""SQLAlchemy 2.0 models for the resource hall.

Every business table carries the shared columns required by the platform
convention: id / org_id / site_id / created_at / created_by / updated_at /
deleted_at (soft delete).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.clock import utcnow


class Base(DeclarativeBase):
    pass


resource_industry_tags = Table(
    "resource_industry_tags",
    Base.metadata,
    Column(
        "resource_id",
        Uuid(as_uuid=True),
        ForeignKey("resources.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "tag_code",
        String(32),
        ForeignKey("industry_tags.code", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Street(Base):
    __tablename__ = "streets"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    district: Mapped[str] = mapped_column(String(64), nullable=False)


class IndustryTag(Base):
    __tablename__ = "industry_tags"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    category_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    street_code: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("streets.code"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="listed", index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)

    industry_tags: Mapped[list[IndustryTag]] = relationship(
        secondary=resource_industry_tags,
        lazy="selectin",
        order_by=IndustryTag.code,
    )
