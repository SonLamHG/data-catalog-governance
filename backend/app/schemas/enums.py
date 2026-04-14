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


class DatasetStatus(str, Enum):
    draft = "draft"
    active = "active"
    archived = "archived"


class ImportJobStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"
