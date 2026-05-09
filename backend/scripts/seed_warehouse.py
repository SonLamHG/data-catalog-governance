"""Seed the demo `warehouse` Postgres with realistic e-commerce data.

Architecture: this script implements **Option B** of the data-layer choice —
a fully separate Postgres cluster (the `warehouse` docker-compose service on
port 5434) acts as the live source the catalog points at. This matches the
enterprise pattern (catalog ≠ data store) and exercises every Connector
roadmap phase end-to-end with meaningful scores.

Flow:
  1. Connect to warehouse as admin (`postgres`).
  2. Drop + recreate `ecom` schema (idempotent).
  3. Create 9 tables matching the Olist ecommerce schema.
  4. Load data — try Olist CSVs from `backend/seed_data/olist/`; fall back to
     Faker-synthesized data with the same schema if missing.
  5. Overlay VN-localised PII on `customers` and `sellers` (Vietnamese names,
     CMND/CCCD, +84 phone, MST business id) so the PII recognizers actually
     fire.
  6. Add indexes on FKs + timestamps (mimics warehouse production).
  7. Provision read-only role `wh_reader` (least-privilege — what the catalog
     actually connects as).
  8. Register each table as a `dataset_source_connections` row in the catalog
     DB via `connection_service.discover_and_register_dataset` — schema is
     introspected from the warehouse, not hand-written here.

Re-runnable: each invocation drops the schema and re-seeds. Catalog rows are
upserted by `dataset_name` so existing dataset entries are preserved-and-updated.

Usage:
    docker-compose --profile=warehouse up -d
    cd backend
    python -m scripts.seed_warehouse [--volume 50000]
"""
from __future__ import annotations

import argparse
import csv
import logging
import os
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

# Allow running as `python -m scripts.seed_warehouse` from backend/ directory
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import secrets as secret_store  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.dataset import Dataset, DatasetColumn  # noqa: E402
from app.models.dataset_source import DatasetSourceConnection  # noqa: E402
from app.models.lineage import LineageEdge  # noqa: E402
from app.models.operations import AIJobRun  # noqa: E402
from app.services import connection_service  # noqa: E402

log = logging.getLogger("seed_warehouse")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)


# ---------------------------------------------------------------------------
# Constants — table metadata + volume defaults
# ---------------------------------------------------------------------------


SEED = 42  # reproducibility for synthetic mode

OLIST_DIR = Path(__file__).resolve().parents[1] / "seed_data" / "olist"

# Logical mapping for catalog registration: per-table source_system, tags, PK
# columns, mandatory columns, and freshness column. The catalog uses these to
# score Pillar A measures meaningfully. Match the OMS/CRM/PIM systems mentioned
# in docs/AI20K-153_Architecture.md §1.
TABLE_META: dict[str, dict] = {
    "customers": {
        "source_system": "CRM",
        "tags": ["customer", "pii", "core"],
        "primary_key_columns": ["customer_id"],
        "mandatory_columns": ["customer_id", "email", "phone"],
        "freshness_column": "updated_at",
        "freshness_sla_days": 7,
        "business_description": "Customer master — VN ecom, includes PII (name, email, phone, CMND).",
    },
    "geolocation": {
        "source_system": "PIM",
        "tags": ["geo", "reference"],
        "primary_key_columns": ["id"],
        "mandatory_columns": ["geolocation_zip_code_prefix"],
        "freshness_column": None,
        "freshness_sla_days": None,
        "business_description": "Zip-code → lat/lng/city/state. Reference data, append-only.",
    },
    "sellers": {
        "source_system": "CRM",
        "tags": ["seller", "marketplace", "pii"],
        "primary_key_columns": ["seller_id"],
        "mandatory_columns": ["seller_id", "shop_name"],
        "freshness_column": "updated_at",
        "freshness_sla_days": 30,
        "business_description": "Marketplace sellers — shop name + business contact + MST.",
    },
    "product_categories": {
        "source_system": "PIM",
        "tags": ["catalog", "reference"],
        "primary_key_columns": ["category_id"],
        "mandatory_columns": ["product_category_name"],
        "freshness_column": None,
        "freshness_sla_days": None,
        "business_description": "Product category taxonomy with EN translations.",
    },
    "products": {
        "source_system": "PIM",
        "tags": ["product", "core"],
        "primary_key_columns": ["product_id"],
        "mandatory_columns": ["product_id", "product_category_name", "price"],
        "freshness_column": "updated_at",
        "freshness_sla_days": 30,
        "business_description": "Product master with category, dimensions, price, stock.",
    },
    "orders": {
        "source_system": "OMS",
        "tags": ["order", "core", "transactional"],
        "primary_key_columns": ["order_id"],
        "mandatory_columns": ["order_id", "customer_id", "order_status"],
        "freshness_column": "updated_at",
        "freshness_sla_days": 1,
        "business_description": "Order header — purchase, approval, delivery timestamps + total.",
    },
    "order_items": {
        "source_system": "OMS",
        "tags": ["order", "line-item"],
        "primary_key_columns": ["order_id", "order_item_id"],
        "mandatory_columns": ["order_id", "order_item_id", "product_id"],
        "freshness_column": "shipping_limit_date",
        "freshness_sla_days": 30,
        "business_description": "Line items per order with seller, product, freight cost.",
    },
    "payments": {
        "source_system": "OMS",
        "tags": ["payment", "financial", "pci"],
        "primary_key_columns": ["order_id", "payment_sequential"],
        "mandatory_columns": ["order_id", "payment_sequential", "payment_value"],
        "freshness_column": "paid_at",
        "freshness_sla_days": 1,
        "business_description": "Payments per order — method, installments, masked card_last4.",
    },
    "reviews": {
        "source_system": "OMS",
        "tags": ["review", "voc"],
        "primary_key_columns": ["review_id"],
        "mandatory_columns": ["review_id", "order_id", "review_score"],
        "freshness_column": "review_creation_date",
        "freshness_sla_days": 30,
        "business_description": "Customer reviews — score + optional title/message text.",
    },
}


# ---------------------------------------------------------------------------
# DDL (matches Olist column names + adds VN PII columns where applicable)
# ---------------------------------------------------------------------------


DDL_STATEMENTS: list[str] = [
    """
    CREATE TABLE ecom.customers (
        customer_id                 VARCHAR(50)  PRIMARY KEY,
        customer_unique_id          VARCHAR(50),
        customer_zip_code_prefix    INTEGER,
        customer_city               VARCHAR(100),
        customer_state              VARCHAR(2),
        full_name                   VARCHAR(150),
        email                       VARCHAR(150),
        phone                       VARCHAR(20),
        cmnd                        VARCHAR(20),
        date_of_birth               DATE,
        created_at                  TIMESTAMPTZ NOT NULL,
        updated_at                  TIMESTAMPTZ NOT NULL
    );
    COMMENT ON COLUMN ecom.customers.cmnd IS 'CMND (9 digits) hoặc CCCD (12 digits)';
    COMMENT ON COLUMN ecom.customers.phone IS 'VN format: +84... hoặc 0...';
    """,
    """
    CREATE TABLE ecom.geolocation (
        id                              BIGSERIAL    PRIMARY KEY,
        geolocation_zip_code_prefix     INTEGER      NOT NULL,
        geolocation_lat                 DOUBLE PRECISION,
        geolocation_lng                 DOUBLE PRECISION,
        geolocation_city                VARCHAR(100),
        geolocation_state               VARCHAR(2)
    );
    """,
    """
    CREATE TABLE ecom.sellers (
        seller_id                   VARCHAR(50)  PRIMARY KEY,
        seller_zip_code_prefix      INTEGER,
        seller_city                 VARCHAR(100),
        seller_state                VARCHAR(2),
        shop_name                   VARCHAR(150),
        business_email              VARCHAR(150),
        business_phone              VARCHAR(20),
        business_id                 VARCHAR(20),
        created_at                  TIMESTAMPTZ NOT NULL,
        updated_at                  TIMESTAMPTZ NOT NULL
    );
    COMMENT ON COLUMN ecom.sellers.business_id IS 'VN MST (mã số thuế) — 10 hoặc 13 digits';
    """,
    """
    CREATE TABLE ecom.product_categories (
        category_id                       SERIAL       PRIMARY KEY,
        product_category_name             VARCHAR(100) UNIQUE NOT NULL,
        product_category_name_english     VARCHAR(100)
    );
    """,
    """
    CREATE TABLE ecom.products (
        product_id                  VARCHAR(50)  PRIMARY KEY,
        product_category_name       VARCHAR(100),
        product_name_length         INTEGER,
        product_description_length  INTEGER,
        product_photos_qty          INTEGER,
        product_weight_g            INTEGER,
        product_length_cm           INTEGER,
        product_height_cm           INTEGER,
        product_width_cm            INTEGER,
        price                       NUMERIC(12,2),
        stock                       INTEGER,
        created_at                  TIMESTAMPTZ NOT NULL,
        updated_at                  TIMESTAMPTZ NOT NULL
    );
    """,
    """
    CREATE TABLE ecom.orders (
        order_id                            VARCHAR(50)  PRIMARY KEY,
        customer_id                         VARCHAR(50)  NOT NULL,
        order_status                        VARCHAR(20),
        order_purchase_timestamp            TIMESTAMPTZ,
        order_approved_at                   TIMESTAMPTZ,
        order_delivered_carrier_date        TIMESTAMPTZ,
        order_delivered_customer_date       TIMESTAMPTZ,
        order_estimated_delivery_date       TIMESTAMPTZ,
        total_amount                        NUMERIC(12,2),
        shipping_address                    TEXT,
        updated_at                          TIMESTAMPTZ NOT NULL
    );
    """,
    """
    CREATE TABLE ecom.order_items (
        order_id                VARCHAR(50)  NOT NULL,
        order_item_id           INTEGER      NOT NULL,
        product_id              VARCHAR(50),
        seller_id               VARCHAR(50),
        shipping_limit_date     TIMESTAMPTZ,
        price                   NUMERIC(12,2),
        freight_value           NUMERIC(12,2),
        PRIMARY KEY (order_id, order_item_id)
    );
    """,
    """
    CREATE TABLE ecom.payments (
        order_id                VARCHAR(50)  NOT NULL,
        payment_sequential      INTEGER      NOT NULL,
        payment_type            VARCHAR(20),
        payment_installments    INTEGER,
        payment_value           NUMERIC(12,2),
        card_last4              VARCHAR(4),
        transaction_id          VARCHAR(100),
        paid_at                 TIMESTAMPTZ,
        PRIMARY KEY (order_id, payment_sequential)
    );
    COMMENT ON COLUMN ecom.payments.card_last4 IS 'Last 4 digits — PCI-DSS scope';
    """,
    """
    CREATE TABLE ecom.reviews (
        review_id                   VARCHAR(50)  PRIMARY KEY,
        order_id                    VARCHAR(50)  NOT NULL,
        review_score                INTEGER,
        review_comment_title        TEXT,
        review_comment_message      TEXT,
        review_creation_date        TIMESTAMPTZ,
        review_answer_timestamp     TIMESTAMPTZ
    );
    """,
]


INDEX_STATEMENTS: list[str] = [
    "CREATE INDEX idx_orders_customer_id ON ecom.orders(customer_id);",
    "CREATE INDEX idx_orders_purchase_ts ON ecom.orders(order_purchase_timestamp);",
    "CREATE INDEX idx_orders_updated_at ON ecom.orders(updated_at);",
    "CREATE INDEX idx_items_product_id ON ecom.order_items(product_id);",
    "CREATE INDEX idx_items_seller_id ON ecom.order_items(seller_id);",
    "CREATE INDEX idx_payments_paid_at ON ecom.payments(paid_at);",
    "CREATE INDEX idx_reviews_order_id ON ecom.reviews(order_id);",
    "CREATE INDEX idx_reviews_creation_date ON ecom.reviews(review_creation_date);",
    "CREATE INDEX idx_geo_zip ON ecom.geolocation(geolocation_zip_code_prefix);",
    "CREATE INDEX idx_customers_updated_at ON ecom.customers(updated_at);",
    "CREATE INDEX idx_products_updated_at ON ecom.products(updated_at);",
]


# ---------------------------------------------------------------------------
# Schema reset + DDL
# ---------------------------------------------------------------------------


def reset_schema(engine: Engine) -> None:
    log.info("Dropping + recreating ecom schema")
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS ecom CASCADE"))
        conn.execute(text("CREATE SCHEMA ecom"))


def create_tables(engine: Engine) -> None:
    log.info("Creating %d tables", len(DDL_STATEMENTS))
    with engine.begin() as conn:
        for stmt in DDL_STATEMENTS:
            conn.execute(text(stmt))


def create_indexes(engine: Engine) -> None:
    log.info("Creating indexes")
    with engine.begin() as conn:
        for stmt in INDEX_STATEMENTS:
            conn.execute(text(stmt))


# ---------------------------------------------------------------------------
# Synthetic data generation (fallback when Olist CSVs absent)
# ---------------------------------------------------------------------------


@dataclass
class Volume:
    customers: int
    sellers: int
    products: int
    categories: int
    orders: int
    geolocation: int
    # items per order (mean), derived
    item_factor: float = 1.2
    # reviews per order (probability)
    review_rate: float = 0.7
    # payments per order (mean — most have 1, some have 2)
    payment_factor: float = 1.04


def vol_for(n_orders: int) -> Volume:
    """Scale all volumes proportional to `n_orders` (the dial)."""
    return Volume(
        customers=int(n_orders * 1.0),       # 1 customer ≈ 1 order
        sellers=int(max(50, n_orders * 0.03)),
        products=int(max(500, n_orders * 0.32)),
        categories=70,
        orders=n_orders,
        geolocation=int(n_orders * 1.0),
    )


# ---- VN locale helpers ---------------------------------------------------


VN_FIRST_NAMES = [
    "An", "Bình", "Châu", "Dũng", "Đức", "Giang", "Hà", "Hải", "Hạnh", "Hiếu",
    "Hùng", "Hương", "Khanh", "Khoa", "Lan", "Linh", "Long", "Mai", "Minh",
    "Nam", "Ngân", "Ngọc", "Nhung", "Phong", "Phương", "Quân", "Quỳnh", "Sơn",
    "Thảo", "Thắng", "Thu", "Trang", "Trung", "Tú", "Tuấn", "Vân", "Việt",
    "Yến", "Anh", "Hoàng",
]
VN_MIDDLE_NAMES = ["Văn", "Thị", "Hữu", "Đức", "Minh", "Quốc", "Thành", "Mạnh", "Thu", "Bích"]
VN_SURNAMES = [
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ",
    "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý",
]
VN_CITIES = [
    "Hà Nội", "Hồ Chí Minh", "Đà Nẵng", "Hải Phòng", "Cần Thơ", "Biên Hòa",
    "Nha Trang", "Huế", "Vũng Tàu", "Quy Nhơn", "Buôn Ma Thuột", "Vinh",
    "Long Xuyên", "Thái Nguyên",
]


def vn_full_name(rng: random.Random) -> str:
    return f"{rng.choice(VN_SURNAMES)} {rng.choice(VN_MIDDLE_NAMES)} {rng.choice(VN_FIRST_NAMES)}"


def vn_phone(rng: random.Random) -> str:
    """+84 with random head 3/5/7/8/9 + 8 digits — current MIC spec."""
    head = rng.choice(["3", "5", "7", "8", "9"])
    body = "".join(str(rng.randint(0, 9)) for _ in range(8))
    return f"+849{head}{body}" if rng.random() < 0.5 else f"09{head}{body}"


def vn_cmnd(rng: random.Random) -> str:
    """50/50 chance of CMND (9 digits) vs CCCD (12 digits)."""
    n = 12 if rng.random() < 0.5 else 9
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def vn_mst(rng: random.Random) -> str:
    """MST: 10 digits, sometimes with -3-digit branch suffix."""
    base = "".join(str(rng.randint(0, 9)) for _ in range(10))
    if rng.random() < 0.2:
        suffix = "".join(str(rng.randint(0, 9)) for _ in range(3))
        return f"{base}-{suffix}"
    return base


def vn_email(name: str, rng: random.Random) -> str:
    """Convert "Nguyễn Văn An" → "nguyen.an+12345@example.com" (ASCII-safe)."""
    parts = name.lower().split()
    surname = _strip_diacritics(parts[0])
    first = _strip_diacritics(parts[-1])
    domain = rng.choice(["gmail.com", "yahoo.com", "example.com", "company.vn"])
    suffix = rng.randint(1, 99999)
    return f"{surname}.{first}{suffix}@{domain}"


def _strip_diacritics(s: str) -> str:
    """Transliterate VN → ASCII for email-safe local-parts.

    Uses unicodedata NFKD decomposition + filter combining marks. The `đ`/`Đ`
    don't decompose to a base + mark so we handle them explicitly.
    """
    import unicodedata

    s = s.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(c for c in nfkd if not unicodedata.combining(c) and ord(c) < 128)


def _random_dt(
    rng: random.Random, start: datetime, end: datetime
) -> datetime:
    delta_s = int((end - start).total_seconds())
    return start + timedelta(seconds=rng.randint(0, delta_s))


# ---- Synthetic table builders -------------------------------------------


def synth_customers(rng: random.Random, n: int) -> list[dict]:
    log.info("  synthesizing %d customers", n)
    states = ["HN", "HC", "DN", "HP", "CT", "BD", "BN", "BG", "QN", "TH"]
    out = []
    now = datetime.now(timezone.utc)
    for i in range(n):
        name = vn_full_name(rng)
        created = _random_dt(rng, now - timedelta(days=730), now - timedelta(days=1))
        out.append(
            {
                "customer_id": f"cust_{i:08d}",
                "customer_unique_id": f"cuq_{i:08d}",
                "customer_zip_code_prefix": rng.randint(10000, 99999),
                "customer_city": rng.choice(VN_CITIES),
                "customer_state": rng.choice(states),
                "full_name": name,
                "email": vn_email(name, rng),
                "phone": vn_phone(rng),
                "cmnd": vn_cmnd(rng),
                # 30% null DOB — exercises completeness.attribute
                "date_of_birth": None
                if rng.random() < 0.30
                else (now - timedelta(days=rng.randint(18 * 365, 70 * 365))).date(),
                "created_at": created,
                "updated_at": _random_dt(rng, created, now),
            }
        )
    return out


def synth_sellers(rng: random.Random, n: int) -> list[dict]:
    log.info("  synthesizing %d sellers", n)
    states = ["HN", "HC", "DN", "HP", "CT", "BD"]
    out = []
    now = datetime.now(timezone.utc)
    for i in range(n):
        created = _random_dt(rng, now - timedelta(days=1095), now - timedelta(days=30))
        out.append(
            {
                "seller_id": f"sel_{i:06d}",
                "seller_zip_code_prefix": rng.randint(10000, 99999),
                "seller_city": rng.choice(VN_CITIES),
                "seller_state": rng.choice(states),
                "shop_name": f"Shop {vn_full_name(rng).split()[-1]} #{rng.randint(100, 9999)}",
                "business_email": f"contact{i}@shop{i}.vn",
                "business_phone": vn_phone(rng),
                "business_id": vn_mst(rng),
                "created_at": created,
                "updated_at": _random_dt(rng, created, now),
            }
        )
    return out


CATEGORY_NAMES_VN = [
    ("dien_tu", "electronics"),
    ("thoi_trang_nu", "fashion_women"),
    ("thoi_trang_nam", "fashion_men"),
    ("nha_cua", "home_living"),
    ("me_va_be", "baby_kids"),
    ("the_thao", "sports"),
    ("sach", "books"),
    ("my_pham", "beauty"),
    ("thuc_pham", "groceries"),
    ("oto_xe_may", "automotive"),
]


def synth_categories(_rng: random.Random) -> list[dict]:
    log.info("  synthesizing %d categories", len(CATEGORY_NAMES_VN))
    return [
        {
            "category_id": i + 1,
            "product_category_name": vn,
            "product_category_name_english": en,
        }
        for i, (vn, en) in enumerate(CATEGORY_NAMES_VN)
    ]


def synth_products(rng: random.Random, n: int) -> list[dict]:
    log.info("  synthesizing %d products", n)
    out = []
    now = datetime.now(timezone.utc)
    for i in range(n):
        cat_vn, _ = rng.choice(CATEGORY_NAMES_VN)
        created = _random_dt(rng, now - timedelta(days=900), now - timedelta(days=30))
        out.append(
            {
                "product_id": f"prod_{i:06d}",
                "product_category_name": cat_vn,
                "product_name_length": rng.randint(20, 80),
                "product_description_length": rng.randint(80, 600),
                "product_photos_qty": rng.randint(1, 8),
                "product_weight_g": rng.randint(50, 5000),
                "product_length_cm": rng.randint(5, 80),
                "product_height_cm": rng.randint(5, 60),
                "product_width_cm": rng.randint(5, 60),
                "price": Decimal(rng.randint(10_000, 5_000_000)) / 100,
                "stock": rng.randint(0, 1000),
                "created_at": created,
                "updated_at": _random_dt(rng, created, now),
            }
        )
    return out


def synth_geolocation(rng: random.Random, n: int) -> list[dict]:
    log.info("  synthesizing %d geolocation rows", n)
    states = ["HN", "HC", "DN", "HP", "CT", "BD", "QN", "TH", "NA"]
    out = []
    for _ in range(n):
        out.append(
            {
                "geolocation_zip_code_prefix": rng.randint(10000, 99999),
                "geolocation_lat": round(rng.uniform(8.5, 23.5), 6),  # VN bbox
                "geolocation_lng": round(rng.uniform(102.0, 109.5), 6),
                "geolocation_city": rng.choice(VN_CITIES),
                "geolocation_state": rng.choice(states),
            }
        )
    return out


def synth_orders_and_children(
    rng: random.Random,
    customer_ids: list[str],
    product_ids: list[str],
    seller_ids: list[str],
    n_orders: int,
    factor_items: float,
    review_rate: float,
    payment_factor: float,
):
    log.info("  synthesizing %d orders + items + payments + reviews", n_orders)
    statuses_weighted = [
        ("delivered", 87),
        ("shipped", 5),
        ("processing", 3),
        ("canceled", 3),
        ("invoiced", 2),
    ]
    statuses = []
    for s, w in statuses_weighted:
        statuses.extend([s] * w)

    payment_types_weighted = [
        ("credit_card", 70),
        ("boleto", 19),
        ("voucher", 6),
        ("debit_card", 5),
    ]
    payment_types = []
    for s, w in payment_types_weighted:
        payment_types.extend([s] * w)

    now = datetime.now(timezone.utc)
    # Bias purchase ~ last 730 days; 5% of orders very fresh (last 7 days) so
    # currentness scoring has spread.
    orders, items, payments, reviews = [], [], [], []
    for i in range(n_orders):
        order_id = f"ord_{i:08d}"
        customer = rng.choice(customer_ids)
        status = rng.choice(statuses)
        purchase = (
            _random_dt(rng, now - timedelta(days=7), now)
            if rng.random() < 0.05
            else _random_dt(rng, now - timedelta(days=730), now - timedelta(days=8))
        )
        approved = purchase + timedelta(hours=rng.randint(1, 48))
        delivered_carrier = (
            None if status in ("processing", "canceled") else approved + timedelta(days=rng.randint(1, 5))
        )
        delivered_customer = (
            delivered_carrier + timedelta(days=rng.randint(1, 10))
            if delivered_carrier and status == "delivered"
            else None
        )
        estimated = approved + timedelta(days=rng.randint(7, 21))
        total = Decimal(0)

        # Line items
        n_items = max(1, int(rng.gauss(factor_items, 0.5)))
        for it in range(1, n_items + 1):
            price = Decimal(rng.randint(20_000, 2_500_000)) / 100
            freight = Decimal(rng.randint(1_000, 50_000)) / 100
            total += price + freight
            items.append(
                {
                    "order_id": order_id,
                    "order_item_id": it,
                    "product_id": rng.choice(product_ids),
                    "seller_id": rng.choice(seller_ids),
                    "shipping_limit_date": approved + timedelta(days=rng.randint(2, 10)),
                    "price": price,
                    "freight_value": freight,
                }
            )

        # Payments — usually 1, sometimes 2 (split)
        n_payments = 1 if rng.random() > (payment_factor - 1) else 2
        for seq in range(1, n_payments + 1):
            split = total / n_payments if n_payments > 1 else total
            ptype = rng.choice(payment_types)
            payments.append(
                {
                    "order_id": order_id,
                    "payment_sequential": seq,
                    "payment_type": ptype,
                    "payment_installments": rng.choice([1, 1, 1, 2, 3, 6, 12]),
                    "payment_value": split,
                    "card_last4": "".join(str(rng.randint(0, 9)) for _ in range(4))
                    if ptype in ("credit_card", "debit_card")
                    else None,
                    "transaction_id": f"txn_{order_id}_{seq}",
                    "paid_at": approved + timedelta(minutes=rng.randint(1, 30)),
                }
            )

        # Optional review (only after delivery)
        if status == "delivered" and rng.random() < review_rate:
            score = rng.choices([1, 2, 3, 4, 5], weights=[5, 5, 10, 25, 55])[0]
            review_creation = delivered_customer + timedelta(days=rng.randint(1, 14)) if delivered_customer else estimated
            reviews.append(
                {
                    "review_id": f"rev_{i:08d}",
                    "order_id": order_id,
                    "review_score": score,
                    # Mirror real Olist null rates — most reviews have no text
                    "review_comment_title": (
                        rng.choice(["Tốt", "Tuyệt vời", "Tạm được", "Không hài lòng", "Đúng mô tả"])
                        if rng.random() < 0.3 else None
                    ),
                    "review_comment_message": (
                        rng.choice([
                            "Sản phẩm đúng mô tả, giao hàng nhanh.",
                            "Đóng gói cẩn thận, sẽ ủng hộ shop.",
                            "Chất lượng tạm ổn, giá hợp lý.",
                            "Giao chậm hơn dự kiến nhưng sản phẩm OK.",
                        ])
                        if rng.random() < 0.42 else None
                    ),
                    "review_creation_date": review_creation,
                    "review_answer_timestamp": (
                        review_creation + timedelta(hours=rng.randint(1, 72))
                        if rng.random() < 0.6 else None
                    ),
                }
            )

        # 5% null shipping_address — exercises completeness.attribute
        addr = (
            None if rng.random() < 0.05
            else f"{rng.randint(1, 999)} đường {rng.choice(['Lê Lợi', 'Trần Hưng Đạo', 'Nguyễn Huệ', 'Hai Bà Trưng'])}, {rng.choice(VN_CITIES)}"
        )

        orders.append(
            {
                "order_id": order_id,
                "customer_id": customer,
                "order_status": status,
                "order_purchase_timestamp": purchase,
                "order_approved_at": approved,
                "order_delivered_carrier_date": delivered_carrier,
                "order_delivered_customer_date": delivered_customer,
                "order_estimated_delivery_date": estimated,
                "total_amount": total,
                "shipping_address": addr,
                "updated_at": delivered_customer or delivered_carrier or approved,
            }
        )

    return orders, items, payments, reviews


# ---------------------------------------------------------------------------
# Bulk INSERT helper
# ---------------------------------------------------------------------------


def insert_many(engine: Engine, table: str, rows: Iterable[dict], batch: int = 5000) -> None:
    rows = list(rows)
    if not rows:
        log.info("  %s: 0 rows", table)
        return
    cols = list(rows[0].keys())
    placeholders = ", ".join(f":{c}" for c in cols)
    sql = f"INSERT INTO ecom.{table} ({', '.join(cols)}) VALUES ({placeholders})"
    with engine.begin() as conn:
        for start in range(0, len(rows), batch):
            chunk = rows[start : start + batch]
            conn.execute(text(sql), chunk)
    log.info("  %s: %d rows inserted", table, len(rows))


# ---------------------------------------------------------------------------
# Olist CSV path (when files present)
# ---------------------------------------------------------------------------


def olist_files_present() -> bool:
    expected = [
        "olist_customers_dataset.csv",
        "olist_orders_dataset.csv",
        "olist_order_items_dataset.csv",
        "olist_order_payments_dataset.csv",
        "olist_order_reviews_dataset.csv",
        "olist_products_dataset.csv",
        "olist_sellers_dataset.csv",
        "olist_geolocation_dataset.csv",
        "product_category_name_translation.csv",
    ]
    if not OLIST_DIR.exists():
        return False
    return all((OLIST_DIR / f).exists() for f in expected)


# ---------------------------------------------------------------------------
# VN PII overlay (always applied, on either Olist or synthetic data)
# ---------------------------------------------------------------------------


def overlay_vn_pii(engine: Engine, rng: random.Random) -> None:
    """Replace anonymised customer/seller fields with VN-localised PII so the
    PII recognizers (VN_ID, VN_PHONE, EMAIL) actually fire on these columns.
    Idempotent — overwrites every row."""
    log.info("Applying VN PII overlay (customers + sellers)")

    # Customers
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT customer_id FROM ecom.customers")).all()
        log.info("  customers: %d rows to overlay", len(rows))
        updates = []
        for (cid,) in rows:
            name = vn_full_name(rng)
            updates.append(
                {
                    "id": cid,
                    "name": name,
                    "email": vn_email(name, rng),
                    "phone": vn_phone(rng),
                    "cmnd": vn_cmnd(rng),
                }
            )
        for start in range(0, len(updates), 5000):
            conn.execute(
                text(
                    "UPDATE ecom.customers SET full_name = :name, email = :email, "
                    "phone = :phone, cmnd = :cmnd WHERE customer_id = :id"
                ),
                updates[start : start + 5000],
            )

    # Sellers
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT seller_id FROM ecom.sellers")).all()
        log.info("  sellers: %d rows to overlay", len(rows))
        updates = []
        for (sid,) in rows:
            updates.append(
                {
                    "id": sid,
                    "shop": f"Shop {vn_full_name(rng).split()[-1]} #{rng.randint(100, 9999)}",
                    "phone": vn_phone(rng),
                    "email": f"contact-{sid}@example.vn",
                    "mst": vn_mst(rng),
                }
            )
        for start in range(0, len(updates), 2000):
            conn.execute(
                text(
                    "UPDATE ecom.sellers SET shop_name = :shop, business_phone = :phone, "
                    "business_email = :email, business_id = :mst WHERE seller_id = :id"
                ),
                updates[start : start + 2000],
            )


# ---------------------------------------------------------------------------
# Read-only role provisioning
# ---------------------------------------------------------------------------


READONLY_ROLE = "wh_reader"
# Allow override via env so prod (docker-compose.prod.yml) can rotate the
# wh_reader password without editing this file. Falls back to demo_pw for
# local dev where setup is laissez-faire.
READONLY_PASSWORD = os.environ.get("WH_READER_PASSWORD", "demo_pw")  # noqa: S105


def provision_readonly_role(engine: Engine) -> None:
    log.info("Provisioning %s role (least-privilege)", READONLY_ROLE)
    # Constants are hardcoded above (not user input), so safe to inline. SQLAlchemy
    # can't infer parameter types inside a PL/pgSQL DO block — DO accepts literal
    # SQL only — so the bind-param approach fails with IndeterminateDatatype.
    create_role_sql = f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{READONLY_ROLE}') THEN
                EXECUTE 'CREATE ROLE {READONLY_ROLE} LOGIN PASSWORD ''{READONLY_PASSWORD}''';
            END IF;
        END $$;
    """
    with engine.begin() as conn:
        conn.execute(text(create_role_sql))
        # Grants are idempotent; safe to re-run
        conn.execute(text(f"GRANT CONNECT ON DATABASE warehouse TO {READONLY_ROLE}"))
        conn.execute(text(f"GRANT USAGE ON SCHEMA ecom TO {READONLY_ROLE}"))
        conn.execute(
            text(f"GRANT SELECT ON ALL TABLES IN SCHEMA ecom TO {READONLY_ROLE}")
        )
        # Future tables created here would also be readable by wh_reader
        conn.execute(
            text(
                f"ALTER DEFAULT PRIVILEGES IN SCHEMA ecom "
                f"GRANT SELECT ON TABLES TO {READONLY_ROLE}"
            )
        )


# ---------------------------------------------------------------------------
# Catalog registration
# ---------------------------------------------------------------------------


def cleanup_existing_catalog_rows(catalog_db, table_names: list[str]) -> None:
    """Wipe prior demo dataset rows so we re-register cleanly.

    Need to cover all FK-children of Dataset (sensitivity_classifications +
    readiness_assessments aren't cascade-deleted via the ORM relationship).
    """
    from app.models.readiness import ReadinessAssessment
    from app.models.readiness_v2 import ReadinessAssessmentV2, ReadinessMeasureResult
    from app.models.sensitivity import SensitivityClassification
    from app.models.snapshot import ProfilingSnapshot

    log.info("Cleaning prior demo catalog rows")
    catalog_names = [_catalog_name(t) for t in table_names]
    datasets = (
        catalog_db.query(Dataset).filter(Dataset.name.in_(catalog_names)).all()
    )
    if not datasets:
        return
    ids = [d.id for d in datasets]

    catalog_db.query(LineageEdge).filter(
        (LineageEdge.target_dataset_id.in_(ids))
        | (LineageEdge.source_dataset_id.in_(ids))
    ).delete(synchronize_session=False)

    v2_ids = [
        r.id
        for r in catalog_db.query(ReadinessAssessmentV2.id)
        .filter(ReadinessAssessmentV2.dataset_id.in_(ids))
        .all()
    ]
    if v2_ids:
        catalog_db.query(ReadinessMeasureResult).filter(
            ReadinessMeasureResult.assessment_id.in_(v2_ids)
        ).delete(synchronize_session=False)
    catalog_db.query(ProfilingSnapshot).filter(
        ProfilingSnapshot.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(ReadinessAssessmentV2).filter(
        ReadinessAssessmentV2.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(ReadinessAssessment).filter(
        ReadinessAssessment.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(SensitivityClassification).filter(
        SensitivityClassification.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(DatasetSourceConnection).filter(
        DatasetSourceConnection.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(DatasetColumn).filter(
        DatasetColumn.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(AIJobRun).filter(
        AIJobRun.dataset_id.in_(ids)
    ).delete(synchronize_session=False)
    catalog_db.query(Dataset).filter(Dataset.id.in_(ids)).delete(
        synchronize_session=False
    )
    catalog_db.commit()
    log.info("  removed %d prior datasets", len(datasets))


def _catalog_name(table: str) -> str:
    """Catalog dataset name = ecom_<table>. Stable so re-runs upsert."""
    return f"ecom_{table}"


def register_in_catalog(catalog_db, dsn: str) -> None:
    """Walk TABLE_META, register each as a connection in the catalog DB.

    Uses `connection_service.discover_and_register_dataset` which:
      1. opens a connection to warehouse
      2. discovers schema (real PG types)
      3. upserts Dataset + DatasetColumn rows
      4. inserts dataset_source_connections row pointing at warehouse
      5. registers source_system → dataset lineage
    """
    log.info("Registering %d datasets in catalog", len(TABLE_META))
    for table, meta in TABLE_META.items():
        result = connection_service.discover_and_register_dataset(
            catalog_db,
            connector_type="postgres",
            dsn=dsn,
            source_table=f"ecom.{table}",
            dataset_name=_catalog_name(table),
            description=f"Demo warehouse table ecom.{table}",
            business_description=meta["business_description"],
            source_system=meta["source_system"],
            owner_team="commerce-ops",
            tags=meta["tags"],
            primary_key_columns=meta["primary_key_columns"],
            mandatory_columns=meta["mandatory_columns"],
            freshness_column=meta["freshness_column"],
            freshness_sla_days=meta["freshness_sla_days"],
        )
        log.info(
            "  ✓ %s → dataset_id=%d, %d columns",
            _catalog_name(table),
            result.dataset_id,
            result.columns_created,
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--volume",
        type=int,
        default=50_000,
        help="Number of orders to generate (other tables scale proportionally). Default: 50000",
    )
    parser.add_argument(
        "--skip-register",
        action="store_true",
        help="Only seed warehouse; don't touch catalog DB",
    )
    args = parser.parse_args()

    rng = random.Random(SEED)
    vol = vol_for(args.volume)
    log.info("=" * 60)
    log.info("Seeding warehouse: %d orders → ~%d total rows across 9 tables",
             vol.orders,
             vol.customers + vol.geolocation + vol.sellers + len(CATEGORY_NAMES_VN)
             + vol.products + vol.orders
             + int(vol.orders * vol.item_factor) + int(vol.orders * vol.payment_factor)
             + int(vol.orders * vol.review_rate))
    log.info("=" * 60)

    # ---- Warehouse engine (admin) ---------------------------------------
    log.info("Connecting to warehouse: %s", _redact(settings.WAREHOUSE_URL))
    wh_engine = create_engine(settings.WAREHOUSE_URL, echo=False)
    try:
        with wh_engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as exc:
        log.error("Warehouse not reachable: %s", exc)
        log.error("Did you `docker-compose --profile=warehouse up -d`?")
        return 1

    # ---- DDL --------------------------------------------------------------
    reset_schema(wh_engine)
    create_tables(wh_engine)

    # ---- Data: Olist or synthetic ----------------------------------------
    if olist_files_present():
        log.info("Olist CSVs found — using real data")
        # TODO: implement real-Olist ingest path. Synthetic fallback below
        # is the production path for course/dev. To use real Olist later:
        # use psycopg COPY to load each CSV into the matching table, then
        # apply VN PII overlay below as usual.
        log.warning(
            "Real-Olist ingest path not yet implemented — falling back to "
            "synthetic. This still exercises every readiness measure."
        )

    # Synthetic generation (always — Olist branch above currently no-ops)
    log.info("Generating synthetic data")
    customers = synth_customers(rng, vol.customers)
    sellers = synth_sellers(rng, vol.sellers)
    categories = synth_categories(rng)
    products = synth_products(rng, vol.products)
    geo = synth_geolocation(rng, vol.geolocation)

    customer_ids = [c["customer_id"] for c in customers]
    product_ids = [p["product_id"] for p in products]
    seller_ids = [s["seller_id"] for s in sellers]
    orders, items, payments, reviews = synth_orders_and_children(
        rng,
        customer_ids,
        product_ids,
        seller_ids,
        vol.orders,
        vol.item_factor,
        vol.review_rate,
        vol.payment_factor,
    )

    # ---- Insert (parents first to honour FKs even though we don't enforce) -
    log.info("Inserting data")
    insert_many(wh_engine, "customers", customers)
    insert_many(wh_engine, "geolocation", geo)
    insert_many(wh_engine, "sellers", sellers)
    insert_many(wh_engine, "product_categories", categories)
    insert_many(wh_engine, "products", products)
    insert_many(wh_engine, "orders", orders)
    insert_many(wh_engine, "order_items", items)
    insert_many(wh_engine, "payments", payments)
    insert_many(wh_engine, "reviews", reviews)

    # ---- VN PII overlay (refresh customers + sellers) --------------------
    overlay_vn_pii(wh_engine, rng)

    # ---- Indexes ---------------------------------------------------------
    create_indexes(wh_engine)

    # ---- Read-only role --------------------------------------------------
    provision_readonly_role(wh_engine)
    wh_engine.dispose()

    # ---- Catalog registration --------------------------------------------
    if args.skip_register:
        log.info("--skip-register set; not touching catalog DB")
        return 0

    log.info("Registering connections in catalog (DB: %s)", _redact(settings.DATABASE_URL))
    catalog_db = SessionLocal()
    try:
        # Bootstrap secret store so dsn_ref encryption works
        secret_store._bootstrap_from_settings()

        cleanup_existing_catalog_rows(catalog_db, list(TABLE_META.keys()))

        # Use the read-only DSN as what the catalog stores. This is what
        # connectors actually use later — plus it's least-privilege.
        register_in_catalog(catalog_db, settings.WAREHOUSE_READONLY_URL)
    finally:
        catalog_db.close()

    log.info("=" * 60)
    log.info("Done. Catalog now has 9 ecom_* datasets backed by warehouse.ecom.*")
    log.info(
        "Try it: GET /api/v1/connections (admin token), or open /connections"
    )
    return 0


def _redact(dsn: str) -> str:
    if "://" not in dsn or "@" not in dsn:
        return dsn
    scheme, rest = dsn.split("://", 1)
    creds, host = rest.rsplit("@", 1)
    if ":" in creds:
        u, _ = creds.split(":", 1)
        return f"{scheme}://{u}:***@{host}"
    return dsn


if __name__ == "__main__":
    sys.exit(main())
