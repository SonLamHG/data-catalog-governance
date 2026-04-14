"""Seed database with sample data from docs/sample_datasets.csv and docs/sample_columns.csv."""

import csv
import sys
from pathlib import Path

# Add backend/ to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.owner import Owner
from app.models.user import Role, User, user_roles

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def slugify(name: str) -> str:
    return name.lower().replace(" ", "-").replace("_", "-")


def seed_roles(db):
    names = ["admin", "data_steward", "viewer"]
    for name in names:
        if not db.query(Role).filter_by(name=name).first():
            db.add(Role(name=name))
    db.flush()
    print(f"  Roles: {names}")


def seed_users(db):
    if db.query(User).filter_by(email="admin@example.com").first():
        print("  Users: already exists")
        return

    admin = User(
        email="admin@example.com",
        password_hash=hash_password("password123"),
        full_name="Admin User",
        is_active=True,
    )
    db.add(admin)
    db.flush()

    admin_role = db.query(Role).filter_by(name="admin").first()
    if admin_role:
        db.execute(user_roles.insert().values(user_id=admin.id, role_id=admin_role.id))

    steward = User(
        email="steward@example.com",
        password_hash=hash_password("password123"),
        full_name="Data Steward",
        is_active=True,
    )
    db.add(steward)
    db.flush()

    steward_role = db.query(Role).filter_by(name="data_steward").first()
    if steward_role:
        db.execute(user_roles.insert().values(user_id=steward.id, role_id=steward_role.id))

    print("  Users: admin@example.com, steward@example.com (password: password123)")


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
