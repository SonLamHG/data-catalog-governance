"""AI Sensitivity Classification Service — STUB for Person 3 to implement.

Input: dataset with columns + business_description
Output: {label, confidence, explanation, evidence}

Reference:
  - Prompt template: docs/AI20K-153_Prompt_Templates.md §3
  - Output schema: docs/AI20K-153_API_Contract.md §4.2 SensitivityResult
  - AI architecture: docs/AI20K-153_Architecture.md §7.4
  - Classification flow: docs/AI20K-153_Architecture.md §7.4 (sensitivity diagram)
"""

from sqlalchemy.orm import Session

from app.models.dataset import Dataset


def classify_sensitivity(db: Session, dataset_id: int) -> dict:
    """Classify dataset sensitivity using hybrid rules + LLM.

    Person 3: implement this function.

    Steps:
      1. Load dataset + columns + business_description from DB
      2. Run rules pre-check (PII signals: email, phone, card_last4, etc.)
      3. Build prompt payload
      4. Call OpenAI GPT with structured output
      5. Parse response
      6. Merge rules + model output
      7. Create SensitivityClassification record in DB
      8. Update dataset.sensitivity_level
      9. If confidence < 0.7, set review_status = "pending"

    Returns:
        dict with keys: label, confidence, explanation, evidence
    """
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    # TODO: implement hybrid rules + LLM classification
    raise NotImplementedError(
        "classification_service.classify_sensitivity() not yet implemented. "
        "See docs/AI20K-153_Prompt_Templates.md §3 for prompt template."
    )
