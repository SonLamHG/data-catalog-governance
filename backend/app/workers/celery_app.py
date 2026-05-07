"""Celery app singleton.

Default config picks `memory://` broker + result backend so dev / test work
without Redis. When `REDIS_URL` is set in env, both broker and result backend
switch to that single Redis. `CELERY_TASK_ALWAYS_EAGER=True` (the default)
runs tasks synchronously in the calling thread — perfect for tests and for
keeping the dev loop free of an extra container.

Switching to async in prod is two env-vars:
  REDIS_URL=redis://redis:6379/0
  CELERY_TASK_ALWAYS_EAGER=False
"""
from __future__ import annotations

from celery import Celery

from app.core.config import settings


def _broker_url() -> str:
    return settings.REDIS_URL or "memory://"


def _result_backend() -> str:
    if settings.REDIS_URL:
        return settings.REDIS_URL
    # Celery requires a backend string; cache+memory is per-process and dies
    # with the worker, but eager-mode doesn't need persistence.
    return "cache+memory://"


celery_app = Celery(
    "ai20k",
    broker=_broker_url(),
    backend=_result_backend(),
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    # Eager-mode propagates exceptions instead of swallowing them in a
    # `Failed` result — matches sync semantics so tests can `pytest.raises`.
    task_eager_propagates=True,
    # Limit task time so a stuck profile query doesn't hang the worker.
    task_soft_time_limit=300,   # 5 min — graceful SIGTERM
    task_time_limit=360,        # 6 min — hard kill
    # Don't acknowledge until task body finishes — prevents losing a job if
    # worker crashes mid-run.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
