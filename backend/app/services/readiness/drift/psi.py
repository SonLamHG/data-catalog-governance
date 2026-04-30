"""Population Stability Index (PSI) calculator.

PSI = Σ (actual_i - expected_i) × ln(actual_i / expected_i)
where actual/expected are bucket proportions.

Industry conventions:
  - PSI < 0.1   → No significant drift
  - 0.1 ≤ PSI < 0.25 → Mild drift (monitor)
  - PSI ≥ 0.25  → Severe drift (action required)

Implementation details:
  - Add tiny epsilon to zero buckets to avoid log(0).
  - Caller is responsible for matching bin schemas between baseline and current.
  - For categorical: use value_counts (top-K). Categories present in only one
    side are folded into an "_other_" bucket.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


PSI_THRESHOLD_MILD = 0.10
PSI_THRESHOLD_SEVERE = 0.25
_EPSILON = 1e-6  # smoothing for empty buckets


@dataclass(frozen=True)
class PSIResult:
    psi: float
    severity: str  # "none" | "mild" | "severe"
    bucket_count: int


def classify_drift(psi: float) -> str:
    if psi < PSI_THRESHOLD_MILD:
        return "none"
    if psi < PSI_THRESHOLD_SEVERE:
        return "mild"
    return "severe"


def _to_proportions(counts: list[float]) -> list[float]:
    total = sum(counts)
    if total <= 0:
        return [0.0 for _ in counts]
    return [c / total for c in counts]


def psi_from_buckets(
    baseline_counts: list[float],
    current_counts: list[float],
) -> PSIResult:
    """Compute PSI from already-aligned bucket counts."""
    if len(baseline_counts) != len(current_counts):
        raise ValueError(
            f"Bucket count mismatch: baseline={len(baseline_counts)}, current={len(current_counts)}"
        )
    if not baseline_counts:
        return PSIResult(psi=0.0, severity="none", bucket_count=0)

    base_p = _to_proportions(baseline_counts)
    curr_p = _to_proportions(current_counts)

    psi = 0.0
    for b, c in zip(base_p, curr_p):
        b_smooth = max(b, _EPSILON)
        c_smooth = max(c, _EPSILON)
        psi += (c_smooth - b_smooth) * math.log(c_smooth / b_smooth)

    return PSIResult(
        psi=round(psi, 6),
        severity=classify_drift(psi),
        bucket_count=len(baseline_counts),
    )


def psi_from_histograms(
    baseline_hist: dict,
    current_hist: dict,
) -> PSIResult:
    """PSI for two numeric histograms with `bin_edges` and `bin_counts`.

    Re-buckets `current` into baseline's bin edges so they're comparable.
    If current_hist already has the same bin_edges, just compares counts.
    """
    base_edges = baseline_hist.get("bin_edges")
    base_counts = baseline_hist.get("bin_counts")
    if not base_edges or not base_counts:
        return PSIResult(psi=0.0, severity="none", bucket_count=0)

    if (
        current_hist.get("bin_edges") == base_edges
        and current_hist.get("bin_counts") is not None
    ):
        return psi_from_buckets(base_counts, current_hist["bin_counts"])

    # Re-bucket current values into baseline edges. Caller might pass `values`
    # field as a fallback for re-bucketing.
    current_values = current_hist.get("values")
    if current_values is None:
        # Best effort: assume same number of bins, scale counts proportionally
        return psi_from_buckets(base_counts, current_hist.get("bin_counts", []))

    rebucketed = _rebucket(current_values, base_edges)
    return psi_from_buckets(base_counts, rebucketed)


def psi_from_value_counts(
    baseline_counts: dict[str, int],
    current_counts: dict[str, int],
) -> PSIResult:
    """PSI for categorical distributions."""
    keys = sorted(set(baseline_counts) | set(current_counts))
    if not keys:
        return PSIResult(psi=0.0, severity="none", bucket_count=0)
    base = [float(baseline_counts.get(k, 0)) for k in keys]
    curr = [float(current_counts.get(k, 0)) for k in keys]
    return psi_from_buckets(base, curr)


def _rebucket(values: list[float], edges: list[float]) -> list[float]:
    """Bucket `values` into bins defined by `edges` (n+1 edges → n bins)."""
    if len(edges) < 2:
        return []
    n_bins = len(edges) - 1
    counts = [0] * n_bins
    for v in values:
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        # Find bin index: edges[i] <= v < edges[i+1]; last bin includes upper edge
        if f < edges[0]:
            counts[0] += 1
            continue
        if f >= edges[-1]:
            counts[-1] += 1
            continue
        for i in range(n_bins):
            if edges[i] <= f < edges[i + 1]:
                counts[i] += 1
                break
    return [float(c) for c in counts]
