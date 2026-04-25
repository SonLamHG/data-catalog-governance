from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class LineageEdge(Base):
    """Dataset-level lineage edge (OpenLineage-aligned).

    Maps to OpenLineage RunEvent inputs/outputs:
      - source/target dataset → OpenLineage Dataset
      - job_namespace + job_name → OpenLineage Job
      - run_id → OpenLineage runId
      - created_by_id → PROV Agent (audit)
      - transformation_sql → sqlFacet
      - facets → extensible OpenLineage facets (ownership, custom, parent_job_id)
    """

    __tablename__ = "lineage_edges"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=True, index=True)
    source_system = Column(String(100), nullable=False, index=True)
    source_reference = Column(String(255), nullable=True)
    target_dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False, index=True)
    edge_type = Column(String(50), nullable=False, default="derived")
    confidence = Column(Float, nullable=True)

    # OpenLineage Job/Run context (denormalized in MVP — see plan §4.3)
    run_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    job_namespace = Column(String(100), nullable=True)
    job_name = Column(String(150), nullable=True, index=True)

    # PROV Agent — who created this edge
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # OpenLineage sqlFacet equivalent
    transformation_sql = Column(Text, nullable=True)

    # Extensible OpenLineage facets (ownership, dataQuality, parent_job_id, custom)
    facets = Column(JSONB, nullable=False, default=dict, server_default="{}")

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    source_dataset = relationship("Dataset", foreign_keys=[source_dataset_id], back_populates="lineage_as_source")
    target_dataset = relationship("Dataset", foreign_keys=[target_dataset_id], back_populates="lineage_as_target")
    created_by = relationship("User", foreign_keys=[created_by_id])
    column_mappings = relationship(
        "ColumnLineageEdge", back_populates="lineage_edge", cascade="all, delete-orphan"
    )


class ColumnLineageEdge(Base):
    """Column-level lineage — maps to OpenLineage columnLineageFacet.

    A column edge attaches to a parent dataset-level `LineageEdge` and describes
    how a single target column derives from one source column (or external field).
    Multiple `ColumnLineageEdge` rows may share the same `lineage_edge_id`.
    """

    __tablename__ = "column_lineage_edges"

    id = Column(Integer, primary_key=True, autoincrement=True)
    lineage_edge_id = Column(
        Integer,
        ForeignKey("lineage_edges.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_column_id = Column(Integer, ForeignKey("dataset_columns.id"), nullable=True, index=True)
    source_field_name = Column(String(150), nullable=True)
    target_column_id = Column(
        Integer, ForeignKey("dataset_columns.id"), nullable=False, index=True
    )
    transformation_type = Column(String(30), nullable=False, default="identity")
    transformation_description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    lineage_edge = relationship("LineageEdge", back_populates="column_mappings")
    source_column = relationship("DatasetColumn", foreign_keys=[source_column_id])
    target_column = relationship("DatasetColumn", foreign_keys=[target_column_id])
