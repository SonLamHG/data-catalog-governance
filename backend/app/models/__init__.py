# Import all models so Alembic can detect them
from app.models.dataset import Dataset, DatasetColumn, DatasetTag  # noqa: F401
from app.models.enrichment import DatasetEnrichment  # noqa: F401
from app.models.governance import AuditLog, PolicyViolation  # noqa: F401
from app.models.lineage import ColumnLineageEdge, LineageEdge  # noqa: F401
from app.models.operations import AIJobRun, ImportJob  # noqa: F401
from app.models.owner import Owner  # noqa: F401
from app.models.readiness import ReadinessAssessment, ReadinessDimensionScore  # noqa: F401
from app.models.dataset_source import DatasetSourceConnection  # noqa: F401
from app.models.dpia import DPIAAssessment  # noqa: F401
from app.models.snapshot import ProfilingSnapshot  # noqa: F401
from app.models.readiness_v2 import (  # noqa: F401
    ReadinessAssessmentV2,
    ReadinessEvidence,
    ReadinessMeasure,
    ReadinessMeasureResult,
    ReadinessProfile,
)
from app.models.access_request import AccessRequest  # noqa: F401
from app.models.sensitivity import SensitivityClassification  # noqa: F401
from app.models.user import Role, User  # noqa: F401
from app.models.ai_usage_log import AIUsageLog  # noqa: F401
