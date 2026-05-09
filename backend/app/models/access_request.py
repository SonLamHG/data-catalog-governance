from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class AccessRequest(Base):
    __tablename__ = "access_requests"
    __table_args__ = (
        CheckConstraint(
            "urgency IN ('low','medium','high')",
            name="ck_access_request_urgency",
        ),
        CheckConstraint(
            "status IN ('pending','approved','rejected')",
            name="ck_access_request_status",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    requester_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = Column(Text, nullable=False)
    intended_use = Column(Text, nullable=False)
    urgency = Column(String(10), nullable=False, default="medium")
    status = Column(String(10), nullable=False, default="pending")
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    dataset = relationship("Dataset", foreign_keys=[dataset_id])
    requester = relationship("User", foreign_keys=[requester_id])
    resolver = relationship("User", foreign_keys=[resolved_by])
