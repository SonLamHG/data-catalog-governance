"""PII detection — regex-based for Phase 3 MVP.

Phase 3 deliberately avoids Microsoft Presidio + spaCy NER models
(~500MB dependency, slow cold start). Regex covers our high-confidence
Vietnamese + universal patterns; precision/recall on this slice is
high enough for catalog-level "this column likely contains PII" decisions.

Phase 5 hardening can layer Presidio on top for English NER + named-
entity overlap (e.g. detecting full names by linguistic context).
"""
from app.services.readiness.pii.recognizer import (
    PII_RECOGNIZERS,
    PIIDetection,
    PIIRecognizer,
    detect_in_text,
    scan_column,
    scan_columns,
)

__all__ = [
    "PII_RECOGNIZERS",
    "PIIDetection",
    "PIIRecognizer",
    "detect_in_text",
    "scan_column",
    "scan_columns",
]
