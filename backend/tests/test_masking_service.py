"""Unit tests for masking_service.

Covers:
  - column-name → PII type detection (positive + negative)
  - policy building: admin bypass vs default role masking
  - per-type value transforms preserve shape but remove identifying signal
  - empty/None values pass through unchanged
  - malformed values fail closed to [REDACTED]
"""
from __future__ import annotations

import pytest

from app.services import masking_service as ms
from app.services.masking_service import PIIType


# --- detection ----------------------------------------------------------


@pytest.mark.parametrize(
    "col, expected",
    [
        ("email", PIIType.EMAIL),
        ("user_email", PIIType.EMAIL),
        ("EmailAddress", PIIType.EMAIL),
        ("phone", PIIType.PHONE),
        ("mobile_number", PIIType.PHONE),
        ("msisdn", PIIType.PHONE),
        ("full_name", PIIType.NAME),
        ("customer_name", PIIType.NAME),
        ("surname", PIIType.NAME),
        ("ssn", PIIType.ID_NUMBER),
        ("cccd", PIIType.ID_NUMBER),
        ("passport", PIIType.ID_NUMBER),
        ("credit_card", PIIType.CREDIT_CARD),
        ("card_number", PIIType.CREDIT_CARD),
        ("pan", PIIType.CREDIT_CARD),
        ("dob", PIIType.DATE_OF_BIRTH),
        ("date_of_birth", PIIType.DATE_OF_BIRTH),
        ("address", PIIType.ADDRESS),
        ("home_addr", PIIType.ADDRESS),
        ("password", PIIType.SECRET),
        ("api_key", PIIType.SECRET),
        ("auth_token", PIIType.SECRET),
    ],
)
def test_detect_pii_type_positive(col, expected):
    assert ms.detect_pii_type(col) is expected


@pytest.mark.parametrize(
    "col",
    [
        "id",
        "created_at",
        "amount",
        "status",
        "product_id",
        "order_quantity",
        "country_code",  # not "name" but contains "name" substring — pattern uses \b
        "filename",
    ],
)
def test_detect_pii_type_negative(col):
    assert ms.detect_pii_type(col) is PIIType.NONE


# --- policy -------------------------------------------------------------


def test_build_policy_admin_bypasses_masking():
    policy = ms.build_policy(["email", "phone", "id"], user_roles=["admin"])
    assert policy["email"].pii_type is PIIType.EMAIL
    assert policy["email"].masked is False  # admin sees raw
    assert policy["phone"].masked is False
    assert policy["id"].masked is False  # not PII anyway


def test_build_policy_viewer_masks_pii_columns():
    policy = ms.build_policy(["email", "phone", "id"], user_roles=["viewer"])
    assert policy["email"].masked is True
    assert policy["phone"].masked is True
    assert policy["id"].masked is False  # non-PII column never masked


def test_build_policy_data_steward_still_masks():
    # Explicit: data_steward is NOT in UNMASKED_ROLES — masks PII.
    policy = ms.build_policy(["full_name"], user_roles=["data_steward"])
    assert policy["full_name"].masked is True


def test_build_policy_multi_role_admin_wins():
    policy = ms.build_policy(["email"], user_roles=["viewer", "admin"])
    assert policy["email"].masked is False


def test_build_policy_empty_roles_masks():
    policy = ms.build_policy(["email"], user_roles=[])
    assert policy["email"].masked is True


# --- transforms ---------------------------------------------------------


def test_mask_email_preserves_domain():
    out = ms.mask_value("john.doe@example.com", PIIType.EMAIL)
    assert out == "j***@example.com"
    assert "example.com" in out


def test_mask_email_garbage_redacts():
    assert ms.mask_value("not-an-email", PIIType.EMAIL) == ms.REDACTED


def test_mask_phone_keeps_last_4():
    assert ms.mask_value("+84 901 234 5678", PIIType.PHONE) == "***-***-5678"


def test_mask_phone_too_short_redacts():
    assert ms.mask_value("12", PIIType.PHONE) == ms.REDACTED


def test_mask_name_initial_only():
    out = ms.mask_value("Nguyen Van A", PIIType.NAME)
    assert out == "N*** V*** A***"


def test_mask_id_number_keeps_last_4():
    out = ms.mask_value("123-45-6789", PIIType.ID_NUMBER)
    assert out == "***6789"


def test_mask_credit_card_keeps_last_4():
    out = ms.mask_value("4111 1111 1111 1234", PIIType.CREDIT_CARD)
    assert out == "**** **** **** 1234"


def test_mask_dob_year_only():
    assert ms.mask_value("1990-05-12", PIIType.DATE_OF_BIRTH) == "1990-**-**"


def test_mask_address_keeps_last_token():
    assert ms.mask_value("123 Main St Hanoi", PIIType.ADDRESS) == "*** Hanoi"


def test_mask_secret_always_redacts():
    assert ms.mask_value("sk-live-abc123", PIIType.SECRET) == ms.REDACTED


# --- edge cases ---------------------------------------------------------


def test_mask_value_none_passes_through():
    assert ms.mask_value(None, PIIType.EMAIL) is None


def test_mask_value_empty_string_passes_through():
    assert ms.mask_value("", PIIType.EMAIL) == ""


def test_mask_value_pii_none_no_op():
    assert ms.mask_value("anything", PIIType.NONE) == "anything"


def test_mask_row_only_touches_pii_columns():
    policy = ms.build_policy(
        ["id", "email", "amount"], user_roles=["viewer"]
    )
    row = {"id": 1, "email": "a@b.com", "amount": 99.5}
    out = ms.mask_row(row, policy)
    assert out["id"] == 1
    assert out["amount"] == 99.5
    assert out["email"] == "a***@b.com"


def test_mask_row_unknown_column_passes_through():
    # Source had a schema-drift extra column not in the catalog.
    policy = ms.build_policy(["email"], user_roles=["viewer"])
    row = {"email": "a@b.com", "rogue_extra": "x"}
    out = ms.mask_row(row, policy)
    assert out["rogue_extra"] == "x"
