"""ORM for profiling_snapshots."""
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class ProfilingSnapshot(Base):
    __tablename__ = "profiling_snapshots"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    assessment_id = Column(BigInteger, ForeignKey("readiness_assessments_v2.id", ondelete="SET NULL"), nullable=True)
    total_rows = Column(BigInteger, nullable=False)
    sample_size = Column(Integer, nullable=False)
    column_stats = Column(JSONB, nullable=False)
    is_baseline = Column(Boolean, default=False, nullable=False)
    baseline_promoted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    baseline_promoted_at = Column(DateTime(timezone=True), nullable=True)
    baseline_promote_reason = Column(Text, nullable=True)
    captured_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    dataset = relationship("Dataset")
    promoter = relationship("User")
