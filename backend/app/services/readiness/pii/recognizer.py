"""PII recognizers (regex + heuristic).

Each recognizer has:
  - entity_type — short identifier (VN_ID, VN_PHONE, EMAIL, …)
  - pattern — compiled regex
  - column_name_hints — substrings that, if present in the column name,
                        boost confidence (e.g. column "email_address" + 1
                        EMAIL match → high confidence)
  - description — Vietnamese label

Two-stage detection:
  1. Column-name heuristic: if column name matches any of the well-known
     PII names (cmnd, cccd, email, phone, …) → flag column as `likely PII`
     even before scanning data.
  2. Sample scan: take N values from the column, count regex hits.
     If ratio >= MATCH_THRESHOLD → flag as confirmed PII.

Why both: column names alone are imperfect (some `email` columns
contain only "noreply@…"; some `notes` columns contain phone numbers).
Names give us cheap signal; sample confirms.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable

# --- Recognizer definitions -----------------------------------------------


@dataclass(frozen=True)
class PIIRecognizer:
    entity_type: str
    pattern: re.Pattern[str]
    column_name_hints: tuple[str, ...]
    description: str
    compliance_tags: tuple[str, ...] = ()
    # When True, sample-data matches alone are NOT enough to flag — the column
    # name MUST also match. Use for fundamentally ambiguous patterns (e.g. any
    # 4-digit number → CC_LAST4 too noisy without column-name context).
    name_required: bool = False

    def matches(self, text: str) -> int:
        """Return count of non-overlapping matches in `text`."""
        if text is None:
            return 0
        return len(self.pattern.findall(str(text)))


# Vietnamese ID — old CMND (9 digits) + new CCCD (12 digits).
# We require word boundaries to avoid matching arbitrary 9/12-digit ints
# (e.g. order_id). False positives still possible — column-name boost helps.
_VN_ID = PIIRecognizer(
    entity_type="VN_ID",
    pattern=re.compile(r"\b(?:\d{9}|\d{12})\b"),
    column_name_hints=("cmnd", "cccd", "id_card", "national_id", "id_number"),
    description="CMND/CCCD",
    compliance_tags=("pdpd:art2.5", "gdpr:art4"),
)

# Vietnamese phone — leading +84/0, then 9 digits matching mobile prefixes
_VN_PHONE = PIIRecognizer(
    entity_type="VN_PHONE",
    pattern=re.compile(
        r"(?:\+84|0)(?:3[2-9]|5[2689]|7[06-9]|8[1-9]|9[0-9])\d{7}"
    ),
    column_name_hints=("phone", "mobile", "tel", "sdt", "dien_thoai"),
    description="Số điện thoại VN",
    compliance_tags=("pdpd:art2.5", "gdpr:art4"),
)

# Mã số thuế (tax code) — 10 digits or 13 with branch suffix
_VN_TAX = PIIRecognizer(
    entity_type="VN_TAX",
    pattern=re.compile(r"\b\d{10}(?:-\d{3})?\b"),
    column_name_hints=("tax_code", "mst", "ma_so_thue"),
    description="Mã số thuế",
    compliance_tags=("pdpd:art2.5",),
)

# License plate VN — `54A-12345` / `30K1-12345`
_VN_PLATE = PIIRecognizer(
    entity_type="VN_PLATE",
    pattern=re.compile(r"\b\d{2}[A-Z]{1,2}-?\d{3,5}\b"),
    column_name_hints=("license_plate", "bien_so", "vehicle_plate"),
    description="Biển số xe VN",
    compliance_tags=("pdpd:art2.5",),
)

# Email — RFC-ish; conservative.
_EMAIL = PIIRecognizer(
    entity_type="EMAIL",
    pattern=re.compile(
        r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
    ),
    column_name_hints=("email", "mail", "e_mail"),
    description="Email",
    compliance_tags=("pdpd:art2.5", "gdpr:art4"),
)

# IPv4 — useful for tracking-data classification
_IPV4 = PIIRecognizer(
    entity_type="IPV4",
    pattern=re.compile(
        r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}"
        r"(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
    ),
    column_name_hints=("ip", "ip_address", "client_ip", "remote_addr"),
    description="Địa chỉ IP",
    compliance_tags=("gdpr:art4",),
)

# Credit card last-4 (just 4 digits — heuristic; column-name driven).
# Not detected from data alone (too noisy); column-name match alone counts.
_CC_LAST4 = PIIRecognizer(
    entity_type="CC_LAST4",
    pattern=re.compile(r"^\d{4}$"),  # full-string 4 digits
    column_name_hints=("card_last4", "cc_last4", "the_last4"),
    description="Card last 4 digits",
    compliance_tags=("pci_dss:3.4",),
    name_required=True,  # any 4-digit value matches; only flag when column name agrees
)

PII_RECOGNIZERS: tuple[PIIRecognizer, ...] = (
    _VN_ID,
    _VN_PHONE,
    _VN_TAX,
    _VN_PLATE,
    _EMAIL,
    _IPV4,
    _CC_LAST4,
)


# --- Detection ------------------------------------------------------------


@dataclass(frozen=True)
class PIIDetection:
    column_name: str
    detected_types: list[str]
    column_name_match: list[str]   # types where column NAME suggested PII
    sample_match: dict[str, float]  # type → match ratio in sample (0-1)
    sample_size: int


# Ratio of values in sample that must match the regex to count as confirmed.
MATCH_THRESHOLD = 0.30


def detect_in_text(
    text: str,
    recognizers: Iterable[PIIRecognizer] = PII_RECOGNIZERS,
) -> Counter:
    """Count PII matches per entity type in a single text string."""
    counts: Counter = Counter()
    for r in recognizers:
        n = r.matches(text)
        if n:
            counts[r.entity_type] += n
    return counts


def _column_name_hits(column_name: str) -> list[str]:
    """Find recognizers whose hints appear in the column name."""
    name_lower = column_name.lower()
    out = []
    for r in PII_RECOGNIZERS:
        for hint in r.column_name_hints:
            if hint in name_lower:
                out.append(r.entity_type)
                break
    return out


def scan_column(
    column_name: str,
    sample_values: list,
) -> PIIDetection:
    """Run name-heuristic + sample regex check on one column."""
    name_match = _column_name_hits(column_name)

    # Stringify; skip None/empty.
    cleaned = [str(v) for v in sample_values if v is not None and str(v) != ""]
    sample_size = len(cleaned)

    sample_ratio: dict[str, float] = {}
    if sample_size > 0:
        per_recognizer = Counter()
        for v in cleaned:
            for r in PII_RECOGNIZERS:
                # CC_LAST4 matches full-string only; others count any occurrence
                if r.matches(v) > 0:
                    per_recognizer[r.entity_type] += 1
        for et, hit_rows in per_recognizer.items():
            ratio = hit_rows / sample_size
            if ratio >= 0.05:  # very low signal threshold to surface
                sample_ratio[et] = round(ratio, 4)

    # Detected = sample-confirmed (above threshold) OR column-name match.
    # `name_required` recognizers cannot be added by sample alone.
    name_required_set = {r.entity_type for r in PII_RECOGNIZERS if r.name_required}
    detected = set(name_match)
    for et, ratio in sample_ratio.items():
        if et in name_required_set and et not in name_match:
            continue  # sample match doesn't count without name
        if ratio >= MATCH_THRESHOLD:
            detected.add(et)

    return PIIDetection(
        column_name=column_name,
        detected_types=sorted(detected),
        column_name_match=name_match,
        sample_match=sample_ratio,
        sample_size=sample_size,
    )


def scan_columns(
    columns: dict[str, list],
) -> list[PIIDetection]:
    """Scan multiple columns. `columns` maps column_name → list of sample values."""
    return [scan_column(name, vals) for name, vals in columns.items()]
