"""Unit tests for lineage_service.

Covers:
  - register_lineage: dedup, cycle reject, default run_id auto-gen, agent set
  - register_import_lineage: OpenLineage Job/Run defaults
  - LineageEdgeType enum coercion
External dependencies (DB, lineage_repo) are mocked.
"""

from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest

from app.schemas.enums import LineageEdgeType
from app.services import lineage_service
from app.services.lineage_service import LineageCycleError, register_import_lineage, register_lineage


@pytest.fixture
def mock_db():
    return MagicMock()


# ---------------------------------------------------------------------------
# register_lineage — happy path & defaults
# ---------------------------------------------------------------------------


class TestRegisterLineage:
    @patch("app.services.lineage_service.lineage_repo")
    def test_creates_edge_with_auto_run_id(self, mock_repo: MagicMock, mock_db: MagicMock):
        mock_repo.has_path.return_value = False
        mock_repo.edge_exists.return_value = False
        created = MagicMock()
        mock_repo.create_edge.return_value = created

        result = register_lineage(
            mock_db,
            source_system="warehouse",
            target_dataset_id=2,
            source_dataset_id=1,
            edge_type=LineageEdgeType.derived,
            created_by_id=42,
        )

        assert result is created
        kwargs = mock_repo.create_edge.call_args.kwargs
        assert kwargs["source_dataset_id"] == 1
        assert kwargs["target_dataset_id"] == 2
        assert kwargs["edge_type"] == "derived"  # enum coerced to value
        assert kwargs["created_by_id"] == 42
        # run_id auto-generated as UUID
        assert isinstance(kwargs["run_id"], UUID)

    @patch("app.services.lineage_service.lineage_repo")
    def test_uses_provided_run_id(self, mock_repo: MagicMock, mock_db: MagicMock):
        mock_repo.has_path.return_value = False
        mock_repo.edge_exists.return_value = False

        provided = UUID("12345678-1234-5678-1234-567812345678")
        register_lineage(
            mock_db,
            source_system="warehouse",
            target_dataset_id=2,
            source_dataset_id=1,
            run_id=provided,
        )

        assert mock_repo.create_edge.call_args.kwargs["run_id"] == provided

    @patch("app.services.lineage_service.lineage_repo")
    def test_accepts_string_edge_type(self, mock_repo: MagicMock, mock_db: MagicMock):
        mock_repo.has_path.return_value = False
        mock_repo.edge_exists.return_value = False

        register_lineage(
            mock_db,
            source_system="warehouse",
            target_dataset_id=2,
            source_dataset_id=1,
            edge_type="aggregated",
        )

        assert mock_repo.create_edge.call_args.kwargs["edge_type"] == "aggregated"


# ---------------------------------------------------------------------------
# register_lineage — dedup
# ---------------------------------------------------------------------------


class TestDedup:
    @patch("app.services.lineage_service.lineage_repo")
    def test_dedup_returns_existing_without_inserting(
        self, mock_repo: MagicMock, mock_db: MagicMock
    ):
        mock_repo.has_path.return_value = False
        mock_repo.edge_exists.return_value = True
        existing = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = existing

        result = register_lineage(
            mock_db,
            source_system="warehouse",
            target_dataset_id=2,
            source_dataset_id=1,
        )

        assert result is existing
        mock_repo.create_edge.assert_not_called()


# ---------------------------------------------------------------------------
# register_lineage — cycle detection
# ---------------------------------------------------------------------------


class TestCycle:
    def test_self_loop_rejected(self, mock_db: MagicMock):
        with pytest.raises(LineageCycleError):
            register_lineage(
                mock_db,
                source_system="warehouse",
                target_dataset_id=5,
                source_dataset_id=5,
            )

    @patch("app.services.lineage_service.lineage_repo")
    def test_cycle_rejected_when_path_exists(
        self, mock_repo: MagicMock, mock_db: MagicMock
    ):
        # If there's a path 2 → 1 already, then adding 1 → 2 closes a cycle.
        mock_repo.has_path.return_value = True

        with pytest.raises(LineageCycleError):
            register_lineage(
                mock_db,
                source_system="warehouse",
                target_dataset_id=2,
                source_dataset_id=1,
            )

        mock_repo.has_path.assert_called_once_with(mock_db, from_id=2, to_id=1)
        mock_repo.create_edge.assert_not_called()

    @patch("app.services.lineage_service.lineage_repo")
    def test_external_source_skips_cycle_check(
        self, mock_repo: MagicMock, mock_db: MagicMock
    ):
        mock_repo.edge_exists.return_value = False
        # No source_dataset_id → external source, cycle check shouldn't run.

        register_lineage(
            mock_db,
            source_system="external://amazon",
            target_dataset_id=2,
            source_dataset_id=None,
        )

        mock_repo.has_path.assert_not_called()


# ---------------------------------------------------------------------------
# register_import_lineage — OpenLineage job/run defaults
# ---------------------------------------------------------------------------


class TestRegisterImportLineage:
    @patch("app.services.lineage_service.lineage_repo")
    def test_sets_openlineage_job_defaults(
        self, mock_repo: MagicMock, mock_db: MagicMock
    ):
        mock_repo.has_path.return_value = False
        mock_repo.edge_exists.return_value = False

        register_import_lineage(
            mock_db,
            source_system="warehouse",
            target_dataset_id=10,
            import_job_id=99,
        )

        kwargs = mock_repo.create_edge.call_args.kwargs
        assert kwargs["job_namespace"] == "ai20k.import"
        assert kwargs["job_name"] == "csv_import"
        assert kwargs["source_dataset_id"] is None
        assert kwargs["facets"]["run"]["parent_job_id"] == 99
        assert kwargs["facets"]["run"]["parent_job_type"] == "import_job"
