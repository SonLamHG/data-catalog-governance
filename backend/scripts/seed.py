"""Seed database with sample data from docs/sample_datasets.csv and docs/sample_columns.csv."""

import csv
import sys
from pathlib import Path

# Add backend/ to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.governance import PolicyViolation
from app.models.owner import Owner
from app.models.policy_rule import PolicyRule
from app.models.sensitivity import SensitivityClassification
from app.models.user import Role, User, user_roles
from app.services import lineage_service, readiness_service

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def slugify(name: str) -> str:
    return name.lower().replace(" ", "-").replace("_", "-")


def seed_roles(db):
    # Phase 2 added dqo + auditor; keep here so a fresh DB without the alembic
    # role-seed migration still gets a complete set.
    names = ["admin", "data_steward", "viewer", "dqo", "auditor"]
    for name in names:
        if not db.query(Role).filter_by(name=name).first():
            db.add(Role(name=name))
    db.flush()
    print(f"  Roles: {names}")


def _ensure_user(db, email: str, full_name: str, role_name: str) -> bool:
    """Create user with role if not exists. Returns True if created."""
    if db.query(User).filter_by(email=email).first():
        return False
    user = User(
        email=email,
        password_hash=hash_password("password123"),
        full_name=full_name,
        is_active=True,
    )
    db.add(user)
    db.flush()
    role = db.query(Role).filter_by(name=role_name).first()
    if role:
        db.execute(user_roles.insert().values(user_id=user.id, role_id=role.id))
    return True


def seed_users(db):
    """Idempotent: only creates users that don't exist. Safe to re-run after
    Phase 2+ role additions."""
    seeded = []
    spec = [
        ("admin@example.com",   "Admin User",            "admin"),
        ("steward@example.com", "Data Steward",          "data_steward"),
        ("dqo@example.com",     "Data Quality Officer",  "dqo"),
        ("auditor@example.com", "Auditor",               "auditor"),
        ("viewer@example.com",  "Viewer",                "viewer"),
    ]
    for email, name, role in spec:
        if _ensure_user(db, email, name, role):
            seeded.append(email)
    if seeded:
        print(f"  Users created: {', '.join(seeded)} (password: password123)")
    else:
        print("  Users: all already exist")


def seed_owners(db, datasets_rows: list[dict]):
    owner_names = sorted(set(row["owner_team"] for row in datasets_rows))
    for name in owner_names:
        if not db.query(Owner).filter_by(name=name).first():
            db.add(Owner(name=name, type="team"))
    db.flush()
    print(f"  Owners: {owner_names}")


def seed_datasets(db, datasets_rows: list[dict], columns_rows: list[dict]):
    columns_by_dataset = {}
    for row in columns_rows:
        columns_by_dataset.setdefault(row["dataset_name"], []).append(row)

    count = 0
    for row in datasets_rows:
        name = row["dataset_name"]
        if db.query(Dataset).filter_by(name=name).first():
            continue

        owner = db.query(Owner).filter_by(name=row["owner_team"]).first()

        dataset = Dataset(
            name=name,
            slug=slugify(name),
            description=row.get("description", ""),
            source_system=row["source_system"],
            owner_id=owner.id if owner else None,
            status="active",
        )
        db.add(dataset)
        db.flush()

        # Tags
        tags_str = row.get("tags", "")
        for tag in tags_str.split("|"):
            tag = tag.strip()
            if tag:
                db.add(DatasetTag(dataset_id=dataset.id, tag=tag))

        # Columns
        for col in columns_by_dataset.get(name, []):
            db.add(
                DatasetColumn(
                    dataset_id=dataset.id,
                    column_name=col["column_name"],
                    data_type=col["data_type"],
                    nullable=col["nullable"].lower() == "true",
                    description=col.get("description", ""),
                )
            )

        count += 1

    db.flush()
    print(f"  Datasets: {count} created")


MOCK_AI_DATA = [
    {
        "name": "crm_customers",
        "business_description": "Bảng hồ sơ khách hàng chứa thông tin liên hệ, ngày đăng ký và cấp độ loyalty. Đây là nguồn dữ liệu chính cho phân khúc khách hàng và cá nhân hóa trải nghiệm mua sắm.",
        "sensitivity": "confidential",
        "confidence": 0.95,
        "explanation": "Dataset chứa nhiều trường PII: email, phone, full_name, date_of_birth, address. Cần bảo vệ theo PDPA.",
        "evidence": ["Cột email chứa địa chỉ email cá nhân", "Cột phone chứa số điện thoại", "Cột date_of_birth là PII nhạy cảm", "Cột address chứa địa chỉ nhà"],
    },
    {
        "name": "oms_payments",
        "business_description": "Bảng giao dịch thanh toán ghi lại toàn bộ thông tin thanh toán cho mỗi đơn hàng, bao gồm phương thức thanh toán, cổng thanh toán và trạng thái xử lý.",
        "sensitivity": "restricted",
        "confidence": 0.92,
        "explanation": "Dataset chứa thông tin thanh toán bao gồm card_last4 và payment gateway. Thuộc phạm vi PCI-DSS.",
        "evidence": ["Cột card_last4 chứa thông tin thẻ thanh toán", "Cột payment_method tiết lộ hành vi tài chính", "Source OMS liên quan trực tiếp đến giao dịch tiền"],
    },
    {
        "name": "inv_warehouses",
        "business_description": "Bảng danh mục kho hàng chứa thông tin vị trí, công suất và trạng thái hoạt động của từng kho. Dùng cho logistics planning và capacity management.",
        "sensitivity": "internal",
        "confidence": 0.88,
        "explanation": "Dataset chứa thông tin nội bộ về hạ tầng kho vận. Không chứa PII nhưng là thông tin business-sensitive.",
        "evidence": ["Thông tin vị trí kho là dữ liệu chiến lược nội bộ", "Capacity data liên quan đến kế hoạch kinh doanh"],
    },
    {
        "name": "crm_campaigns",
        "business_description": "Bảng hiệu suất chiến dịch marketing ghi nhận số liệu gửi, mở, chuyển đổi và chi phí cho từng campaign. Dùng cho phân tích ROI marketing.",
        "sensitivity": "internal",
        "confidence": 0.90,
        "explanation": "Dataset chứa metrics kinh doanh nội bộ về marketing. Không chứa PII trực tiếp.",
        "evidence": ["Budget data là thông tin tài chính nội bộ", "Campaign metrics liên quan đến chiến lược kinh doanh"],
    },
]


def seed_mock_ai_results(db):
    """Seed mock enrichment + classification results for demo datasets."""
    count = 0
    for mock in MOCK_AI_DATA:
        dataset = db.query(Dataset).filter(Dataset.name == mock["name"]).first()
        if not dataset:
            continue

        # Mock enrichment: update business_description
        dataset.business_description = mock["business_description"]

        # Mock classification: create SensitivityClassification record
        existing = (
            db.query(SensitivityClassification)
            .filter(SensitivityClassification.dataset_id == dataset.id)
            .first()
        )
        if not existing:
            db.add(SensitivityClassification(
                dataset_id=dataset.id,
                label=mock["sensitivity"],
                confidence=mock["confidence"],
                explanation=mock["explanation"],
                evidence_json=mock["evidence"],
                model_version="mock-v1",
                prompt_version="mock-v1",
                review_status="pending",
            ))
            dataset.sensitivity_level = mock["sensitivity"]

        count += 1

    db.flush()

    # Re-assess readiness for datasets with AI results (scores will improve)
    for mock in MOCK_AI_DATA:
        dataset = db.query(Dataset).filter(Dataset.name == mock["name"]).first()
        if dataset:
            try:
                readiness_service.assess_readiness(db, dataset.id)
            except Exception:
                pass

    # Seed 1 sample policy violation
    crm = db.query(Dataset).filter(Dataset.name == "crm_customers").first()
    if crm and not db.query(PolicyViolation).filter(PolicyViolation.dataset_id == crm.id).first():
        db.add(PolicyViolation(
            dataset_id=crm.id,
            violation_type="access_without_review",
            severity="high",
            message="Dataset confidential 'crm_customers' chưa được review nhưng đã có 3 lượt truy cập metadata trong tuần qua",
            status="open",
        ))

    db.flush()
    print(f"  Mock AI results: {count} datasets enriched + classified")
    print(f"  Policy violations: 1 seeded")


DERIVED_DATASETS = [
    {
        "name": "orders_enriched",
        "description": "Join of OMS orders + CRM customers with segmentation applied.",
        "source_system": "Warehouse",
        "owner_team": "Analytics",
        "tags": ["derived", "analytics", "join"],
        "sources": [
            ("oms_orders", "derived", 0.9),
            ("crm_customers", "derived", 0.9),
        ],
    },
    {
        "name": "sales_daily",
        "description": "Daily aggregation of orders_enriched by product category and region.",
        "source_system": "Warehouse",
        "owner_team": "Analytics",
        "tags": ["aggregated", "analytics", "daily"],
        "sources": [("orders_enriched", "aggregated", 0.75)],
    },
]


def _seed_derived_dataset_rows(db) -> int:
    """Upsert derived Dataset + DatasetTag rows only. No lineage edges here.

    Kept separate from edge registration so the main loop can process these
    derived datasets through the same import-lineage + readiness pipeline
    as raw datasets. Idempotent.
    """
    created = 0
    for spec in DERIVED_DATASETS:
        if db.query(Dataset).filter_by(name=spec["name"]).first():
            continue
        owner = db.query(Owner).filter_by(name=spec["owner_team"]).first()
        if not owner:
            owner = Owner(name=spec["owner_team"], type="team")
            db.add(owner)
            db.flush()
        dataset = Dataset(
            name=spec["name"],
            slug=slugify(spec["name"]),
            description=spec["description"],
            source_system=spec["source_system"],
            owner_id=owner.id,
            status="active",
        )
        db.add(dataset)
        db.flush()
        for tag in spec["tags"]:
            db.add(DatasetTag(dataset_id=dataset.id, tag=tag))
        created += 1
    return created


def _register_derived_lineage(db) -> int:
    """Register dataset-to-dataset edges between derived datasets and their sources.

    Runs after the main auto-lineage loop so derived datasets already exist
    and have their source_system → dataset import edge registered.
    """
    edges_created = 0
    for spec in DERIVED_DATASETS:
        dataset = db.query(Dataset).filter_by(name=spec["name"]).first()
        if not dataset:
            continue
        for src_name, edge_type, confidence in spec["sources"]:
            src = db.query(Dataset).filter_by(name=src_name).first()
            if not src:
                continue
            try:
                with db.begin_nested():
                    lineage_service.register_lineage(
                        db,
                        source_system=src.source_system,
                        source_dataset_id=src.id,
                        target_dataset_id=dataset.id,
                        edge_type=edge_type,
                        confidence=confidence,
                    )
                edges_created += 1
            except Exception as e:
                print(f"  WARN: failed to register lineage {src_name} → {spec['name']}: {e}")
    return edges_created


def load_csv(filename: str) -> list[dict]:
    path = DOCS_DIR / filename
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    print("Seeding database...")
    db = SessionLocal()
    try:
        datasets_rows = load_csv("sample_datasets.csv")
        columns_rows = load_csv("sample_columns.csv")

        seed_roles(db)
        seed_users(db)
        seed_owners(db, datasets_rows)
        seed_datasets(db, datasets_rows, columns_rows)
        derived_rows = _seed_derived_dataset_rows(db)
        db.flush()
        if derived_rows:
            print(f"  Derived datasets: {derived_rows} created")

        # Auto-lineage + auto-readiness for all datasets (savepoints isolate failures)
        datasets = db.query(Dataset).all()
        lineage_count = 0
        readiness_count = 0
        for ds in datasets:
            try:
                with db.begin_nested():
                    lineage_service.register_import_lineage(
                        db, source_system=ds.source_system, target_dataset_id=ds.id
                    )
                lineage_count += 1
            except Exception as e:
                print(f"  WARN: lineage failed for {ds.name}: {e}")
            try:
                with db.begin_nested():
                    readiness_service.assess_readiness(db, ds.id)
                readiness_count += 1
            except Exception as e:
                print(f"  WARN: readiness failed for {ds.name}: {e}")

        # Dataset-to-dataset edges (multi-layer DAG for lineage viz demo)
        derived_edges = _register_derived_lineage(db)
        db.flush()

        print(f"  Lineage: {lineage_count + derived_edges} edges created")
        print(f"  Readiness: {readiness_count} assessments created")

        # Mock AI results for demo (simulate enrichment + classification for key datasets)
        seed_mock_ai_results(db)

        # Phase 0+ readiness v2 catalog (measures + profiles). Idempotent —
        # uses the same session, so the commit below covers both legacy + v2.
        from scripts.seed_readiness_v2 import run as seed_v2

        v2_counts = seed_v2(db)
        print(
            f"  Readiness v2: measures inserted={v2_counts['measures_inserted']} "
            f"updated={v2_counts['measures_updated']}, "
            f"profiles inserted={v2_counts['profiles_inserted']} "
            f"updated={v2_counts['profiles_updated']}"
        )
        
        # Seed policy rules
        policy_rules = [
            ("missing_owner_for_sensitive", "Missing Owner for Sensitive Data", "high"),
            ("unclassified_sensitivity", "Unclassified Active Dataset", "medium"),
            ("restricted_pending_review", "Restricted Dataset Pending Review", "high"),
            ("stale_metadata", "Stale Metadata (90+ days)", "low"),
            ("missing_lineage_high_readiness", "Missing Lineage for High Readiness", "medium"),
            ("missing_description_for_sensitive", "Missing Description for Sensitive Data", "low"),
        ]
        for name, label, severity in policy_rules:
            if not db.query(PolicyRule).filter_by(name=name).first():
                db.add(PolicyRule(name=name, label=label, enabled=True, severity=severity))
        print(f"  Policy rules: {len(policy_rules)} rules ensured")

        db.commit()
        print("Done!")
    except Exception as e:
        db.rollback()
        print(f"Error: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
