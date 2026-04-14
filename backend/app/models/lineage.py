from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base


class LineageEdge(Base):
    __tablename__ = "lineage_edges"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=True)  # NULL if external source
    source_system = Column(String(100), nullable=False)
    source_reference = Column(String(255), nullable=True)  # freeform ID for external sources
    target_dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False)
    edge_type = Column(String(50), nullable=False, default="derived")  # derived|copied|aggregated|filtered
    confidence = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    source_dataset = relationship("Dataset", foreign_keys=[source_dataset_id], back_populates="lineage_as_source")
    target_dataset = relationship("Dataset", foreign_keys=[target_dataset_id], back_populates="lineage_as_target")
