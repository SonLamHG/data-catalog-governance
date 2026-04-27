"""Shared pytest fixtures for the test suite."""

from unittest.mock import MagicMock

import pytest


def make_column(name: str, description: str = "", data_type: str = "varchar", nullable: bool = True):
    """Create a mock DatasetColumn."""
    col = MagicMock()
    col.column_name = name
    col.description = description
    col.data_type = data_type
    col.nullable = nullable
    return col


def make_dataset(
    id: int = 1,
    name: str = "test_dataset",
    source_system: str = "WAREHOUSE",
    business_description: str | None = None,
    sensitivity_level: str | None = None,
):
    """Create a mock Dataset."""
    ds = MagicMock()
    ds.id = id
    ds.name = name
    ds.source_system = source_system
    ds.business_description = business_description
    ds.sensitivity_level = sensitivity_level
    ds.columns = []
    return ds


@pytest.fixture
def mock_db():
    """Minimal mock SQLAlchemy Session."""
    db = MagicMock()
    db.add = MagicMock()
    db.flush = MagicMock()
    db.commit = MagicMock()
    db.rollback = MagicMock()
    return db
