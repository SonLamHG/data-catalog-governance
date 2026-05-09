from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class DatasetEnrichment(Base):
    __tablename__ = "dataset_enrichments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False, index=True, unique=True)
    business_description = Column(Text, nullable=True)
    tags_json = Column(JSONB, nullable=True)  # list of suggested tags
    suggested_owner_team = Column(String(255), nullable=True)
    use_case_summary = Column(Text, nullable=True)
    full_metadata_json = Column(JSONB, nullable=True)  # complete metadata output from metadata_service
    model_version = Column(String(100), nullable=False, default="gpt-4o")
    prompt_version = Column(String(100), nullable=False, default="enrichment-v1")
    enriched_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    dataset = relationship("Dataset", back_populates="enrichment")
