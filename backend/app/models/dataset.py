from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    business_description = Column(Text, nullable=True)
    source_system = Column(String(50), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("owners.id"), nullable=True)
    sensitivity_level = Column(String(30), nullable=True)
    readiness_level = Column(String(30), nullable=True)
    readiness_score = Column(Float, nullable=True)
    status = Column(String(30), nullable=False, default="draft")
    last_scanned_at = Column(DateTime(timezone=True), nullable=True)
    last_llm_evaluated_at = Column(DateTime(timezone=True), nullable=True)
    last_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    owner = relationship("Owner", back_populates="datasets")
    columns = relationship("DatasetColumn", back_populates="dataset", cascade="all, delete-orphan")
    tags = relationship("DatasetTag", back_populates="dataset", cascade="all, delete-orphan")
    sensitivity_classifications = relationship("SensitivityClassification", back_populates="dataset")
    readiness_assessments = relationship("ReadinessAssessment", back_populates="dataset")
    enrichment = relationship("DatasetEnrichment", back_populates="dataset", cascade="all, delete-orphan", uselist=False)
    lineage_as_target = relationship("LineageEdge", foreign_keys="LineageEdge.target_dataset_id", back_populates="target_dataset")
    lineage_as_source = relationship("LineageEdge", foreign_keys="LineageEdge.source_dataset_id", back_populates="source_dataset")
    policy_violations = relationship("PolicyViolation", back_populates="dataset")


class DatasetColumn(Base):
    __tablename__ = "dataset_columns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    column_name = Column(String(255), nullable=False)
    data_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    nullable = Column(Boolean, nullable=False, default=True)
    sample_hint = Column(String(500), nullable=True)

    dataset = relationship("Dataset", back_populates="columns")


class DatasetTag(Base):
    __tablename__ = "dataset_tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    tag = Column(String(100), nullable=False)

    dataset = relationship("Dataset", back_populates="tags")
