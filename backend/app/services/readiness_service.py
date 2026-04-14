"""AI-Readiness scoring service — rules-based assessment for 5 dimensions.

Dimensions (Architecture.md §7.5):
  1. Findable    — dataset registered, searchable, has tags
  2. Understandable — metadata complete, business description meaningful
  3. Accessible  — owner assigned, access path defined
  4. Trustworthy — lineage traceable, provenance known
  5. Safe        — sensitivity classified, AI usage boundary explicit
"""

import json
import logging

from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.lineage import LineageEdge
from app.models.readiness import ReadinessAssessment
from app.models.sensitivity import SensitivityClassification
from app.repositories import readiness_repo

log = logging.getLogger(__name__)

DIMENSIONS = ["findable", "understandable", "accessible", "trustworthy", "safe"]
LEVEL_THRESHOLDS = [
    ("safe", 80),
    ("trustworthy", 65),
    ("accessible", 50),
    ("understandable", 35),
    ("findable", 20),
]


def _score_findable(dataset: Dataset, tags: list, columns: list) -> tuple[float, str, list[str], list[str]]:
    """Có trong catalog? Có tag? Có description? Có schema?"""
    score = 0.0
    gaps = []
    actions = []

    # Registered in catalog (always true if we're scoring it)
    score += 25

    if dataset.description:
        score += 25
    else:
        gaps.append("Dataset chưa có mô tả kỹ thuật (description)")
        actions.append("Thêm mô tả kỹ thuật cho dataset")

    if tags:
        score += 25
    else:
        gaps.append("Dataset chưa có tag để tìm kiếm")
        actions.append("Gắn ít nhất 2-3 domain tags")

    if columns:
        score += 25
    else:
        gaps.append("Dataset chưa có thông tin schema (columns)")
        actions.append("Import hoặc bổ sung schema columns")

    explanation = f"Dataset {'đã' if score >= 75 else 'chưa'} đủ thông tin cơ bản để tìm kiếm trong catalog."
    return score, explanation, gaps, actions


def _score_understandable(dataset: Dataset, columns: list) -> tuple[float, str, list[str], list[str]]:
    """Có business description? Columns có mô tả đầy đủ?"""
    score = 0.0
    gaps = []
    actions = []

    if dataset.business_description:
        score += 40
    else:
        gaps.append("Chưa có mô tả business (AI chưa enrich)")
        actions.append("Chạy AI metadata enrichment để sinh business description")

    if columns:
        described = sum(1 for c in columns if c.description)
        ratio = described / len(columns) if columns else 0
        col_score = ratio * 40
        score += col_score
        if ratio < 0.8:
            gaps.append(f"Chỉ {described}/{len(columns)} cột có mô tả ({ratio:.0%})")
            actions.append("Bổ sung mô tả cho các cột còn thiếu")
    else:
        gaps.append("Không có schema columns để đánh giá")

    # Has source_system info
    if dataset.source_system:
        score += 20
    else:
        gaps.append("Chưa xác định source system")
        actions.append("Ghi rõ dataset đến từ hệ thống nào")

    explanation = f"Metadata {'đủ nghĩa' if score >= 70 else 'cần bổ sung thêm'} để team AI hiểu và sử dụng."
    return score, explanation, gaps, actions


def _score_accessible(dataset: Dataset) -> tuple[float, str, list[str], list[str]]:
    """Có owner? Có access path?"""
    score = 0.0
    gaps = []
    actions = []

    if dataset.owner_id:
        score += 50
    else:
        gaps.append("Chưa có owner/team chịu trách nhiệm")
        actions.append("Chỉ định data steward hoặc owner team")

    # In MVP, having an active status implies some access path
    if dataset.status == "active":
        score += 30
    else:
        gaps.append("Dataset chưa ở trạng thái active")
        actions.append("Chuyển dataset sang trạng thái active khi sẵn sàng")

    # Has description = some documentation about access
    if dataset.description or dataset.business_description:
        score += 20
    else:
        gaps.append("Thiếu documentation về cách truy cập dataset")

    explanation = f"Dataset {'có' if score >= 60 else 'chưa có'} owner và access path rõ ràng."
    return score, explanation, gaps, actions


def _score_trustworthy(dataset: Dataset, lineage_count: int) -> tuple[float, str, list[str], list[str]]:
    """Có lineage? Có provenance? Freshness?"""
    score = 0.0
    gaps = []
    actions = []

    if lineage_count > 0:
        score += 40
    else:
        gaps.append("Chưa có lineage — không rõ dữ liệu đến từ đâu")
        actions.append("Đăng ký lineage source-to-destination cho dataset")

    if dataset.source_system:
        score += 20
    else:
        gaps.append("Chưa xác định source system gốc")

    if dataset.last_scanned_at:
        score += 20
    else:
        gaps.append("Chưa có thông tin freshness (last scanned)")
        actions.append("Cập nhật thời gian scan gần nhất")

    # Has columns with types = schema provenance
    if dataset.columns:
        score += 20
    else:
        gaps.append("Thiếu schema — không thể verify data structure")

    explanation = f"Lineage và provenance {'đủ' if score >= 60 else 'chưa đủ'} để tin cậy nguồn gốc dữ liệu."
    return score, explanation, gaps, actions


def _score_safe(dataset: Dataset, has_sensitivity: bool) -> tuple[float, str, list[str], list[str]]:
    """Có sensitivity label? Có policy mapping? AI usage boundary?"""
    score = 0.0
    gaps = []
    actions = []

    if has_sensitivity:
        score += 50
    else:
        gaps.append("Chưa được phân loại sensitivity — không rõ mức nhạy cảm")
        actions.append("Chạy AI sensitivity classification")

    if dataset.sensitivity_level and dataset.sensitivity_level in ("public", "internal"):
        score += 30  # Clear AI-usable
    elif dataset.sensitivity_level in ("confidential", "restricted"):
        score += 15  # Usable with restrictions
        gaps.append(f"Dataset ở mức {dataset.sensitivity_level} — cần review trước khi dùng cho AI training")
        actions.append("Review và xác nhận policy cho AI usage")
    else:
        gaps.append("Chưa có AI usage policy rõ ràng")
        actions.append("Xác định dataset có thể dùng cho AI training không")

    if dataset.owner_id:
        score += 20
    else:
        gaps.append("Không có owner để phê duyệt AI usage")

    explanation = f"Dataset {'an toàn' if score >= 70 else 'cần review thêm'} cho việc đưa vào AI/ML pipeline."
    return score, explanation, gaps, actions


def _determine_level(dimension_scores: dict[str, float]) -> str:
    """Determine highest achieved readiness level based on dimension scores.
    Each level requires ALL lower levels to pass (>= threshold)."""
    # Check from bottom up: findable → understandable → accessible → trustworthy → safe
    level = "not_assessed"
    if dimension_scores.get("findable", 0) >= 50:
        level = "findable"
    else:
        return level
    if dimension_scores.get("understandable", 0) >= 50:
        level = "understandable"
    else:
        return level
    if dimension_scores.get("accessible", 0) >= 50:
        level = "accessible"
    else:
        return level
    if dimension_scores.get("trustworthy", 0) >= 50:
        level = "trustworthy"
    else:
        return level
    if dimension_scores.get("safe", 0) >= 50:
        level = "safe"
    return level


def assess_readiness(db: Session, dataset_id: int) -> ReadinessAssessment:
    """Run rules-based readiness assessment for a dataset. Creates new assessment record."""
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    # Load related data
    tags = [t.tag for t in dataset.tags]
    columns = list(dataset.columns)
    lineage_count = (
        db.query(LineageEdge)
        .filter(LineageEdge.target_dataset_id == dataset_id)
        .count()
    )
    has_sensitivity = (
        db.query(SensitivityClassification)
        .filter(SensitivityClassification.dataset_id == dataset_id)
        .first()
        is not None
    )

    # Score each dimension
    all_gaps = []
    all_actions = []
    dim_results = []

    scorers = [
        ("findable", lambda: _score_findable(dataset, tags, columns)),
        ("understandable", lambda: _score_understandable(dataset, columns)),
        ("accessible", lambda: _score_accessible(dataset)),
        ("trustworthy", lambda: _score_trustworthy(dataset, lineage_count)),
        ("safe", lambda: _score_safe(dataset, has_sensitivity)),
    ]

    dim_scores_map = {}
    for dim_name, scorer in scorers:
        score, explanation, gaps, actions = scorer()
        dim_scores_map[dim_name] = score
        dim_results.append({
            "dimension_name": dim_name,
            "score": round(score, 1),
            "explanation": explanation,
        })
        all_gaps.extend(gaps)
        all_actions.extend(actions)

    # LLM enhancement (optional — enriches gaps/actions if OpenAI key is set)
    model_version = "rules-v1"
    prompt_version = "rules-v1"
    try:
        llm_result = _llm_enhance_readiness(dataset, columns, lineage_count)
        if llm_result:
            all_gaps.extend(llm_result.get("additional_gaps", []))
            all_actions.extend(llm_result.get("additional_actions", []))
            # Update dimension explanations with LLM insights
            for dim in dim_results:
                if dim["dimension_name"] == "understandable" and llm_result.get("understandable_assessment"):
                    dim["explanation"] += " " + llm_result["understandable_assessment"]
                if dim["dimension_name"] == "safe" and llm_result.get("safe_assessment"):
                    dim["explanation"] += " " + llm_result["safe_assessment"]
            model_version = "hybrid-v1"
            prompt_version = "readiness-llm-v1"
    except Exception as e:
        log.info(f"LLM enhancement skipped for dataset {dataset_id}: {e}")

    # Overall score = average of 5 dimensions
    overall_score = round(sum(dim_scores_map.values()) / len(dim_scores_map), 1)
    current_level = _determine_level(dim_scores_map)

    # Persist
    assessment = readiness_repo.create_assessment(
        db,
        dataset_id=dataset_id,
        overall_score=overall_score,
        current_level=current_level,
        confidence=1.0 if model_version == "rules-v1" else 0.85,
        blocking_gaps=all_gaps,
        recommended_actions=all_actions,
        dimension_scores=dim_results,
        model_version=model_version,
        prompt_version=prompt_version,
    )

    # Update dataset denormalized fields
    dataset.readiness_score = overall_score
    dataset.readiness_level = current_level
    db.flush()

    return assessment


# ---------------------------------------------------------------------------
# LLM Enhancement
# ---------------------------------------------------------------------------

READINESS_SYSTEM_PROMPT = """Bạn là chuyên gia đánh giá AI-readiness cho dữ liệu của một công ty e-commerce. Nhiệm vụ của bạn là đánh giá xem một dataset có sẵn sàng để đưa vào AI/ML pipeline hay không.

Đánh giá dựa trên 2 khía cạnh:
1. Semantic completeness (Understandable): Metadata có đủ nghĩa để AI/ML engineer hiểu không?
2. AI usability (Safe): Dataset có rủi ro gì khi đưa vào model training không?

Quy tắc:
- Viết đánh giá bằng tiếng Việt
- Chỉ dựa trên metadata được cung cấp
- Đề xuất hành động cụ thể, khả thi"""

READINESS_JSON_SCHEMA = {
    "name": "readiness_assessment_result",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "understandable_assessment": {"type": "string"},
            "safe_assessment": {"type": "string"},
            "additional_gaps": {"type": "array", "items": {"type": "string"}},
            "additional_actions": {"type": "array", "items": {"type": "string"}},
            "overall_comment": {"type": "string"},
        },
        "required": ["understandable_assessment", "safe_assessment", "additional_gaps", "additional_actions", "overall_comment"],
        "additionalProperties": False,
    },
}


def _llm_enhance_readiness(dataset: Dataset, columns: list, lineage_count: int) -> dict | None:
    """Call OpenAI to get LLM-enhanced readiness assessment. Returns None if unavailable."""
    from app.ai.clients.openai_client import call_structured
    from app.core.config import settings

    if not settings.OPENAI_API_KEY:
        return None

    columns_json = json.dumps(
        [{"column_name": c.column_name, "data_type": c.data_type, "nullable": c.nullable, "description": c.description or ""} for c in columns],
        ensure_ascii=False,
    )

    owner_name = dataset.owner.name if dataset.owner else "Chưa có owner"
    sensitivity = dataset.sensitivity_level or "Chưa phân loại"
    lineage_info = f"Có {lineage_count} lineage edge(s)" if lineage_count > 0 else "Chưa có lineage"

    user_prompt = f"""Đánh giá AI-readiness cho dataset sau:

**Dataset**: {dataset.name}
**Source system**: {dataset.source_system}
**Business description**: {dataset.business_description or "Chưa có"}
**Owner**: {owner_name}
**Sensitivity level**: {sensitivity}
**Lineage**: {lineage_info}

**Schema** ({len(columns)} cột):
{columns_json}

Trả về kết quả theo đúng JSON schema đã định nghĩa."""

    return call_structured(
        system_prompt=READINESS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        json_schema=READINESS_JSON_SCHEMA,
        model="gpt-4o-mini",  # cheaper model sufficient for readiness enhancement
        temperature=0.3,
    )
