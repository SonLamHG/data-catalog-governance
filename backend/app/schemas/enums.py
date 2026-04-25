from enum import Enum


class SensitivityLabel(str, Enum):
    public = "public"
    internal = "internal"
    confidential = "confidential"
    restricted = "restricted"


class ReadinessLevel(str, Enum):
    not_assessed = "not_assessed"
    findable = "findable"
    understandable = "understandable"
    accessible = "accessible"
    trustworthy = "trustworthy"
    safe = "safe"


class ReviewStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class PersonalDataCategory(str, Enum):
    none = "none"
    personal_data = "personal_data"                     # ISO/IEC 27701:2019 §7.3 — standard PII
    sensitive_personal_data = "sensitive_personal_data"  # ISO/IEC 27701:2019 §7.4 — special categories


class DatasetStatus(str, Enum):
    draft = "draft"
    active = "active"
    archived = "archived"


class ImportJobStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class LineageEdgeType(str, Enum):
    """OpenLineage-aligned dataset-level transformation type."""
    derived = "derived"
    copied = "copied"
    aggregated = "aggregated"
    filtered = "filtered"
    joined = "joined"
    unioned = "unioned"
    transformed = "transformed"


class ColumnTransformationType(str, Enum):
    """OpenLineage columnLineageFacet transformationType (lowercase for consistency)."""
    identity = "identity"
    transformation = "transformation"
    aggregation = "aggregation"
    join = "join"
    filter = "filter"
