"""AI Metadata Enrichment Service.

Input: dataset with columns from DB
Output: {business_description, tags, suggested_owner_team, use_case_summary}

Reference:
  - Prompt template: docs/AI20K-153_Prompt_Templates.md §2
  - Output schema: docs/AI20K-153_API_Contract.md (enrichment fields in DatasetDetail)
  - AI architecture: docs/AI20K-153_Architecture.md §7
"""

from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetTag
from app.services.metadata_service import generate_enrichment


def enrich_dataset(db: Session, dataset_id: int) -> dict:
    """Enrich dataset metadata using the AI prompt template.

    Returns:
        dict with keys: business_description, tags, suggested_owner_team, use_case_summary
    """
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    columns = list(dataset.columns)
    enrichment = generate_enrichment(dataset, columns, db=db)

    dataset.business_description = enrichment["business_description"]

    existing_tags = {tag.tag for tag in dataset.tags}
    new_tags = {tag.strip() for tag in enrichment.get("tags", []) if isinstance(tag, str) and tag.strip()}
    if new_tags:
        merged_tags = sorted(existing_tags | new_tags)
        db.query(DatasetTag).filter(DatasetTag.dataset_id == dataset.id).delete()
        for tag in merged_tags:
            db.add(DatasetTag(dataset_id=dataset.id, tag=tag))
        db.flush()

    return enrichment
