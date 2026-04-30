"""Build column_stats payload from a SampleResult for snapshot persistence.

Captures (per column):
  - type: numeric | categorical | unknown
  - null_ratio: 0-1
  - distinct_count
  - histogram (numeric): equal-width bins
  - value_counts (categorical): top-K most frequent

Numeric vs categorical decided by SQL data type + content sniffing.
NO raw values are stored — only summary stats.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable


_NUMERIC_TYPE_HINTS = (
    "int", "integer", "smallint", "bigint",
    "numeric", "decimal", "double", "float", "real",
    "money",
)


HISTOGRAM_BINS = 20
TOP_K_CATEGORIES = 30


def is_numeric_type(declared_type: str | None) -> bool:
    if not declared_type:
        return False
    t = declared_type.lower()
    return any(hint in t for hint in _NUMERIC_TYPE_HINTS)


def _try_floats(values: Iterable) -> list[float]:
    out = []
    for v in values:
        if v is None:
            continue
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            pass
    return out


def _build_numeric_stats(values: list) -> dict:
    floats = _try_floats(values)
    if not floats:
        return {"type": "unknown", "null_ratio": 1.0, "distinct_count": 0}

    floats.sort()
    lo, hi = floats[0], floats[-1]
    if lo == hi:
        # Degenerate: all values identical
        return {
            "type": "numeric",
            "null_ratio": 0.0,
            "distinct_count": 1,
            "histogram": {
                "bin_edges": [lo, hi + 1.0],
                "bin_counts": [len(floats)],
            },
            "min": lo,
            "max": hi,
            "mean": lo,
        }

    n_bins = HISTOGRAM_BINS
    width = (hi - lo) / n_bins
    edges = [lo + i * width for i in range(n_bins + 1)]
    counts = [0] * n_bins
    for v in floats:
        idx = int((v - lo) / width)
        if idx >= n_bins:
            idx = n_bins - 1
        counts[idx] += 1

    distinct = len(set(floats))
    mean = sum(floats) / len(floats)
    return {
        "type": "numeric",
        "null_ratio": 0.0,
        "distinct_count": distinct,
        "histogram": {"bin_edges": edges, "bin_counts": counts},
        "min": lo,
        "max": hi,
        "mean": mean,
    }


def _build_categorical_stats(values: list) -> dict:
    cleaned = [str(v) for v in values if v is not None]
    counter = Counter(cleaned)
    top_k = dict(counter.most_common(TOP_K_CATEGORIES))
    return {
        "type": "categorical",
        "null_ratio": 0.0,  # caller folds in null ratio
        "distinct_count": len(counter),
        "value_counts": top_k,
    }


def build_column_stats(
    column_name: str,
    declared_type: str | None,
    values: list,
    null_ratio: float = 0.0,
) -> dict:
    """Build per-column stats. `values` is the non-null sample."""
    if not values:
        return {
            "type": "unknown",
            "null_ratio": null_ratio,
            "distinct_count": 0,
        }

    if is_numeric_type(declared_type):
        stats = _build_numeric_stats(values)
    else:
        stats = _build_categorical_stats(values)

    stats["null_ratio"] = round(null_ratio, 4)
    return stats
