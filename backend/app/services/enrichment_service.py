"""AI Metadata Enrichment Service — STUB for Person 3 to implement.

Input: dataset with columns from DB
Output: {business_description, tags, suggested_owner_team, use_case_summary}

Reference:
  - Prompt template: docs/AI20K-153_Prompt_Templates.md §2
  - Output schema: docs/AI20K-153_API_Contract.md (enrichment fields in DatasetDetail)
  - AI architecture: docs/AI20K-153_Architecture.md §7
"""

from sqlalchemy.orm import Session

from app.models.dataset import Dataset


def enrich_dataset(db: Session, dataset_id: int) -> dict:
    """Enrich dataset metadata using LLM.

    Person 3: implement this function.

    Steps:
      1. Load dataset + columns from DB
      2. Build prompt payload (dataset_name, source_system, columns JSON)
      3. Call OpenAI GPT with structured output
      4. Parse response via ai/parsers/output_parser.py
      5. Update dataset.business_description, tags
      6. Return enrichment result dict

    Returns:
        dict with keys: business_description, tags, suggested_owner_team, use_case_summary
    """
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    # TODO: implement LLM call
    raise NotImplementedError(
        "enrichment_service.enrich_dataset() not yet implemented. "
        "See docs/AI20K-153_Prompt_Templates.md §2 for prompt template."
    )
