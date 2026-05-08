"""SQLAlchemy ORM for dataset_source_connections.

Phase 1: Postgres-only. dsn stored plaintext (Phase 5 will move to vault).
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship

from app.core.database import Base


class DatasetSourceConnection(Base):
    __tablename__ = "dataset_source_connections"
    __table_args__ = (
        UniqueConstraint("dataset_id", name="uq_source_connection_per_dataset"),
        CheckConstraint(
            "connector_type IN ('postgres','snowflake','bigquery','s3','none')",
            name="ck_source_connector_type",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    connector_type = Column(String(30), nullable=False)
    # Phase 4: `dsn` is legacy plaintext; new rows write `dsn_ref` (a secret
    # store reference like `local:postgresql://...` or `fernet:gAAAA...`).
    # `dsn` stays nullable for backward-compat reads + backfill window.
    dsn = Column(Text, nullable=True)
    dsn_ref = Column(Text, nullable=True)
    source_table = Column(String(255), nullable=False)
    primary_key_columns = Column(ARRAY(Text), nullable=True)
    mandatory_columns = Column(ARRAY(Text), nullable=True)
    freshness_column = Column(String(100), nullable=True)
    freshness_sla_days = Column(Integer, nullable=True)
    sample_size_cap = Column(Integer, default=100_000, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    # Phase 2 health tracking — populated by health_check + auto-set on resync.
    last_health_check_at = Column(DateTime(timezone=True), nullable=True)
    last_health_status = Column(String(30), nullable=True)  # ok|failed|unauthorized|timeout
    last_health_error = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    dataset = relationship("Dataset")
