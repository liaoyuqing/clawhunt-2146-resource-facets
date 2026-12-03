"""create resource hall tables

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "streets",
        sa.Column("code", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("district", sa.String(length=64), nullable=False),
    )
    op.create_table(
        "industry_tags",
        sa.Column("code", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
    )
    op.create_table(
        "resources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("resource_type", sa.String(length=16), nullable=False),
        sa.Column("category_code", sa.String(length=32), nullable=False),
        sa.Column("street_code", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["street_code"], ["streets.code"]),
    )
    op.create_index("ix_resources_org_id", "resources", ["org_id"])
    op.create_index("ix_resources_site_id", "resources", ["site_id"])
    op.create_index("ix_resources_resource_type", "resources", ["resource_type"])
    op.create_index("ix_resources_category_code", "resources", ["category_code"])
    op.create_index("ix_resources_street_code", "resources", ["street_code"])
    op.create_index("ix_resources_status", "resources", ["status"])
    op.create_index("ix_resources_published_at", "resources", ["published_at"])
    op.create_index("ix_resources_expires_at", "resources", ["expires_at"])
    op.create_index("ix_resources_deleted_at", "resources", ["deleted_at"])
    op.create_table(
        "resource_industry_tags",
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("tag_code", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["resource_id"], ["resources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_code"], ["industry_tags.code"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("resource_id", "tag_code"),
    )


def downgrade() -> None:
    op.drop_table("resource_industry_tags")
    op.drop_index("ix_resources_deleted_at", table_name="resources")
    op.drop_index("ix_resources_expires_at", table_name="resources")
    op.drop_index("ix_resources_published_at", table_name="resources")
    op.drop_index("ix_resources_status", table_name="resources")
    op.drop_index("ix_resources_street_code", table_name="resources")
    op.drop_index("ix_resources_category_code", table_name="resources")
    op.drop_index("ix_resources_resource_type", table_name="resources")
    op.drop_index("ix_resources_site_id", table_name="resources")
    op.drop_index("ix_resources_org_id", table_name="resources")
    op.drop_table("resources")
    op.drop_table("industry_tags")
    op.drop_table("streets")
