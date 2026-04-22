"""Sensitivity Classification Service — hybrid rules + LLM approach.

Pipeline:
  1. Load dataset + columns from DB
  2. Run rules pre-check (PII signal scan on column names/descriptions)
  3. If OPENAI_API_KEY configured: call GPT-4o with structured output
  4. Merge: LLM cannot downgrade the label below the rules floor
  5. Persist SensitivityClassification record
  6. Update dataset.sensitivity_level (denormalized field)
  7. If confidence < CONFIDENCE_REVIEW_THRESHOLD → review_status = "pending"

Reference:
  - Prompt template : docs/AI20K-153_Prompt_Templates.md §3
  - Output schema   : docs/AI20K-153_API_Contract.md §4.2 SensitivityResult
"""

import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.sensitivity import SensitivityClassification

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CLASSIFICATION_PROMPT_VERSION = "classification-v1"
CLASSIFICATION_MODEL = "gpt-4o"
CONFIDENCE_REVIEW_THRESHOLD = 0.7

# Ordered from least to most sensitive — used for floor comparison
LABEL_ORDER = ["public", "internal", "confidential", "restricted"]

# Keywords that indicate minimum sensitivity level when found in column name/description
PII_SIGNALS: dict[str, list[str]] = {
    "restricted": [
        "card_number", "full_card", "cvv", "cvc", "bank_account",
        "account_number", "routing_number", "ssn", "national_id",
        "passport", "tax_id", "credit_card",
    ],
    "confidential": [
        "email", "phone", "mobile", "address", "addr",
        "date_of_birth", "dob", "birth_date", "birthdate",
        "full_name", "first_name", "last_name", "surname",
        "card_last4", "card_last_four",
        "gender", "age", "salary", "income",
        "ip_address", "device_id", "user_agent",
        "location", "latitude", "longitude",
        "password", "passwd", "secret",
    ],
}

# Source systems that imply at-least-internal classification
INTERNAL_SOURCE_SYSTEMS = {"CRM", "OMS", "ERP", "HRIS"}

CLASSIFICATION_JSON_SCHEMA = {
    "name": "classification_result",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "label": {
                "type": "string",
                "enum": ["public", "internal", "confidential", "restricted"],
                "description": "Mức sensitivity được gán",
            },
            "confidence": {
                "type": "number",
                "description": "Độ tin cậy từ 0.0 đến 1.0",
            },
            "explanation": {
                "type": "string",
                "description": "Giải thích lý do phân loại bằng tiếng Việt, 2-4 câu",
            },
            "evidence": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Danh sách bằng chứng cụ thể từ schema và context, mỗi item 1 câu tiếng Việt",
            },
        },
        "required": ["label", "confidence", "explanation", "evidence"],
        "additionalProperties": False,
    },
}


def _load_system_prompt() -> str:
    prompt_file = (
        Path(__file__).parent.parent / "prompts" / "classification" / "system_v1.txt"
    )
    return prompt_file.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Tầng 1: Rules pre-check
# ---------------------------------------------------------------------------


def _run_rules_precheck(
    dataset: Dataset, columns: list
) -> tuple[str, float, list[str]]:
    """Scan column names and descriptions for PII/sensitive data signals.

    Returns:
        label_floor : minimum sensitivity level determined by rules
        confidence  : initial confidence (overridden by LLM if available)
        signals     : list of human-readable evidence strings (Vietnamese)
    """
    signals: list[str] = []
    label_floor = "public"

    all_col_text = " ".join(
        f"{c.column_name} {c.description or ''}".lower() for c in columns
    )

    # Check restricted signals (highest priority — check first, short-circuit)
    for token in PII_SIGNALS["restricted"]:
        if token in all_col_text:
            signals.append(
                f"Phát hiện tín hiệu dữ liệu tài chính/nhạy cảm cao: '{token}'"
            )
            label_floor = "restricted"

    # Check confidential signals only if not already restricted
    if label_floor != "restricted":
        for token in PII_SIGNALS["confidential"]:
            if token in all_col_text:
                signals.append(f"Phát hiện tín hiệu PII: '{token}'")
                if label_floor in ("public", "internal"):
                    label_floor = "confidential"

    # Internal floor from source system (only if no PII signals found)
    if label_floor == "public":
        source_upper = (dataset.source_system or "").upper()
        if source_upper in INTERNAL_SOURCE_SYSTEMS:
            signals.append(
                f"Source system '{dataset.source_system}' thuộc hệ thống nội bộ"
                " → tối thiểu internal"
            )
            label_floor = "internal"

    # Assign initial confidence based on signal strength
    if label_floor in ("restricted", "confidential"):
        confidence = 0.85
    elif label_floor == "internal":
        confidence = 0.65
    else:
        confidence = 0.60

    return label_floor, confidence, signals


# ---------------------------------------------------------------------------
# Tầng 2: LLM classification
# ---------------------------------------------------------------------------


def _build_user_prompt(dataset: Dataset, columns: list) -> str:
    columns_json = json.dumps(
        [
            {
                "column_name": c.column_name,
                "data_type": c.data_type,
                "nullable": c.nullable,
                "description": c.description or "",
            }
            for c in columns
        ],
        ensure_ascii=False,
        indent=2,
    )
    business_desc = (
        dataset.business_description
        or "Chưa có mô tả business (enrichment chưa chạy)"
    )
    source = dataset.source_system or "Không rõ"

    return (
        "Phân loại mức độ nhạy cảm (sensitivity) cho dataset sau:\n\n"
        f"**Dataset**: {dataset.name}\n"
        f"**Source system**: {source}\n"
        f"**Business description**: {business_desc}\n\n"
        f"**Schema**:\n{columns_json}\n\n"
        "Phân tích từng cột, xác định rủi ro, và trả về kết quả"
        " theo đúng JSON schema đã định nghĩa."
    )


def _llm_classify(dataset: Dataset, columns: list) -> dict | None:
    """Call OpenAI GPT-4o with structured output.

    Returns parsed result dict, or None if API key is not configured.
    Raises exceptions on API/parse failures (caller handles fallback).
    """
    from app.ai.clients.openai_client import call_structured
    from app.core.config import settings

    if not settings.OPENAI_API_KEY:
        return None

    return call_structured(
        system_prompt=_load_system_prompt(),
        user_prompt=_build_user_prompt(dataset, columns),
        json_schema=CLASSIFICATION_JSON_SCHEMA,
        model=CLASSIFICATION_MODEL,
        temperature=0.3,
    )


# ---------------------------------------------------------------------------
# Merge logic
# ---------------------------------------------------------------------------


def _merge_results(rules_label: str, llm_result: dict) -> dict:
    """Merge LLM output with the rules-determined floor.

    The LLM is authoritative for nuanced reasoning, but cannot downgrade
    below what rules have already detected (e.g. if rules found card_number,
    the label stays at least 'restricted' regardless of LLM output).
    """
    llm_label = llm_result["label"]

    if LABEL_ORDER.index(llm_label) < LABEL_ORDER.index(rules_label):
        # LLM underestimates — override with rules floor, reduce confidence
        return {
            "label": rules_label,
            "confidence": min(llm_result["confidence"], 0.75),
            "explanation": (
                f"[Điều chỉnh bởi rules: LLM phân loại '{llm_label}' nhưng"
                f" rules phát hiện tín hiệu '{rules_label}'] "
                + llm_result["explanation"]
            ),
            "evidence": llm_result["evidence"],
        }

    return {
        "label": llm_label,
        "confidence": llm_result["confidence"],
        "explanation": llm_result["explanation"],
        "evidence": llm_result["evidence"],
    }


def _make_rules_only_result(
    label: str, confidence: float, signals: list[str]
) -> dict:
    """Build a classification result when LLM is unavailable or failed."""
    descriptions = {
        "public": "Không phát hiện tín hiệu dữ liệu nhạy cảm qua kiểm tra tự động.",
        "internal": "Dataset từ hệ thống nội bộ — giữ ở mức internal theo mặc định.",
        "confidential": "Phát hiện tín hiệu thông tin cá nhân (PII) trong schema dataset.",
        "restricted": "Phát hiện tín hiệu dữ liệu tài chính/thanh toán nhạy cảm cao.",
    }
    return {
        "label": label,
        "confidence": confidence,
        "explanation": (
            descriptions[label]
            + " (Phân loại bởi rules tự động —"
            " cấu hình OPENAI_API_KEY để có LLM review đầy đủ hơn.)"
        ),
        "evidence": signals or ["Không phát hiện tín hiệu PII cụ thể nào trong schema"],
    }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def classify_sensitivity(db: Session, dataset_id: int) -> SensitivityClassification:
    """Classify dataset sensitivity using hybrid rules + LLM.

    Returns:
        SensitivityClassification ORM object (flushed, not committed).
        Caller is responsible for db.commit().

    Raises:
        ValueError: if dataset_id does not exist.
    """
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    columns = list(dataset.columns)

    # Step 2: Rules pre-check (always runs, no external dependencies)
    rules_label, rules_confidence, pii_signals = _run_rules_precheck(dataset, columns)

    # Steps 3 & 4: LLM + merge (optional, graceful fallback)
    model_version = "rules-v1"
    prompt_version = "rules-v1"

    try:
        llm_result = _llm_classify(dataset, columns)
        if llm_result:
            result = _merge_results(rules_label, llm_result)
            model_version = CLASSIFICATION_MODEL
            prompt_version = CLASSIFICATION_PROMPT_VERSION
        else:
            result = _make_rules_only_result(rules_label, rules_confidence, pii_signals)
    except Exception as exc:
        log.warning(
            "LLM classification failed for dataset %d, falling back to rules: %s",
            dataset_id,
            exc,
        )
        result = _make_rules_only_result(rules_label, rules_confidence, pii_signals)

    # Step 7: confidence gate — low confidence → human review required
    review_status = (
        "pending" if result["confidence"] < CONFIDENCE_REVIEW_THRESHOLD else "approved"
    )

    # Step 5: Persist classification record (full audit trail — never overwrite)
    classification = SensitivityClassification(
        dataset_id=dataset_id,
        label=result["label"],
        confidence=result["confidence"],
        explanation=result["explanation"],
        evidence_json=result["evidence"],
        model_version=model_version,
        prompt_version=prompt_version,
        review_status=review_status,
    )
    db.add(classification)

    # Step 6: Update denormalized field on dataset for fast queries
    dataset.sensitivity_level = result["label"]

    db.flush()
    return classification


# ---------------------------------------------------------------------------
# Review / override
# ---------------------------------------------------------------------------


def review_classification(
    db: Session,
    classification_id: int,
    review_status: str,
    reviewer_id: int,
    override_label: str | None = None,
) -> SensitivityClassification:
    """Apply a human review decision to an existing classification.

    If override_label is provided, also updates dataset.sensitivity_level.

    Raises:
        ValueError: if classification_id does not exist.
    """
    classification = db.get(SensitivityClassification, classification_id)
    if not classification:
        raise ValueError(f"Classification {classification_id} not found")

    classification.review_status = review_status
    classification.reviewed_by = reviewer_id

    if override_label:
        classification.label = override_label
        # Keep dataset denormalized field in sync
        dataset = db.get(Dataset, classification.dataset_id)
        if dataset:
            dataset.sensitivity_level = override_label

    db.flush()
    return classification
