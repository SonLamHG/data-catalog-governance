"""Drift detection — pure-stdlib PSI + KL helpers.

Phase 4 deliberately avoids Evidently AI / scipy / numpy as dependencies —
the math is simple enough to implement directly, and our histograms are
small (≤20 bins). Saves ~150MB of transitive deps.
"""
from app.services.readiness.drift.psi import (
    PSI_THRESHOLD_MILD,
    PSI_THRESHOLD_SEVERE,
    PSIResult,
    classify_drift,
    psi_from_buckets,
    psi_from_histograms,
    psi_from_value_counts,
)
from app.services.readiness.drift.snapshot_builder import (
    build_column_stats,
    is_numeric_type,
)

__all__ = [
    "PSIResult",
    "PSI_THRESHOLD_MILD",
    "PSI_THRESHOLD_SEVERE",
    "classify_drift",
    "psi_from_buckets",
    "psi_from_histograms",
    "psi_from_value_counts",
    "build_column_stats",
    "is_numeric_type",
]
