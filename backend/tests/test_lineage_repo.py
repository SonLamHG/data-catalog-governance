"""Unit tests for lineage_repo (BFS cycle helper).

Mocks DB queries by stubbing the chained query/filter API.
"""

from unittest.mock import MagicMock

import pytest

from app.repositories import lineage_repo


def _stub_outgoing(graph: dict[int, list[int]]):
    """Build a fake `db.query(...).filter(...).all()` that returns
    `[(target,)]` rows for the source_dataset_id in the filter.

    `graph[source]` is the list of targets reachable in one hop.
    """

    def query(_arg):  # the column expression — we ignore it
        q = MagicMock()

        def filter_(condition):
            # Extract the source_id from the condition's right-hand value.
            # condition is something like LineageEdge.source_dataset_id == X
            source_id = condition.right.value
            r = MagicMock()
            r.all.return_value = [(t,) for t in graph.get(source_id, [])]
            return r

        q.filter = filter_
        return q

    return query


@pytest.fixture
def mock_db():
    return MagicMock()


class TestHasPath:
    def test_returns_true_for_self(self, mock_db: MagicMock):
        assert lineage_repo.has_path(mock_db, from_id=1, to_id=1) is True

    def test_direct_edge(self, mock_db: MagicMock):
        # 1 → 2
        mock_db.query = _stub_outgoing({1: [2]})

        assert lineage_repo.has_path(mock_db, from_id=1, to_id=2) is True

    def test_two_hop(self, mock_db: MagicMock):
        # 1 → 2 → 3
        mock_db.query = _stub_outgoing({1: [2], 2: [3]})

        assert lineage_repo.has_path(mock_db, from_id=1, to_id=3) is True

    def test_no_path(self, mock_db: MagicMock):
        # 1 → 2 ; 3 isolated
        mock_db.query = _stub_outgoing({1: [2]})

        assert lineage_repo.has_path(mock_db, from_id=1, to_id=3) is False

    def test_handles_cycle_in_data_without_infinite_loop(self, mock_db: MagicMock):
        # 1 → 2 → 1 (data already has a cycle — has_path must terminate)
        mock_db.query = _stub_outgoing({1: [2], 2: [1]})

        assert lineage_repo.has_path(mock_db, from_id=1, to_id=99) is False
        # The dataset 1 → 2 → 1 path is bounded by `visited` set.

    def test_max_depth_respected(self, mock_db: MagicMock):
        # Long chain 1 → 2 → 3 → ... → 100. With max_depth=2, we reach 3 but not beyond.
        chain = {i: [i + 1] for i in range(1, 100)}
        mock_db.query = _stub_outgoing(chain)

        # Within depth: 1→2→3 (depth 2 reached). At depth=2 the loop continues from 3.
        assert lineage_repo.has_path(mock_db, from_id=1, to_id=3, max_depth=2) is True
        # Beyond depth: should not reach 5.
        assert lineage_repo.has_path(mock_db, from_id=1, to_id=5, max_depth=2) is False
