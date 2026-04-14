from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class ReadinessAssessment(Base):
    __tablename__ = "readiness_assessments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False, index=True)
    overall_score = Column(Float, nullable=False)
    current_level = Column(String(30), nullable=False)  # findable|understandable|accessible|trustworthy|safe
    confidence = Column(Float, nullable=False, default=1.0)
    blocking_gaps_json = Column(JSONB, nullable=True)
    recommended_actions_json = Column(JSONB, nullable=True)
    model_version = Column(String(100), nullable=False, default="rules-v1")
    prompt_version = Column(String(100), nullable=False, default="rules-v1")
    review_status = Column(String(30), nullable=False, default="pending")
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    assessed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    dataset = relationship("Dataset", back_populates="readiness_assessments")
    reviewer = relationship("User")
    dimension_scores = relationship("ReadinessDimensionScore", back_populates="assessment", cascade="all, delete-orphan")


class ReadinessDimensionScore(Base):
    __tablename__ = "readiness_dimension_scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    readiness_assessment_id = Column(Integer, ForeignKey("readiness_assessments.id", ondelete="CASCADE"), nullable=False)
    dimension_name = Column(String(50), nullable=False)  # findable|understandable|accessible|trustworthy|safe
    score = Column(Float, nullable=False)
    explanation = Column(Text, nullable=True)

    assessment = relationship("ReadinessAssessment", back_populates="dimension_scores")
