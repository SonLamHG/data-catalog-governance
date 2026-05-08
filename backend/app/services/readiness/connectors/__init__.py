"""Source connectors — abstract over the actual data store backing a dataset.

Phase 1: Postgres only.
Phase 4+: snowflake, bigquery, s3, push-agent.

Pattern: each connector implements `Connector` protocol and registers itself
via `get_connector(connector_type)` factory. Profiling job is connector-agnostic.
"""
from app.services.readiness.connectors.base import (
    ColumnStats,
    Connector,
    ConnectorError,
    DiscoveredColumn,
    SampleResult,
    get_connector,
)

__all__ = [
    "Connector",
    "ConnectorError",
    "ColumnStats",
    "DiscoveredColumn",
    "SampleResult",
    "get_connector",
]
