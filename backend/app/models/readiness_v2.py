"""SQLAlchemy ORM models for AI-Readiness v2 (ISO/IEC 5259-aligned).

Tables created in migration e1f2a3b4c5d6_readiness_v2_tables.
Runs in parallel with legacy ReadinessAssessment until Phase 5 cutover.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class ReadinessProfile(Base):
    __tablename__ = "readiness_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(50), nullable=False, unique=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    pillar_weights = Column(JSONB, nullable=False)  # {"A": 0.3, "B": 0.2, ...}
    measure_weights = Column(JSONB, nullable=False)  # {"completeness.record": 1.5, ...}
    is_default = Column(Boolean, default=False, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    assessments = relationship("ReadinessAssessmentV2", back_populates="profile")


class ReadinessMeasure(Base):
    __tablename__ = "readiness_measures"
    __table_args__ = (
        CheckConstraint("pillar IN ('A','B','C','D','E')", name="ck_readiness_measures_pillar"),
        CheckConstraint(
            "method IN ('computed','asserted','inferred')",
            name="ck_readiness_measures_method",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(100), nullable=False, unique=True)
    pillar = Column(String(1), nullable=False, index=True)
    name_vi = Column(String(200), nullable=False)
    name_en = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    method = Column(String(20), nullable=False)
    unit = Column(String(50), nullable=True)
    tier_thresholds = Column(JSONB, nullable=True)  # {"1": 20, "2": 50, ...}
    is_hard_veto = Column(Boolean, default=False, nullable=False)
    veto_condition = Column(JSONB, nullable=True)
    compliance_tags = Column(ARRAY(Text), nullable=True)
    active = Column(Boolean, default=True, nullable=False)

    results = relationship("ReadinessMeasureResult", back_populates="measure")


class ReadinessAssessmentV2(Base):
    __tablename__ = "readiness_assessments_v2"
    __table_args__ = (
        CheckConstraint("tier >= 0 AND tier <= 5", name="ck_assessments_v2_tier_range"),
        CheckConstraint(
            "state IN ('draft','computed','reviewed','certified','rejected','in_use','expired','re_certify_required')",
            name="ck_assessments_v2_state",
        ),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    profile_id = Column(Integer, ForeignKey("readiness_profiles.id"), nullable=False)
    tier = Column(SmallInteger, nullable=False)
    score = Column(Numeric(5, 2), nullable=False)
    veto_failed = Column(JSONB, nullable=True)
    pillar_scores = Column(JSONB, nullable=False)
    state = Column(String(20), default="computed", nullable=False)
    certified_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    certified_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    computed_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    computed_by = Column(String(50), nullable=True)

    profile = relationship("ReadinessProfile", back_populates="assessments")
    certifier = relationship("User")
    measure_results = relationship(
        "ReadinessMeasureResult",
        back_populates="assessment",
        cascade="all, delete-orphan",
    )


class ReadinessMeasureResult(Base):
    __tablename__ = "readiness_measure_results"
    __table_args__ = (
        UniqueConstraint("assessment_id", "measure_id", name="uq_measure_result_per_assessment"),
        CheckConstraint("tier >= 0 AND tier <= 5", name="ck_measure_results_tier_range"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    assessment_id = Column(
        BigInteger,
        ForeignKey("readiness_assessments_v2.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    measure_id = Column(Integer, ForeignKey("readiness_measures.id"), nullable=False)
    tier = Column(SmallInteger, nullable=False)
    score = Column(Numeric(5, 2), nullable=False)
    raw_value = Column(JSONB, nullable=True)
    evidence = Column(JSONB, nullable=True)
    method_used = Column(String(20), nullable=True)
    computed_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    assessment = relationship("ReadinessAssessmentV2", back_populates="measure_results")
    measure = relationship("ReadinessMeasure", back_populates="results")
    evidence_attachments = relationship("ReadinessEvidence", back_populates="measure_result")


class ReadinessEvidence(Base):
    __tablename__ = "readiness_evidence"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    measure_result_id = Column(
        BigInteger,
        ForeignKey("readiness_measure_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_type = Column(String(50), nullable=False)  # document | scan_report | external_ref
    url = Column(Text, nullable=True)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    uploaded_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    metadata_json = Column(JSONB, nullable=True)

    measure_result = relationship("ReadinessMeasureResult", back_populates="evidence_attachments")
    uploader = relationship("User")
