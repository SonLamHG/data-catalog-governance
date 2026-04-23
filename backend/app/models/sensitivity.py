from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class SensitivityClassification(Base):
    __tablename__ = "sensitivity_classifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False, index=True)
    label = Column(String(30), nullable=False)  # public|internal|confidential|restricted
    confidence = Column(Float, nullable=False)
    explanation = Column(Text, nullable=False)
    evidence_json = Column(JSONB, nullable=True)
    # ISO/IEC 27701:2019 — personal data categorisation
    personal_data_category = Column(String(30), nullable=True)
    # ISO/IEC 27001:2022 / 27701:2019 / 38505-1:2017 — applicable controls
    iso_controls = Column(JSONB, nullable=True)
    # Applicable regulatory frameworks (GDPR, PDPA, PCI-DSS, HIPAA, …)
    applicable_regulations = Column(JSONB, nullable=True)
    # ISO/IEC 27002:2022 A.5.13 — handling instructions per classification level
    handling_instructions = Column(Text, nullable=True)
    model_version = Column(String(100), nullable=False)
    prompt_version = Column(String(100), nullable=False)
    review_status = Column(String(30), nullable=False, default="pending")
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    classified_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    dataset = relationship("Dataset", back_populates="sensitivity_classifications")
    reviewer = relationship("User")
