"""Fictional seed data. No real company, person or address is used."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy.orm import Session

from app import models

ORG_ID = uuid.UUID("0f0f0f0f-0000-4000-8000-000000000001")
SITE_A = uuid.UUID("0f0f0f0f-0000-4000-8000-0000000000a1")
SITE_B = uuid.UUID("0f0f0f0f-0000-4000-8000-0000000000b1")
AUTHOR = uuid.UUID("0f0f0f0f-0000-4000-8000-0000000000c1")

STREETS: tuple[tuple[str, str, str], ...] = (
    ("ST-01", "青松街", "东城区"),
    ("ST-02", "滨河路", "西城区"),
    ("ST-03", "梧桐巷", "南城区"),
    ("ST-04", "望江道", "北城区"),
    ("ST-05", "云杉路", "高新区"),
    ("ST-06", "白桦街", "经开区"),
    ("ST-09", "隐秀路", "老城区"),
)

TAGS: tuple[tuple[str, str], ...] = (
    ("TAG-01", "空间运营"),
    ("TAG-02", "商务服务"),
    ("TAG-03", "活动场地"),
    ("TAG-04", "财税审计"),
    ("TAG-05", "投融资"),
    ("TAG-06", "人力资源"),
    ("TAG-07", "技术研发"),
    ("TAG-08", "渠道代理"),
    ("TAG-09", "政策申报"),
    ("TAG-10", "餐饮配套"),
    ("TAG-11", "临时标签"),
    ("TAG-12", "会议服务"),
)

# key, title, type, category, street, tags, status, expires_in_days, deleted, site
RESOURCES: tuple[dict, ...] = (
    {
        "key": "R01",
        "title": "共享办公 青松中心 工位",
        "type": "supply",
        "category": "venue",
        "street": "ST-01",
        "tags": ("TAG-01", "TAG-02"),
        "published_days": 1,
    },
    {
        "key": "R02",
        "title": "共享办公 青松中心 整层求租",
        "type": "demand",
        "category": "venue",
        "street": "ST-01",
        "tags": ("TAG-01",),
        "published_days": 2,
    },
    {
        "key": "R03",
        "title": "共享办公 滨河路 路演厅",
        "type": "supply",
        "category": "venue",
        "street": "ST-02",
        "tags": ("TAG-03",),
        "published_days": 3,
    },
    {
        "key": "R04",
        "title": "共享 财税代办与审计服务",
        "type": "supply",
        "category": "service",
        "street": "ST-01",
        "tags": ("TAG-01", "TAG-04"),
        "published_days": 4,
    },
    {
        "key": "R05",
        "title": "品牌设计外包需求",
        "type": "demand",
        "category": "service",
        "street": "ST-02",
        "tags": ("TAG-02",),
        "published_days": 5,
    },
    {
        "key": "R06",
        "title": "产业基金 早期项目直投",
        "type": "supply",
        "category": "capital",
        "street": "ST-03",
        "tags": ("TAG-05",),
        "published_days": 6,
    },
    {
        "key": "R07",
        "title": "并购标的寻找 智能制造",
        "type": "demand",
        "category": "capital",
        "street": "ST-03",
        "tags": ("TAG-01",),
        "published_days": 7,
    },
    {
        "key": "R08",
        "title": "共享 高端人才寻访服务",
        "type": "supply",
        "category": "talent",
        "street": "ST-04",
        "tags": ("TAG-06",),
        "published_days": 8,
    },
    {
        "key": "R09",
        "title": "工业视觉算法联合研发",
        "type": "supply",
        "category": "tech",
        "street": "ST-02",
        "tags": ("TAG-04", "TAG-07"),
        "published_days": 9,
    },
    {
        "key": "R10",
        "title": "渠道代理招募 华东区",
        "type": "demand",
        "category": "channel",
        "street": None,
        "tags": ("TAG-08",),
        "published_days": 10,
        "site": "B",
    },
    {
        "key": "R11",
        "title": "专精特新申报辅导",
        "type": "supply",
        "category": "policy",
        "street": "ST-05",
        "tags": ("TAG-09",),
        "published_days": 11,
    },
    {
        "key": "R12",
        "title": "园区咖啡空间联营",
        "type": "supply",
        "category": "other",
        "street": "ST-01",
        "tags": ("TAG-02", "TAG-10"),
        "published_days": 12,
    },
    {
        "key": "R17",
        "title": "共享办公 认证会议室",
        "type": "supply",
        "category": "venue",
        "street": "ST-06",
        "tags": ("TAG-12",),
        "published_days": 0,
        "expires_in_days": 3,
    },
    # --- off shelf on purpose: these must never appear in any count ---
    {
        "key": "R13",
        "title": "已下架 共享办公",
        "type": "supply",
        "category": "venue",
        "street": "ST-09",
        "tags": ("TAG-11",),
        "status": "unlisted",
    },
    {
        "key": "R14",
        "title": "已过期 共享办公",
        "type": "supply",
        "category": "venue",
        "street": "ST-09",
        "tags": ("TAG-11",),
        "status": "expired",
    },
    {
        "key": "R15",
        "title": "时间过期 共享办公",
        "type": "supply",
        "category": "venue",
        "street": "ST-09",
        "tags": ("TAG-11",),
        "expires_in_days": -1,
    },
    {
        "key": "R16",
        "title": "已删除 共享办公",
        "type": "supply",
        "category": "venue",
        "street": "ST-09",
        "tags": ("TAG-11",),
        "deleted": True,
    },
)


def resource_id(key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2146/" + key)


def seed_canonical(session: Session, now) -> None:
    for code, name, district in STREETS:
        session.add(models.Street(code=code, name=name, district=district))
    for code, name in TAGS:
        session.add(models.IndustryTag(code=code, name=name))
    session.flush()

    tags = {tag.code: tag for tag in session.query(models.IndustryTag).all()}
    for spec in RESOURCES:
        expires_at = None
        if spec.get("expires_in_days") is not None:
            expires_at = now + timedelta(days=spec["expires_in_days"])
        resource = models.Resource(
            id=resource_id(spec["key"]),
            org_id=ORG_ID,
            site_id=SITE_B if spec.get("site") == "B" else SITE_A,
            title=spec["title"],
            resource_type=spec["type"],
            category_code=spec["category"],
            street_code=spec["street"],
            status=spec.get("status", "listed"),
            published_at=now - timedelta(days=spec.get("published_days", 1)),
            expires_at=expires_at,
            created_at=now - timedelta(days=30),
            created_by=AUTHOR,
            updated_at=now - timedelta(hours=1),
            deleted_at=now - timedelta(hours=2) if spec.get("deleted") else None,
        )
        resource.industry_tags = [tags[code] for code in spec["tags"]]
        session.add(resource)
    session.flush()


def seed_many_tags(session: Session, now) -> None:
    """35 on-shelf resources, one unique tag each, to prove the 30 tag cap."""
    session.add(models.Street(code="ST-01", name="青松街", district="东城区"))
    for index in range(1, 36):
        code = f"TAG-{index:02d}"
        session.add(models.IndustryTag(code=code, name=f"标签{index:02d}"))
    session.flush()
    tags = {tag.code: tag for tag in session.query(models.IndustryTag).all()}
    street = session.get(models.Street, "ST-01")
    for index in range(1, 36):
        code = f"TAG-{index:02d}"
        resource = models.Resource(
            id=resource_id(f"MANY-{index:02d}"),
            org_id=ORG_ID,
            site_id=SITE_A,
            title=f"标签样本 {index:02d}",
            resource_type="supply",
            category_code="venue",
            street_code=street.code,
            status="listed",
            published_at=now - timedelta(days=index),
            created_at=now - timedelta(days=30),
            created_by=AUTHOR,
            updated_at=now - timedelta(hours=1),
        )
        resource.industry_tags = [tags[code]]
        session.add(resource)
    session.flush()
