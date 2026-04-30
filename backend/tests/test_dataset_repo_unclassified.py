"""Tests for the 'unclassified' virtual sensitivity filter in dataset_repo.

Uses SQLite in-memory with only the datasets/dataset_tags/owners tables
(no JSONB columns — those live on other models like sensitivity_classifications).

The 'unclassified' value maps to  sensitivity_level IS NULL.
When combined with real labels it becomes  sensitivity_level IN (...) OR IS NULL.
"""

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetTag
from app.models.owner import Owner
from app.repositories import dataset_repo


# ---------------------------------------------------------------------------
# Fixtures — in-memory SQLite, creating only the tables we need
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    # Create only the three tables involved in this test (no JSONB models)
    Owner.__table__.create(eng, checkfirst=True)
    Dataset.__table__.create(eng, checkfirst=True)
    DatasetTag.__table__.create(eng, checkfirst=True)
    return eng


@pytest.fixture
def db(engine):
    with Session(engine) as session:
        yield session
        session.rollback()


@pytest.fixture
def seeded_db(db: Session):
    """Seed 5 datasets: public, confidential, restricted, and 2 unclassified."""
    rows = [
        Dataset(id=1, name="public_metrics", slug="public-metrics", source_system="WH", sensitivity_level="public"),
        Dataset(id=2, name="crm_customers", slug="crm-customers", source_system="CRM", sensitivity_level="confidential"),
        Dataset(id=3, name="payments", slug="payments", source_system="PAY", sensitivity_level="restricted"),
        Dataset(id=4, name="raw_events", slug="raw-events", source_system="KAFKA", sensitivity_level=None),
        Dataset(id=5, name="user_sessions", slug="user-sessions", source_system="WH", sensitivity_level=None),
    ]
    db.add_all(rows)
    db.flush()
    return db


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestUnclassifiedFilter:
    def test_no_filter_returns_all_datasets(self, seeded_db: Session):
        items, total = dataset_repo.get_datasets_paginated(seeded_db)
        assert total == 5

    def test_unclassified_only_returns_null_sensitivity(self, seeded_db: Session):
        items, total = dataset_repo.get_datasets_paginated(
            seeded_db, sensitivities=["unclassified"]
        )
        assert total == 2
        names = {ds.name for ds in items}
        assert names == {"raw_events", "user_sessions"}

    def test_single_classified_filter(self, seeded_db: Session):
        items, total = dataset_repo.get_datasets_paginated(
            seeded_db, sensitivities=["confidential"]
        )
        assert total == 1
        assert items[0].name == "crm_customers"

    def test_multiple_classified_filters(self, seeded_db: Session):
        items, total = dataset_repo.get_datasets_paginated(
            seeded_db, sensitivities=["confidential", "restricted"]
        )
        assert total == 2
        names = {ds.name for ds in items}
        assert names == {"crm_customers", "payments"}

    def test_unclassified_combined_with_classified(self, seeded_db: Session):
        """'unclassified' + 'public' should return null AND public datasets."""
        items, total = dataset_repo.get_datasets_paginated(
            seeded_db, sensitivities=["unclassified", "public"]
        )
        assert total == 3
        names = {ds.name for ds in items}
        assert names == {"public_metrics", "raw_events", "user_sessions"}

    def test_unclassified_combined_with_all_known_levels(self, seeded_db: Session):
        """All 4 known levels + unclassified should return all 5 datasets."""
        items, total = dataset_repo.get_datasets_paginated(
            seeded_db,
            sensitivities=["unclassified", "public", "internal", "confidential", "restricted"],
        )
        assert total == 5

    def test_classified_filter_excludes_nulls(self, seeded_db: Session):
        """Filter by only real labels — must NOT include unclassified datasets."""
        items, total = dataset_repo.get_datasets_paginated(
            seeded_db, sensitivities=["public", "confidential", "restricted"]
        )
        assert total == 3
        for ds in items:
            assert ds.sensitivity_level is not None

    def test_empty_sensitivity_filter_ignored(self, seeded_db: Session):
        """Empty list for sensitivities — no sensitivity filter applied."""
        # The repo only applies the filter when sensitivities is truthy
        items, total = dataset_repo.get_datasets_paginated(seeded_db, sensitivities=[])
        assert total == 5
