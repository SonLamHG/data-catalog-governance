"""Seed metadata + run assessments so ecom datasets span T0-T5 for demo.

Per-dataset tier targets are keyed by slug (stable across envs).
Steps for each dataset with a source connection:
  1. Re-sync `dataset_columns` to match the actual warehouse schema
     (removes phantom columns that drag completeness.attribute to 0).
  2. Backfill column descriptions to a target coverage % per tier target.
  3. Update Dataset metadata: business_description, last_reviewed_at,
     sensitivity_level, owner, tags.
  4. Insert / update DPIA approved when target tier needs PII veto lifted.
  5. Insert lineage edges (count varies by tier target).
  6. Run assess() once → captures snapshot. Promote it as baseline so
     drift measure returns T5 ("only baseline exists").

Datasets WITHOUT a source connection (oms_*, crm_*, inv_*, test_*) are
intentionally left as T0 to demonstrate "uncovered datasets" in the demo.

Usage:
    cd backend
    python -m scripts.seed_demo_diversity
"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.dataset_source import DatasetSourceConnection
from app.models.dpia import DPIAAssessment
from app.models.lineage import LineageEdge
from app.models.owner import Owner
from app.models.snapshot import ProfilingSnapshot
from app.models.user import User
from app.services.connection_service import resolve_connection_dsn
from app.services.readiness import assess_service
from app.services.readiness.connectors import (
    ConnectorError,
    csv_file,  # noqa: F401 — register
    get_connector,
    postgres,  # noqa: F401 — register
)

log = logging.getLogger("seed_demo_diversity")
logging.basicConfig(level=logging.INFO, format="%(message)s")


# -----------------------------------------------------------------------------
# Per-dataset tier targets.
# -----------------------------------------------------------------------------
# `col_docs_pct`: fraction of columns to backfill with description ≥ 10 chars.
# `review_days_ago`: how recent last_reviewed_at is. None = never reviewed.
# `lineage`: number of incoming LineageEdge rows to insert.
# `dpia`: True → insert approved + non-expired DPIA → lifts pii veto.
# `promote_baseline`: True → mark the freshly-captured snapshot as baseline
#                            → drift measure returns T5 (clean baseline).
# `sensitivity`: classification value.
# `tags`: list of tag strings (count drives findable.indexed score).
TARGETS: list[dict] = [
    {
        "slug": "ecom-orders",
        "target": "T5",
        "tags": ["sales", "orders", "ecom", "postgres", "fact"],
        "review_days_ago": 1,
        "lineage": 3,
        "dpia": True,
        "promote_baseline": True,
        "sensitivity": "internal",
        "col_docs_pct": 1.0,
        "biz_desc": (
            "Bảng đơn hàng e-commerce — mỗi dòng là 1 đơn từ lúc đặt đến khi giao "
            "tới tay khách. Dùng làm fact cho dashboard doanh thu, tỉ lệ huỷ, "
            "SLA giao hàng và mô hình dự báo nhu cầu."
        ),
    },
    {
        "slug": "ecom-order-items",
        "target": "T4",
        "tags": ["sales", "line-items", "ecom", "postgres"],
        "review_days_ago": 20,
        "lineage": 2,
        "dpia": True,
        "promote_baseline": True,
        "sensitivity": "internal",
        "col_docs_pct": 0.85,
        "biz_desc": (
            "Chi tiết từng mặt hàng trong một đơn (1 đơn có N dòng). Khoá kép "
            "(order_id, order_item_id). Là grain mịn nhất cho phân tích sản phẩm."
        ),
    },
    {
        "slug": "ecom-payments",
        "target": "T3",
        "tags": ["payments", "ecom", "sensitive", "finance"],
        "review_days_ago": 15,
        "lineage": 2,
        "dpia": True,
        "promote_baseline": True,
        "sensitivity": "confidential",
        "col_docs_pct": 0.90,
        "biz_desc": (
            "Bản ghi thanh toán theo từng đơn. Một đơn có thể có nhiều "
            "payment_sequential khi khách chia nhỏ thanh toán."
        ),
    },
    {
        "slug": "ecom-customers",
        "target": "T3",
        "tags": ["customers", "pii", "ecom", "master-data"],
        "review_days_ago": 20,
        "lineage": 2,
        "dpia": True,
        "promote_baseline": True,
        "sensitivity": "confidential",
        "col_docs_pct": 0.85,
        "biz_desc": (
            "Master data khách hàng. Có chứa PII (email, số điện thoại, CMND/CCCD) "
            "— cần DPIA approved trước khi dùng cho AI. Là dim quan trọng nhất."
        ),
    },
    {
        "slug": "ecom-products",
        "target": "T2",
        "tags": ["products", "ecom", "catalog"],
        "review_days_ago": 90,
        "lineage": 1,
        "dpia": True,
        "promote_baseline": True,
        "sensitivity": "public",
        "col_docs_pct": 0.65,
        "biz_desc": (
            "Catalog sản phẩm — id, danh mục, kích thước, trọng lượng. "
            "Không chứa thông tin nhạy cảm. Dùng cho recommendation engine."
        ),
    },
    {
        "slug": "ecom-geolocation",
        "target": "T1",
        "tags": ["geo", "reference"],
        "review_days_ago": 300,
        "lineage": 1,
        "dpia": True,
        "promote_baseline": True,
        "sensitivity": "public",
        "col_docs_pct": 0.40,
        "biz_desc": (
            "Reference table ZIP → tọa độ. Dùng cho phân tích phân phối địa lý "
            "đơn hàng và tính khoảng cách giao hàng."
        ),
    },
    # Intentionally T0 — PII without DPIA → veto fires.
    {
        "slug": "ecom-reviews",
        "target": "T0",
        "tags": [],
        "review_days_ago": None,
        "lineage": 0,
        "dpia": False,
        "promote_baseline": False,
        "sensitivity": None,
        "col_docs_pct": 0.0,
        "biz_desc": None,
    },
    {
        "slug": "ecom-sellers",
        "target": "T0",
        "tags": [],
        "review_days_ago": None,
        "lineage": 0,
        "dpia": False,
        "promote_baseline": False,
        "sensitivity": None,
        "col_docs_pct": 0.0,
        "biz_desc": None,
    },
    {
        "slug": "ecom-product-categories",
        "target": "T0",
        "tags": [],
        "review_days_ago": None,
        "lineage": 0,
        "dpia": False,
        "promote_baseline": False,
        "sensitivity": None,
        "col_docs_pct": 0.0,
        "biz_desc": None,
    },
]


# -----------------------------------------------------------------------------
# Column description templates by name pattern.
# -----------------------------------------------------------------------------
# Realistic Vietnamese descriptions ≥ 10 chars per column-name hint. Falls back
# to a generic stub if nothing matches.
DESC_BY_HINT: list[tuple[str, str]] = [
    ("order_id", "Mã định danh đơn hàng — khoá chính"),
    ("customer_id", "Mã khách hàng tham chiếu sang ecom_customers"),
    ("seller_id", "Mã người bán tham chiếu sang ecom_sellers"),
    ("product_id", "Mã sản phẩm tham chiếu sang ecom_products"),
    ("review_id", "Mã định danh đánh giá của khách hàng"),
    ("payment_sequential", "Số thứ tự thanh toán trong một đơn (>=1)"),
    ("payment_type", "Phương thức thanh toán (credit_card, boleto, voucher,...)"),
    ("payment_value", "Số tiền thanh toán tính theo VND"),
    ("payment_installments", "Số kỳ trả góp"),
    ("order_status", "Trạng thái đơn (delivered, shipped, canceled,...)"),
    ("order_purchase_timestamp", "Thời điểm khách đặt đơn (UTC)"),
    ("order_approved_at", "Thời điểm payment được approve"),
    ("order_delivered_carrier_date", "Thời điểm shipper nhận hàng từ seller"),
    ("order_delivered_customer_date", "Thời điểm khách nhận hàng"),
    ("order_estimated_delivery_date", "ETA giao hàng tại thời điểm tạo đơn"),
    ("order_item_id", "Số thứ tự dòng trong đơn (1..N)"),
    ("shipping_limit_date", "Hạn cuối seller phải giao hàng cho shipper"),
    ("price", "Đơn giá theo currency của marketplace"),
    ("freight_value", "Phí vận chuyển dòng hàng"),
    ("customer_unique_id", "ID khách hàng nhất quán xuyên đơn (anti-spam)"),
    ("customer_zip_code_prefix", "5 số đầu mã ZIP của khách"),
    ("customer_city", "Tên thành phố khách giao tới"),
    ("customer_state", "Mã tỉnh / bang khách giao tới"),
    ("seller_zip_code_prefix", "5 số đầu mã ZIP địa chỉ seller"),
    ("seller_city", "Thành phố seller"),
    ("seller_state", "Tỉnh / bang seller"),
    ("product_category_name", "Danh mục sản phẩm (Portuguese theo nguồn Olist)"),
    ("product_name_length", "Số ký tự trong tên sản phẩm"),
    ("product_description_length", "Số ký tự trong mô tả sản phẩm"),
    ("product_photos_qty", "Số ảnh sản phẩm đính kèm"),
    ("product_weight_g", "Khối lượng sản phẩm (gram)"),
    ("product_length_cm", "Chiều dài (cm)"),
    ("product_height_cm", "Chiều cao (cm)"),
    ("product_width_cm", "Chiều rộng (cm)"),
    ("review_score", "Điểm đánh giá 1-5"),
    ("review_comment_title", "Tiêu đề bình luận (text tự do)"),
    ("review_comment_message", "Nội dung bình luận (text tự do, có thể chứa PII)"),
    ("review_creation_date", "Thời điểm khách viết review"),
    ("review_answer_timestamp", "Thời điểm seller trả lời review"),
    ("geolocation_zip_code_prefix", "5 số đầu mã ZIP địa lý"),
    ("geolocation_lat", "Vĩ độ (WGS84)"),
    ("geolocation_lng", "Kinh độ (WGS84)"),
    ("geolocation_city", "Thành phố"),
    ("geolocation_state", "Tỉnh / bang"),
    ("category_english", "Bản dịch tiếng Anh tên danh mục"),
]


def _desc_for(col_name: str) -> str:
    name_lower = col_name.lower()
    for hint, desc in DESC_BY_HINT:
        if hint in name_lower:
            return desc
    # Generic fallback ≥ 10 chars
    return f"Cột {col_name} — thuộc tính của bản ghi"


# -----------------------------------------------------------------------------
# Seeding primitives
# -----------------------------------------------------------------------------


def _ensure_freshness_column(dataset: Dataset, source: DatasetSourceConnection) -> str | None:
    """Pick the first timestamp column for freshness if source has none declared."""
    if source.freshness_column:
        return source.freshness_column
    for col in dataset.columns or []:
        t = (col.data_type or "").lower()
        if "timestamp" in t or "date" in t:
            source.freshness_column = col.column_name
            source.freshness_sla_days = source.freshness_sla_days or 30
            return col.column_name
    return None


def _sync_schema(db: Session, dataset: Dataset, source: DatasetSourceConnection) -> int:
    """Re-discover schema from the warehouse and align `dataset_columns`.

    Removes phantom columns (declared in catalog but not in source) and adds
    missing ones. Returns the number of dataset_columns after sync.
    """
    try:
        connector = get_connector(source.connector_type, resolve_connection_dsn(source))
    except (ConnectorError, Exception) as exc:  # noqa: BLE001
        log.warning("  [skip-sync] %s: connector unavailable: %s", dataset.slug, exc)
        return len(dataset.columns or [])

    try:
        discovered = connector.discover_schema(source.source_table)
    finally:
        try:
            connector.close()
        except Exception:  # noqa: BLE001
            pass

    if not discovered:
        log.warning("  [skip-sync] %s: discover returned no columns", dataset.slug)
        return len(dataset.columns or [])

    real_names = {d.name for d in discovered}
    existing = {c.column_name: c for c in dataset.columns or []}

    # Drop phantom columns that the source no longer has.
    for name, col in list(existing.items()):
        if name not in real_names:
            db.delete(col)

    # Upsert from discovered.
    for d in discovered:
        col = existing.get(d.name)
        if col is None:
            db.add(
                DatasetColumn(
                    dataset_id=dataset.id,
                    column_name=d.name,
                    data_type=d.data_type,
                    nullable=d.nullable,
                )
            )
        else:
            col.data_type = d.data_type
            col.nullable = d.nullable

    db.flush()
    db.refresh(dataset)
    return len(dataset.columns or [])


def _backfill_descriptions(db: Session, dataset: Dataset, coverage: float) -> int:
    """Set description ≥ 10 chars on the first `coverage`% of columns."""
    cols = list(dataset.columns or [])
    if not cols:
        return 0
    n_to_doc = max(0, int(round(len(cols) * coverage)))
    documented = 0
    for i, col in enumerate(cols):
        if i < n_to_doc:
            col.description = _desc_for(col.column_name)
            documented += 1
        else:
            col.description = None
    db.flush()
    return documented


def _reset_tags(db: Session, dataset: Dataset, tags: list[str]) -> None:
    db.query(DatasetTag).filter(DatasetTag.dataset_id == dataset.id).delete()
    for t in tags:
        db.add(DatasetTag(dataset_id=dataset.id, tag=t))
    db.flush()


def _upsert_dpia(db: Session, dataset: Dataset, approver: User | None) -> None:
    """Insert or update an approved DPIA valid for 1 year."""
    now = datetime.now(timezone.utc)
    existing = (
        db.query(DPIAAssessment)
        .filter_by(dataset_id=dataset.id, status="approved")
        .order_by(DPIAAssessment.approved_at.desc())
        .first()
    )
    if existing:
        existing.expires_at = now + timedelta(days=365)
        existing.approved_at = existing.approved_at or now
        return
    db.add(
        DPIAAssessment(
            dataset_id=dataset.id,
            purpose=(
                f"Sử dụng {dataset.name} cho phân tích nội bộ và đào tạo mô hình ML. "
                "Đã rà soát PII và áp dụng masking phù hợp ở downstream."
            ),
            legal_basis="legitimate_interest",
            data_subjects=["customers"],
            data_categories=["transactional", "behavioral"],
            risks="Rò rỉ PII (email, phone, CMND/CCCD) nếu không masking.",
            mitigations="Mask PII trước khi training. RBAC enforced ở source.",
            retention_days=365,
            status="approved",
            submitted_by=approver.id if approver else None,
            submitted_at=now,
            approved_by=approver.id if approver else None,
            approved_at=now,
            expires_at=now + timedelta(days=365),
        )
    )
    db.flush()


def _reset_lineage(db: Session, dataset: Dataset, edge_count: int, all_ecom: list[Dataset]) -> None:
    """Replace incoming lineage edges. Sources picked from other ecom datasets."""
    db.query(LineageEdge).filter(LineageEdge.target_dataset_id == dataset.id).delete()
    if edge_count <= 0:
        return
    candidates = [d for d in all_ecom if d.id != dataset.id]
    for i, src in enumerate(candidates[:edge_count]):
        db.add(
            LineageEdge(
                source_dataset_id=src.id,
                source_system=src.source_system or "warehouse",
                target_dataset_id=dataset.id,
                edge_type="derived",
                confidence=0.95,
                job_namespace="ecom.etl",
                job_name=f"build_{dataset.slug}",
                transformation_sql=f"-- {dataset.slug} derived from {src.slug}",
                facets={},
            )
        )
    db.flush()


def _promote_latest_snapshot(db: Session, dataset_id: int, approver: User | None) -> None:
    snap = (
        db.query(ProfilingSnapshot)
        .filter_by(dataset_id=dataset_id)
        .order_by(ProfilingSnapshot.captured_at.desc())
        .first()
    )
    if snap is None:
        return
    snap.is_baseline = True
    snap.baseline_promoted_by = approver.id if approver else None
    snap.baseline_promoted_at = datetime.now(timezone.utc)
    snap.baseline_promote_reason = "Demo seed: clean baseline for drift comparison"
    db.flush()


def _ensure_owner(db: Session, dataset: Dataset) -> None:
    if dataset.owner_id:
        return
    owner = db.query(Owner).first()
    if owner is None:
        owner = Owner(name="Data Platform", type="team")
        db.add(owner)
        db.flush()
    dataset.owner_id = owner.id


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------


def main() -> None:
    db: Session = SessionLocal()
    try:
        approver = db.query(User).filter(User.email.like("%admin%")).first() or db.query(User).first()
        # All ecom_* datasets — used as lineage sources.
        all_ecom = (
            db.execute(select(Dataset).where(Dataset.slug.like("ecom-%")))
            .scalars()
            .all()
        )
        by_slug = {d.slug: d for d in all_ecom}

        for cfg in TARGETS:
            slug = cfg["slug"]
            ds = by_slug.get(slug)
            if ds is None:
                log.warning("[skip] %s not found in catalog", slug)
                continue

            log.info("==== %s → %s ====", slug, cfg["target"])

            source = (
                db.query(DatasetSourceConnection)
                .filter_by(dataset_id=ds.id, active=True)
                .one_or_none()
            )
            if source is None:
                log.warning("  no source connection; computed measures will stay T0")
            else:
                ncols = _sync_schema(db, ds, source)
                log.info("  schema synced (%d columns)", ncols)
                fc = _ensure_freshness_column(ds, source)
                if fc:
                    log.info("  freshness_column = %s", fc)

            n_docs = _backfill_descriptions(db, ds, cfg["col_docs_pct"])
            log.info("  column descriptions: %d", n_docs)

            _reset_tags(db, ds, cfg["tags"])
            log.info("  tags: %s", cfg["tags"] or "(none)")

            if cfg["biz_desc"]:
                ds.business_description = cfg["biz_desc"]
            else:
                ds.business_description = None

            if cfg["sensitivity"]:
                ds.sensitivity_level = cfg["sensitivity"]

            _ensure_owner(db, ds)

            if cfg["review_days_ago"] is not None:
                ds.last_reviewed_at = datetime.now(timezone.utc) - timedelta(
                    days=cfg["review_days_ago"]
                )
            else:
                ds.last_reviewed_at = None

            # Catalog-side freshness fallback (used when source has no timestamp col).
            ds.last_scanned_at = datetime.now(timezone.utc) - timedelta(days=2)

            if cfg["dpia"]:
                _upsert_dpia(db, ds, approver)
                log.info("  DPIA approved (expires +365d)")

            _reset_lineage(db, ds, cfg["lineage"], all_ecom)
            log.info("  lineage edges: %d", cfg["lineage"])

            db.commit()

            # Run assess so ML measures + snapshot get a fresh capture.
            if source is not None:
                try:
                    assessment = assess_service.assess(
                        db, dataset_id=ds.id, computed_by=f"seed_demo_diversity:{slug}"
                    )
                    db.commit()
                    log.info(
                        "  assess() #1 → tier=%s score=%.1f veto=%s",
                        assessment.tier,
                        float(assessment.score),
                        assessment.veto_failed or "—",
                    )
                except Exception as exc:  # noqa: BLE001
                    log.exception("  assess failed: %s", exc)
                    db.rollback()

                # For datasets that should have a clean ML baseline: mark the
                # snapshot just captured as baseline, then re-assess so the
                # drift/reproducibility measures pick it up.
                if cfg["promote_baseline"]:
                    _promote_latest_snapshot(db, ds.id, approver)
                    db.commit()
                    log.info("  baseline promoted")
                    try:
                        a2 = assess_service.assess(
                            db, dataset_id=ds.id, computed_by=f"seed_demo_diversity:{slug}:rerun"
                        )
                        db.commit()
                        log.info(
                            "  assess() #2 → tier=%s score=%.1f veto=%s",
                            a2.tier,
                            float(a2.score),
                            a2.veto_failed or "—",
                        )
                    except Exception as exc:  # noqa: BLE001
                        log.exception("  re-assess failed: %s", exc)
                        db.rollback()

        log.info("\nDONE. Run again to refresh assessments.")
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
