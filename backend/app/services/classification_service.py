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
import re
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.sensitivity import SensitivityClassification

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CLASSIFICATION_PROMPT_VERSION = "classification-v2"
CLASSIFICATION_MODEL = "gpt-4o-mini"
CONFIDENCE_REVIEW_THRESHOLD = 0.7

# Ordered from least to most sensitive — used for floor comparison
LABEL_ORDER = ["public", "internal", "confidential", "restricted"]

# Keywords that indicate minimum sensitivity level when found in column name/description.
# Aligned with ISO/IEC 27001:2022 A.5.12, ISO/IEC 27701:2019 §7.3/§7.4.
PII_SIGNALS: dict[str, list[str]] = {
    "restricted": [
        # ISO 27001/27002 A.5.12 — Payment / Financial account data (PCI-DSS)
        "card_number", "full_card", "cvv", "cvc", "bank_account",
        "account_number", "routing_number", "ssn", "national_id",
        "passport", "tax_id", "credit_card",
        # ISO 27701 §7.4 — Health / Medical data
        "health", "medical", "diagnosis", "disease", "medication",
        "prescription", "blood_type", "blood_group", "patient",
        "clinical", "treatment", "symptom", "allergy", "disability",
        "mental_health",
        # ISO 27701 §7.4 — Biometric / Genetic data
        "biometric", "fingerprint", "face_scan", "facial_recognition",
        "retina", "iris_scan", "voice_print", "dna", "genetic",
        # ISO 27701 §7.4 — Criminal records
        "criminal_record", "conviction", "arrest_record",
        # ISO 27701 §7.4 — Special categories (GDPR Article 9): must be restricted, not confidential
        "race", "ethnicity", "ethnic", "nationality_origin",
        "religion", "religious", "political_view", "political_opinion",
        "sexual_orientation", "gender_identity",
        "union_membership", "trade_union",
    ],
    "confidential": [
        # ISO 27701 §7.3 — Standard personal data (PII)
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

# ISO 27701 §7.4 — tokens indicating *sensitive* personal data (special categories)
SENSITIVE_PD_TOKENS: frozenset[str] = frozenset({
    "health", "medical", "diagnosis", "disease", "medication", "prescription",
    "blood_type", "blood_group", "patient", "clinical", "treatment", "symptom",
    "allergy", "disability", "mental_health",
    "biometric", "fingerprint", "face_scan", "facial_recognition", "retina",
    "iris_scan", "voice_print", "dna", "genetic",
    "criminal_record", "conviction", "arrest_record",
    "race", "ethnicity", "ethnic", "nationality_origin",
    "religion", "religious", "political_view", "political_opinion",
    "sexual_orientation", "gender_identity", "union_membership", "trade_union",
})

# ISO 27701 §7.3 — tokens indicating standard personal data
STANDARD_PD_TOKENS: frozenset[str] = frozenset({
    "email", "phone", "mobile", "address", "addr",
    "date_of_birth", "dob", "birth_date", "birthdate",
    "full_name", "first_name", "last_name", "surname",
    "ip_address", "gender", "age", "salary", "income",
    "ssn", "national_id", "passport", "tax_id",
    "card_number", "bank_account", "account_number", "routing_number",
    "card_last4", "card_last_four",
})

CLASSIFICATION_JSON_SCHEMA = {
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
        "personal_data_category": {
            "type": "string",
            "enum": ["none", "personal_data", "sensitive_personal_data"],
            "description": (
                "Phân loại dữ liệu cá nhân theo ISO/IEC 27701:2019: "
                "'none' = không có PII, "
                "'personal_data' = dữ liệu cá nhân thông thường (§7.3), "
                "'sensitive_personal_data' = dữ liệu đặc biệt (§7.4: y tế, sinh trắc, di truyền, sắc tộc, tôn giáo, tiền án)"
            ),
        },
    },
    "required": ["label", "confidence", "explanation", "evidence", "personal_data_category"],
    "additionalProperties": False,
}


def _token_match(token: str, text: str, normalized_text: str) -> bool:
    """Word-boundary aware token matching.

    Compound tokens (containing '_') use original-text substring match because
    word boundaries don't cross underscores in Python regex.
    Simple tokens use normalized text (underscores/hyphens replaced with spaces)
    with \\b anchors so "age" does not match inside "manager" or "storage".
    """
    if "_" in token:
        return token in text
    return bool(re.search(r"\b" + re.escape(token) + r"\b", normalized_text))


def _load_system_prompt() -> str:
    prompt_file = (
        Path(__file__).parent.parent / "prompts" / "classification" / "system_v2.txt"
    )
    return prompt_file.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Tầng 1: Rules pre-check
# ---------------------------------------------------------------------------


def _run_rules_precheck(
    dataset: Dataset, columns: list
) -> tuple[str, float, list[str], str]:
    """Scan column names and descriptions for PII/sensitive data signals.

    Returns:
        label_floor            : minimum sensitivity level determined by rules
        confidence             : initial confidence (overridden by LLM if available)
        signals                : list of human-readable evidence strings (Vietnamese)
        personal_data_category : ISO/IEC 27701:2019 PII category
                                 ("none" | "personal_data" | "sensitive_personal_data")
    """
    signals: list[str] = []
    label_floor = "public"

    all_col_text = " ".join(
        f"{c.column_name} {c.description or ''}".lower() for c in columns
    )
    normalized_col_text = all_col_text.replace("_", " ").replace("-", " ")

    # Check restricted signals (highest priority — check first, short-circuit)
    for token in PII_SIGNALS["restricted"]:
        if _token_match(token, all_col_text, normalized_col_text):
            signals.append(
                f"Phát hiện tín hiệu dữ liệu nhạy cảm cao (ISO 27001 A.5.12): '{token}'"
            )
            label_floor = "restricted"

    # Check confidential signals only if not already restricted
    if label_floor != "restricted":
        for token in PII_SIGNALS["confidential"]:
            if _token_match(token, all_col_text, normalized_col_text):
                signals.append(f"Phát hiện tín hiệu PII (ISO 27701 §7.3/§7.4): '{token}'")
                if label_floor in ("public", "internal"):
                    label_floor = "confidential"

    # Internal floor from source system (only if no PII signals found)
    if label_floor == "public":
        source_upper = (dataset.source_system or "").upper()
        if source_upper in INTERNAL_SOURCE_SYSTEMS:
            signals.append(
                f"Source system '{dataset.source_system}' thuộc hệ thống nội bộ"
                " → tối thiểu internal (ISO 27001 A.5.12)"
            )
            label_floor = "internal"

    # Assign initial confidence based on signal strength
    if label_floor in ("restricted", "confidential"):
        confidence = 0.85
    elif label_floor == "internal":
        confidence = 0.65
    else:
        confidence = 0.60

    # Determine personal_data_category per ISO/IEC 27701:2019
    personal_data_category = "none"
    for token in SENSITIVE_PD_TOKENS:
        if _token_match(token, all_col_text, normalized_col_text):
            personal_data_category = "sensitive_personal_data"
            break
    if personal_data_category == "none":
        for token in STANDARD_PD_TOKENS:
            if _token_match(token, all_col_text, normalized_col_text):
                personal_data_category = "personal_data"
                break

    return label_floor, confidence, signals, personal_data_category


# ---------------------------------------------------------------------------
# ISO compliance helpers (deterministic, no external calls)
# ---------------------------------------------------------------------------


def _get_iso_controls(label: str, personal_data_category: str) -> list[str]:
    """Return list of applicable ISO controls for this classification.

    Based on ISO/IEC 27001:2022, 27701:2019, and 38505-1:2017.
    """
    controls = ["ISO/IEC 27001:2022 A.5.12"]
    if label != "public":
        controls.append("ISO/IEC 27001:2022 A.5.13")
    if label in ("confidential", "restricted"):
        controls.append("ISO/IEC 38505-1:2017")
    if personal_data_category == "personal_data":
        controls.append("ISO/IEC 27701:2019 §6.15")
    elif personal_data_category == "sensitive_personal_data":
        controls.extend(["ISO/IEC 27701:2019 §6.15", "ISO/IEC 27701:2019 §7.4"])
    return controls


def _get_applicable_regulations(label: str, personal_data_category: str) -> list[str]:
    """Return list of applicable regulatory frameworks.

    Based on sensitivity label and ISO/IEC 27701:2019 personal data category.
    """
    regs: list[str] = []
    if personal_data_category in ("personal_data", "sensitive_personal_data"):
        regs.extend(["GDPR", "PDPA"])
    if personal_data_category == "sensitive_personal_data":
        regs.append("HIPAA")
    if label == "restricted":
        regs.append("PCI-DSS")
    return regs


def _get_handling_instructions(label: str) -> str:
    """Return data handling instructions per ISO/IEC 27002:2022 A.5.13."""
    instructions: dict[str, str] = {
        "public": (
            "Dữ liệu công khai — không có hạn chế chia sẻ. Có thể phân phối"
            " bên ngoài tổ chức mà không cần phê duyệt."
            " Áp dụng: ISO/IEC 27001:2022 A.5.12."
        ),
        "internal": (
            "Dữ liệu nội bộ — chỉ nhân viên được ủy quyền mới được truy cập."
            " Không chia sẻ bên ngoài khi chưa được phê duyệt."
            " Áp dụng: ISO/IEC 27001:2022 A.5.12, A.5.13."
        ),
        "confidential": (
            "Dữ liệu bảo mật — truy cập theo nguyên tắc need-to-know."
            " Yêu cầu mã hóa khi lưu trữ và truyền tải. Ghi nhật ký truy cập bắt buộc."
            " Tuân thủ GDPR/PDPA khi xử lý dữ liệu cá nhân."
            " Áp dụng: ISO/IEC 27001:2022 A.5.12, A.5.13;"
            " ISO/IEC 27701:2019 §6.15; ISO/IEC 38505-1:2017."
        ),
        "restricted": (
            "Dữ liệu hạn chế — kiểm soát truy cập nghiêm ngặt, chỉ cấp cho người có thẩm quyền cụ thể."
            " Mã hóa mạnh (AES-256) bắt buộc khi lưu trữ và truyền tải."
            " Giám sát liên tục, kiểm toán đầy đủ mọi truy cập."
            " Tuân thủ toàn diện các quy định pháp luật hiện hành (GDPR, PDPA, HIPAA, PCI-DSS tuỳ áp dụng)."
            " Rà soát và tái phân loại định kỳ tối đa 6 tháng/lần."
            " Áp dụng: ISO/IEC 27001:2022 A.5.12, A.5.13;"
            " ISO/IEC 27701:2019 §7.4; ISO/IEC 38505-1:2017."
        ),
    }
    return instructions[label]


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


def _llm_classify(dataset: Dataset, columns: list, db=None) -> dict | None:
    """Call OpenAI GPT-4o with structured output.

    Returns parsed result dict, or None if API key is not configured.
    Raises exceptions on API/parse failures (caller handles fallback).
    """
    import time
    from app.ai.clients.openai_client import call_structured
    from app.core.config import settings

    if not settings.OPENAI_API_KEY:
        return None

    t0 = time.perf_counter()
    result, usage = call_structured(
        system_prompt=_load_system_prompt(),
        user_prompt=_build_user_prompt(dataset, columns),
        json_schema=CLASSIFICATION_JSON_SCHEMA,
        schema_name="classification_result",
        model=CLASSIFICATION_MODEL,
        temperature=0.3,
        include_usage=True,
    )
    duration_ms = (time.perf_counter() - t0) * 1000

    if db is not None:
        try:
            from app.repositories.ai_usage_repo import create_log
            create_log(
                db,
                operation_type="classification",
                model_name=CLASSIFICATION_MODEL,
                prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"],
                total_tokens=usage["total_tokens"],
                cost_usd=usage["cost_usd"],
                dataset_id=getattr(dataset, "id", None),
                duration_ms=round(duration_ms, 2),
            )
        except Exception as _exc:
            log.debug("ai_usage_log skipped: %s", _exc)

    return result


# ---------------------------------------------------------------------------
# Merge logic
# ---------------------------------------------------------------------------


_PDC_ORDER = ["none", "personal_data", "sensitive_personal_data"]


def _merge_results(rules_label: str, rules_pdc: str, llm_result: dict) -> dict:
    """Merge LLM output with the rules-determined floor.

    The LLM is authoritative for nuanced reasoning, but cannot downgrade
    below what rules have already detected (e.g. if rules found card_number,
    the label stays at least 'restricted' regardless of LLM output).

    personal_data_category is merged by taking the more sensitive value
    between rules and LLM (ISO/IEC 27701:2019 §7.3/§7.4).
    """
    llm_label = llm_result["label"]
    llm_pdc = llm_result.get("personal_data_category", "none")

    if LABEL_ORDER.index(llm_label) < LABEL_ORDER.index(rules_label):
        # LLM underestimates — override with rules floor, reduce confidence
        merged_label = rules_label
        merged_confidence = min(llm_result["confidence"], 0.75)
        merged_explanation = (
            f"[Điều chỉnh bởi rules: LLM phân loại '{llm_label}' nhưng"
            f" rules phát hiện tín hiệu '{rules_label}'] "
            + llm_result["explanation"]
        )
    else:
        merged_label = llm_label
        merged_confidence = llm_result["confidence"]
        merged_explanation = llm_result["explanation"]

    # Merge PDC: take the more sensitive of rules vs LLM
    merged_pdc = (
        rules_pdc
        if _PDC_ORDER.index(rules_pdc) >= _PDC_ORDER.index(llm_pdc)
        else llm_pdc
    )

    return {
        "label": merged_label,
        "confidence": merged_confidence,
        "explanation": merged_explanation,
        "evidence": llm_result["evidence"],
        "personal_data_category": merged_pdc,
    }


def _make_rules_only_result(
    label: str, confidence: float, signals: list[str], personal_data_category: str,
    *, llm_error: str | None = None,
) -> dict:
    """Build a classification result when LLM is unavailable or failed."""
    descriptions = {
        "public": "Không phát hiện tín hiệu dữ liệu nhạy cảm qua kiểm tra tự động.",
        "internal": "Dataset từ hệ thống nội bộ — giữ ở mức internal theo mặc định.",
        "confidential": "Phát hiện tín hiệu thông tin cá nhân (PII/dữ liệu đặc biệt ISO 27701) trong schema.",
        "restricted": "Phát hiện tín hiệu dữ liệu tài chính/y tế/sinh trắc nhạy cảm cao (ISO 27701 §7.4).",
    }
    if llm_error:
        suffix = f" (Phân loại bởi rules tự động — LLM gặp lỗi: {llm_error})"
    else:
        suffix = " (Phân loại bởi rules tự động — cấu hình OPENAI_API_KEY để có LLM review đầy đủ hơn.)"
    return {
        "label": label,
        "confidence": confidence,
        "explanation": descriptions[label] + suffix,
        "evidence": signals or ["Không phát hiện tín hiệu PII cụ thể nào trong schema"],
        "personal_data_category": personal_data_category,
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
    rules_label, rules_confidence, pii_signals, rules_pdc = _run_rules_precheck(
        dataset, columns
    )

    # Steps 3 & 4: LLM + merge (optional, graceful fallback)
    model_version = "rules-v1"
    prompt_version = "rules-v1"

    try:
        llm_result = _llm_classify(dataset, columns, db=db)
        if llm_result:
            result = _merge_results(rules_label, rules_pdc, llm_result)
            model_version = CLASSIFICATION_MODEL
            prompt_version = CLASSIFICATION_PROMPT_VERSION
        else:
            result = _make_rules_only_result(
                rules_label, rules_confidence, pii_signals, rules_pdc
            )
    except Exception as exc:
        log.warning(
            "LLM classification failed for dataset %d, falling back to rules: %s",
            dataset_id,
            exc,
        )
        result = _make_rules_only_result(
            rules_label, rules_confidence, pii_signals, rules_pdc,
            llm_error=str(exc)[:120],
        )

    # Step 7: confidence gate — low confidence → human review required
    review_status = (
        "pending" if result["confidence"] < CONFIDENCE_REVIEW_THRESHOLD else "approved"
    )

    # ISO compliance fields (deterministic from label + personal_data_category)
    final_pdc = result.get("personal_data_category", "none")
    iso_controls = _get_iso_controls(result["label"], final_pdc)
    applicable_regs = _get_applicable_regulations(result["label"], final_pdc)
    handling = _get_handling_instructions(result["label"])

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
        personal_data_category=final_pdc,
        iso_controls=iso_controls,
        applicable_regulations=applicable_regs,
        handling_instructions=handling,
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
