"""Celery worker package — Phase 3 of Connector roadmap.

Two execution modes share the same task definitions:
  - dev/test: `CELERY_TASK_ALWAYS_EAGER=True` runs `task.delay()` synchronously
              in-process. No broker needed. Tests work unchanged.
  - prod:     `REDIS_URL` set + `CELERY_TASK_ALWAYS_EAGER=False`. Run
              `celery -A app.workers.celery_app worker --loglevel=info`
              alongside the API.
"""
from app.workers.celery_app import celery_app  # noqa: F401

# Eager-load tasks so they register with celery_app on import.
from app.workers import tasks  # noqa: F401
