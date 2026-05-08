"""Phase 8 — auto-fire readiness + classify on register.

Coverage:
  - Both jobs fire when settings allow + no recent results
  - Skip-recent gate: existing v2 assessment within window blocks readiness fire
  - Skip-recent gate: existing classification within window blocks classify fire
  - AUTO_ASSESS_ON_REGISTER=False suppresses readiness only
  - AUTO_CLASSIFY_ON_REGISTER=False suppresses classify only
  - Failure inside enqueue is caught — register flow does NOT raise
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.services.connection_service import _maybe_fire_auto_scoring


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_db_no_recent():
    """DB where the recent-results gate finds nothing."""
    db = MagicMock()
    # Both .filter().first() chains return None → "no recent results"
    db.query.return_value.filter.return_value.first.return_value = None
    db.add = MagicMock()
    db.commit = MagicMock()
    db.refresh = MagicMock()
    return db


def _mock_db_with_recent():
    """DB where every .first() returns a row → recent results exist."""
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = (1,)
    return db


# ---------------------------------------------------------------------------
# Both jobs fire on a fresh register
# ---------------------------------------------------------------------------


def test_both_jobs_fire_when_no_recent(monkeypatch):
    """Default settings + no prior results → readiness + classify both fire."""
    db = _mock_db_no_recent()
    fired: list[tuple[str, dict]] = []

    def _fake_assess(_db, **kwargs):
        fired.append(("assess", kwargs))
        job = MagicMock()
        job.id = 101
        return job

    def _fake_classify(_db, **kwargs):
        fired.append(("classify", kwargs))
        job = MagicMock()
        job.id = 202
        return job

    monkeypatch.setattr(
        "app.workers.tasks.enqueue_assess", _fake_assess
    )
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_classify", _fake_classify
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_ASSESS_ON_REGISTER", True
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_CLASSIFY_ON_REGISTER", True
    )

    a, c = _maybe_fire_auto_scoring(db, dataset_id=99, actor="test")

    assert a == 101
    assert c == 202
    assert {f[0] for f in fired} == {"assess", "classify"}


# ---------------------------------------------------------------------------
# Skip-recent gates
# ---------------------------------------------------------------------------


def test_assess_skipped_when_recent_assessment_exists(monkeypatch):
    db = _mock_db_with_recent()
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_assess",
        lambda *a, **k: pytest.fail("should not fire"),
    )
    # Classify still fires (recent classification = same first()-truthy row;
    # both gates use the same mock so both will be "recent" — for this test
    # we only assert assess didn't fire).
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_classify", lambda *a, **k: MagicMock(id=1)
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_ASSESS_ON_REGISTER", True
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_CLASSIFY_ON_REGISTER", True
    )

    a, _ = _maybe_fire_auto_scoring(db, dataset_id=99, actor="test")
    assert a is None


def test_classify_skipped_when_recent_classification_exists(monkeypatch):
    """Use a more careful db mock: recent assess = no, recent classify = yes."""
    db = MagicMock()
    # Make .first() return None for first call (assess query), then a row for
    # the classify query. We can use side_effect on the .first chain.
    first_calls = [None, (1,)]
    db.query.return_value.filter.return_value.first.side_effect = first_calls

    monkeypatch.setattr(
        "app.workers.tasks.enqueue_assess",
        lambda *a, **k: MagicMock(id=10),
    )
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_classify",
        lambda *a, **k: pytest.fail("should not fire"),
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_ASSESS_ON_REGISTER", True
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_CLASSIFY_ON_REGISTER", True
    )

    a, c = _maybe_fire_auto_scoring(db, dataset_id=99, actor="test")
    assert a == 10
    assert c is None


# ---------------------------------------------------------------------------
# Settings flags suppress
# ---------------------------------------------------------------------------


def test_assess_suppressed_by_settings(monkeypatch):
    db = _mock_db_no_recent()
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_assess",
        lambda *a, **k: pytest.fail("AUTO_ASSESS_ON_REGISTER=False should suppress"),
    )
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_classify",
        lambda *a, **k: MagicMock(id=2),
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_ASSESS_ON_REGISTER", False
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_CLASSIFY_ON_REGISTER", True
    )

    a, c = _maybe_fire_auto_scoring(db, dataset_id=99, actor="test")
    assert a is None
    assert c == 2


def test_classify_suppressed_by_settings(monkeypatch):
    db = _mock_db_no_recent()
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_assess",
        lambda *a, **k: MagicMock(id=1),
    )
    monkeypatch.setattr(
        "app.workers.tasks.enqueue_classify",
        lambda *a, **k: pytest.fail("AUTO_CLASSIFY_ON_REGISTER=False should suppress"),
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_ASSESS_ON_REGISTER", True
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_CLASSIFY_ON_REGISTER", False
    )

    a, c = _maybe_fire_auto_scoring(db, dataset_id=99, actor="test")
    assert a == 1
    assert c is None


# ---------------------------------------------------------------------------
# Enqueue failure must NOT propagate
# ---------------------------------------------------------------------------


def test_enqueue_failure_does_not_raise(monkeypatch):
    """If enqueue_assess raises (eager Celery task crash), register should
    still complete; the function returns None for that job_id."""
    db = _mock_db_no_recent()

    def _crash(*_a, **_kw):
        raise RuntimeError("worker crashed")

    monkeypatch.setattr("app.workers.tasks.enqueue_assess", _crash)
    monkeypatch.setattr("app.workers.tasks.enqueue_classify", _crash)
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_ASSESS_ON_REGISTER", True
    )
    monkeypatch.setattr(
        "app.core.config.settings.AUTO_CLASSIFY_ON_REGISTER", True
    )

    # Should not raise
    a, c = _maybe_fire_auto_scoring(db, dataset_id=99, actor="test")
    assert a is None
    assert c is None
