from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON
from sqlalchemy.orm import relationship

from app.core.database import Base


class PolicyRule(Base):
    __tablename__ = "policy_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)  # internal rule key, e.g. missing_owner_for_sensitive
    label = Column(String(200), nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    severity = Column(String(30), nullable=True)  # optional override
    params = Column(JSON, nullable=True)
    updated_by = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
