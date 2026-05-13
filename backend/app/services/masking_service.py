"""Data masking — column-aware redaction for preview & download.

PII type is inferred from the column name (cheap, no DB lookup). Each
type has a transform that preserves *shape* so users can still tell what
the column looks like, while removing the identifying signal.

Masking is applied based on (user_role, dataset_sensitivity, column_pii_type):

  - admin role: never masks. Admins already passed `check_dataset_access`
    and are accountable via audit log.
  - any other role: PII columns are masked regardless of dataset sensitivity.
    Rationale: dataset-level "internal" only means "any authenticated user
    can browse the catalog entry" — it does not authorise seeing raw PII
    inside the rows. Mask conservatively.

Detection is intentionally heuristic-only (no LLM, no regex over values).
For higher precision, wire the column-level enrichment that already exists
in `DatasetColumn.description` into the detector later.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable


class PIIType(str, Enum):
    EMAIL = "email"
    PHONE = "phone"
    NAME = "name"
    ID_NUMBER = "id_number"      # SSN, CCCD, passport, national ID
    CREDIT_CARD = "credit_card"
    DATE_OF_BIRTH = "date_of_birth"
    ADDRESS = "address"
    SECRET = "secret"            # passwords, tokens, API keys
    NONE = "none"


# Column-name patterns → PII type. Patterns are matched against the
# *normalized* column name (lowercased, camelCase-split, `_`/`-` → space),
# so the separator placeholder here is `\s?` not `[_-]?`. Order matters
# — more specific patterns must come first.
_NAME_PATTERNS: list[tuple[re.Pattern, PIIType]] = [
    (re.compile(r"\b(password|passwd|pwd|secret|api\s?key|access\s?token|auth\s?token|private\s?key)\b"), PIIType.SECRET),
    (re.compile(r"\b(credit\s?card|card\s?number|cc\s?num|cardnum|pan)\b"), PIIType.CREDIT_CARD),
    (re.compile(r"\b(ssn|cccd|cmnd|passport|national\s?id|tax\s?id|nric|aadhaar|id\s?number|gov\s?id|citizen\s?id)\b"), PIIType.ID_NUMBER),
    (re.compile(r"\b(email|e\s?mail|mail\s?address)\b"), PIIType.EMAIL),
    (re.compile(r"\b(phone|mobile|tel(ephone)?|cellphone|msisdn|contact\s?number)\b"), PIIType.PHONE),
    (re.compile(r"\b(dob|date\s?of\s?birth|birth\s?date|birthday)\b"), PIIType.DATE_OF_BIRTH),
    (re.compile(r"\b(address|street|home\s?addr|mailing\s?addr|residence)\b"), PIIType.ADDRESS),
    (re.compile(r"\b(full\s?name|first\s?name|last\s?name|given\s?name|family\s?name|surname|customer\s?name|user\s?name|display\s?name)\b"), PIIType.NAME),
]

# Roles that always see raw data. Keep narrow — adding `data_steward` here
# would silently un-mask half the org, so don't expand without product sign-off.
UNMASKED_ROLES = {"admin"}

REDACTED = "[REDACTED]"


@dataclass(frozen=True)
class ColumnMaskPolicy:
    column_name: str
    pii_type: PIIType
    masked: bool


def _normalize_column_name(column_name: str) -> str:
    """Lower-case + split camelCase + treat `_`/`-` as word separators.

    Needed because Python's \\b boundary treats underscore as a word
    character, so `\\bemail\\b` would NOT match "user_email" without
    this normalisation. Same problem with "EmailAddress".
    """
    s = re.sub(r"(?<!^)([A-Z])", r" \1", column_name)
    s = s.lower().replace("_", " ").replace("-", " ")
    return s


def detect_pii_type(column_name: str) -> PIIType:
    """Infer PII type from column name. Returns NONE if no pattern matches."""
    norm = _normalize_column_name(column_name).strip()
    for pattern, pii in _NAME_PATTERNS:
        if pattern.search(norm):
            return pii
    return PIIType.NONE


def build_policy(
    column_names: Iterable[str],
    user_roles: Iterable[str],
) -> dict[str, ColumnMaskPolicy]:
    """Per-column decision: which columns get masked for this user.

    Returned dict is keyed by column name (case-preserved) for O(1) lookup
    while transforming rows.
    """
    role_set = set(user_roles)
    bypass = bool(role_set & UNMASKED_ROLES)

    out: dict[str, ColumnMaskPolicy] = {}
    for col in column_names:
        pii = detect_pii_type(col)
        masked = (pii != PIIType.NONE) and not bypass
        out[col] = ColumnMaskPolicy(column_name=col, pii_type=pii, masked=masked)
    return out


# --- value transforms ----------------------------------------------------


def _mask_email(v: str) -> str:
    if "@" not in v:
        return REDACTED
    local, _, domain = v.partition("@")
    if not local:
        return f"***@{domain}"
    return f"{local[0]}***@{domain}"


def _mask_phone(v: str) -> str:
    digits = re.sub(r"\D", "", v)
    if len(digits) < 4:
        return REDACTED
    return f"***-***-{digits[-4:]}"


def _mask_name(v: str) -> str:
    s = v.strip()
    if not s:
        return REDACTED
    # Mask each whitespace-separated token: "Nguyen Van A" → "N*** V*** A***"
    parts = s.split()
    return " ".join(p[0] + "***" if p else REDACTED for p in parts)


def _mask_id_number(v: str) -> str:
    digits = re.sub(r"\D", "", v)
    if len(digits) < 4:
        return REDACTED
    return f"***{digits[-4:]}"


def _mask_credit_card(v: str) -> str:
    digits = re.sub(r"\D", "", v)
    if len(digits) < 4:
        return REDACTED
    return f"**** **** **** {digits[-4:]}"


def _mask_dob(v: str) -> str:
    # Try to keep only the year — matches the common compliance carve-out
    # (year-of-birth is usually acceptable for analytics, full date is not).
    m = re.search(r"(\d{4})", v)
    if not m:
        return REDACTED
    return f"{m.group(1)}-**-**"


def _mask_address(v: str) -> str:
    # Keep only the last whitespace-separated token (typically city/country).
    s = v.strip()
    if not s:
        return REDACTED
    parts = s.rsplit(None, 1)
    if len(parts) == 1:
        return REDACTED
    return f"*** {parts[-1]}"


def _mask_secret(_v: str) -> str:
    return REDACTED


_TRANSFORMS = {
    PIIType.EMAIL: _mask_email,
    PIIType.PHONE: _mask_phone,
    PIIType.NAME: _mask_name,
    PIIType.ID_NUMBER: _mask_id_number,
    PIIType.CREDIT_CARD: _mask_credit_card,
    PIIType.DATE_OF_BIRTH: _mask_dob,
    PIIType.ADDRESS: _mask_address,
    PIIType.SECRET: _mask_secret,
}


def mask_value(value: Any, pii_type: PIIType) -> Any:
    if pii_type == PIIType.NONE:
        return value
    if value is None or value == "":
        return value
    fn = _TRANSFORMS.get(pii_type)
    if fn is None:
        return REDACTED
    try:
        return fn(str(value))
    except Exception:
        # Never let a malformed cell crash the response. Fail closed.
        return REDACTED


def mask_row(
    row: dict[str, Any],
    policy: dict[str, ColumnMaskPolicy],
) -> dict[str, Any]:
    """Apply the policy to one row. Unknown columns pass through unchanged."""
    out: dict[str, Any] = {}
    for col, val in row.items():
        p = policy.get(col)
        if p is None or not p.masked:
            out[col] = val
        else:
            out[col] = mask_value(val, p.pii_type)
    return out
