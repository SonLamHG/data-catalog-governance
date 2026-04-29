"""DPIA (Data Protection Impact Assessment) ORM."""
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship

from app.core.database import Base


class DPIAAssessment(Base):
    __tablename__ = "dpia_assessments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','approved','rejected','expired')",
            name="ck_dpia_status",
        ),
        CheckConstraint(
            "legal_basis IN ('consent','contract','legal_obligation','vital_interest','public_task','legitimate_interest')",
            name="ck_dpia_legal_basis",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    purpose = Column(Text, nullable=False)
    legal_basis = Column(String(50), nullable=False)
    data_subjects = Column(ARRAY(Text), nullable=True)
    data_categories = Column(ARRAY(Text), nullable=True)
    risks = Column(Text, nullable=True)
    mitigations = Column(Text, nullable=True)
    retention_days = Column(Integer, nullable=True)
    status = Column(String(20), default="draft", nullable=False)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    rejection_reason = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    dataset = relationship("Dataset")
    submitter = relationship("User", foreign_keys=[submitted_by])
    approver = relationship("User", foreign_keys=[approved_by])
