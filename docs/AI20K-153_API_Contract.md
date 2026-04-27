# AI20K-153 API Contract

Pydantic schemas cho toàn bộ API responses và requests. Backend implement đúng shape này, frontend code theo shape này.

Kiến trúc và DB schema → xem [Architecture.md](AI20K-153_Architecture.md). ER diagram → xem [ER_Diagram.md](AI20K-153_ER_Diagram.md).

---

## 1. Conventions

- **Pagination**: offset-based `?page=1&page_size=20` (default page_size = 20)
- **Dates**: ISO 8601 (`2026-04-10T14:30:00Z`)
- **IDs**: integer auto-increment
- **Enums**: string literals
- **Nullable fields**: `None` / không có trong response nếu chưa có giá trị
- **API prefix**: `/api/v1`

---

## 2. Enums

```python
from enum import Enum

class SensitivityLabel(str, Enum):
    public = "public"
    internal = "internal"
    confidential = "confidential"
    restricted = "restricted"

class PersonalDataCategory(str, Enum):
    """ISO/IEC 27701:2019 personal data categorisation."""
    none = "none"                              # No personal data
    personal_data = "personal_data"            # Standard PII — §7.3 (name, email, phone, DoB, IP…)
    sensitive_personal_data = "sensitive_personal_data"  # Special categories — §7.4 (health, biometric, criminal…)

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
```

---

## 3. Shared Schemas

```python
from pydantic import BaseModel
from datetime import datetime
from typing import Generic, TypeVar

T = TypeVar("T")

class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int

class OwnerTeam(BaseModel):
    id: int
    name: str                        # e.g. "commerce-ops"
    type: str                        # "team" | "department" | "individual"
    department: str | None = None
```

---

## 4. Core Response Schemas

### 4.1. ColumnSchema

```python
class ColumnSchema(BaseModel):
    id: int
    column_name: str
    data_type: str
    nullable: bool
    description: str | None = None
    sample_hint: str | None = None
```

### 4.2. SensitivityResult

Kết quả phân loại theo ISO/IEC 27001:2022 A.5.12/A.5.13, 27701:2019, 38505-1:2017.

```python
class SensitivityResult(BaseModel):
    id: int
    label: SensitivityLabel
    confidence: float                          # 0.0 - 1.0
    explanation: str                           # Vietnamese, đề cập tiêu chuẩn ISO
    evidence: list[str]                        # Vietnamese
    model_version: str                         # e.g. "gpt-4o-mini" or "rules-v1"
    prompt_version: str                        # e.g. "classification-v2" or "rules-v1"
    review_status: ReviewStatus
    reviewed_by: int | None = None             # user_id của reviewer
    classified_at: datetime
    # ISO compliance fields (nullable — có thể None cho records cũ)
    personal_data_category: PersonalDataCategory | None = None  # ISO/IEC 27701:2019
    iso_controls: list[str] | None = None      # e.g. ["ISO/IEC 27001:2022 A.5.12", "ISO/IEC 27701:2019 §7.4"]
    applicable_regulations: list[str] | None = None  # e.g. ["GDPR", "PDPA", "PCI-DSS", "HIPAA"]
    handling_instructions: str | None = None   # ISO/IEC 27002:2022 A.5.13 — hướng dẫn xử lý dữ liệu
```

**Mapping `personal_data_category` → `applicable_regulations`:**

| `label` | `personal_data_category` | `applicable_regulations` |
|---------|-------------------------|--------------------------|
| any | `none` | `[]` (trừ restricted → `["PCI-DSS"]`) |
| any | `personal_data` | `["GDPR", "PDPA"]` |
| confidential | `sensitive_personal_data` | `["GDPR", "PDPA", "HIPAA"]` |
| restricted | `sensitive_personal_data` | `["GDPR", "PDPA", "HIPAA", "PCI-DSS"]` |

**Mapping `label` → `iso_controls`:**

| `label` | `personal_data_category` | `iso_controls` |
|---------|-------------------------|----------------|
| public | any | `["ISO/IEC 27001:2022 A.5.12"]` |
| internal | any | `[A.5.12, A.5.13]` |
| confidential | none | `[A.5.12, A.5.13, ISO/IEC 38505-1:2017]` |
| confidential | personal_data | `[A.5.12, A.5.13, 38505-1, ISO/IEC 27701:2019 §6.15]` |
| confidential/restricted | sensitive_personal_data | `[A.5.12, A.5.13, 38505-1, §6.15, ISO/IEC 27701:2019 §7.4]` |

### 4.3. ReadinessDimensionScore

```python
class ReadinessDimensionScore(BaseModel):
    dimension_name: str              # findable|understandable|accessible|trustworthy|safe
    score: float                     # 0 - 100
    explanation: str                 # Vietnamese
```

### 4.4. ReadinessResult

```python
class ReadinessResult(BaseModel):
    id: int
    overall_score: float             # 0 - 100
    current_level: ReadinessLevel
    confidence: float                # 0.0 - 1.0
    dimension_scores: list[ReadinessDimensionScore]
    blocking_gaps: list[str]         # Vietnamese
    recommended_actions: list[str]   # Vietnamese
    model_version: str
    prompt_version: str
    review_status: ReviewStatus
    reviewed_by: int | None = None
    assessed_at: datetime
```

### 4.5. LineageEdge

```python
class LineageEdge(BaseModel):
    id: int
    source_dataset_id: int | None = None
    source_dataset_name: str | None = None   # denormalized for display
    source_system: str
    source_reference: str | None = None      # freeform ID for external sources
    target_dataset_id: int
    target_dataset_name: str | None = None   # denormalized for display
    edge_type: str                           # derived|copied|aggregated|filtered
    confidence: float | None = None
    created_at: datetime
```

### 4.6. DatasetSummary

Dùng cho list page (`GET /api/v1/datasets`).

```python
class DatasetSummary(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    business_description: str | None = None
    source_system: str
    owner: OwnerTeam | None = None
    sensitivity_level: SensitivityLabel | None = None
    readiness_level: ReadinessLevel | None = None
    readiness_score: float | None = None
    tags: list[str]
    status: DatasetStatus
    updated_at: datetime
```

### 4.7. DatasetDetail

Dùng cho detail page (`GET /api/v1/datasets/{id}`). **Embed tất cả** — FE chỉ cần 1 API call.

```python
class DatasetDetail(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    business_description: str | None = None
    source_system: str
    owner: OwnerTeam | None = None
    tags: list[str]
    status: DatasetStatus
    # Schema
    columns: list[ColumnSchema]
    # AI results (latest)
    sensitivity: SensitivityResult | None = None
    readiness: ReadinessResult | None = None
    # Lineage
    lineage_incoming: list[LineageEdge]    # edges where this dataset is target
    lineage_outgoing: list[LineageEdge]    # edges where this dataset is source
    # Timestamps
    last_scanned_at: datetime | None = None
    last_reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
```

### 4.8. DashboardMetrics

Dùng cho governance dashboard (`GET /api/v1/dashboard`).

```python
class DashboardMetrics(BaseModel):
    total_datasets: int
    datasets_by_source: dict[str, int]              # {"OMS": 5, "CRM": 4, ...}
    datasets_by_sensitivity: dict[str, int]          # {"public": 2, "confidential": 5, ...}
    datasets_by_readiness_level: dict[str, int]      # {"findable": 3, "understandable": 5, ...}
    avg_readiness_score: float | None = None
    datasets_missing_description: int
    datasets_missing_owner: int
    datasets_pending_review: int
    recent_violations_count: int
```

### 4.9. ImportJobResult

Dùng cho import status (`GET /api/v1/imports/{id}`).

```python
class ImportJobResult(BaseModel):
    id: int
    filename: str
    status: ImportJobStatus
    total_rows: int
    processed_rows: int
    errors: list[ImportError] | None = None
    created_at: datetime
    completed_at: datetime | None = None

class ImportError(BaseModel):
    row: int
    message: str
```

---

## 5. Request Schemas

### 5.1. Import

```python
class DatasetImportRequest(BaseModel):
    """Multipart form: datasets_file (CSV) + columns_file (CSV)"""
    # Handled via UploadFile, not Pydantic body
    pass
```

Import endpoint nhận 2 file CSV qua multipart form:
- `datasets_file`: file CSV theo format [sample_datasets.csv](sample_datasets.csv)
- `columns_file`: file CSV theo format [sample_columns.csv](sample_columns.csv)

### 5.2. Dataset Update

```python
class DatasetUpdateRequest(BaseModel):
    description: str | None = None
    owner_id: int | None = None
    tags: list[str] | None = None
    status: DatasetStatus | None = None
```

### 5.3. Sensitivity Review

```python
class SensitivityReviewRequest(BaseModel):
    classification_id: int
    review_status: ReviewStatus          # approved | rejected
    override_label: SensitivityLabel | None = None   # if reviewer disagrees with AI
    comment: str | None = None
```

### 5.4. Readiness Review

```python
class ReadinessReviewRequest(BaseModel):
    assessment_id: int
    review_status: ReviewStatus
    comment: str | None = None
```

---

## 6. Endpoint → Schema Mapping

### Catalog

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| GET | `/api/v1/datasets` | query: `?page=1&page_size=20&source_system=OMS&sensitivity=confidential&readiness=findable&owner_id=1&tag=orders&q=keyword` | `PaginatedResponse[DatasetSummary]` |
| GET | `/api/v1/datasets/{id}` | — | `DatasetDetail` |
| POST | `/api/v1/datasets/import` | multipart: datasets_file + columns_file | `ImportJobResult` |
| PATCH | `/api/v1/datasets/{id}` | `DatasetUpdateRequest` | `DatasetDetail` |

### Search

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| GET | `/api/v1/search?q=...` | query: `?q=keyword&page=1&page_size=20` | `PaginatedResponse[DatasetSummary]` |
| GET | `/api/v1/filters` | — | `FilterOptions` (source_systems, owners, sensitivity_levels, readiness_levels, tags) |

### AI Jobs

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| POST | `/api/v1/ai/enrich/{dataset_id}` | — | `{ job_id: int, status: string }` |
| POST | `/api/v1/ai/classify/{dataset_id}` | — | `{ job_id: int, status: string }` |
| POST | `/api/v1/ai/assess-readiness/{dataset_id}` | — | `{ job_id: int, status: string }` |

### Readiness

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| GET | `/api/v1/datasets/{id}/readiness` | — | `ReadinessResult` |
| POST | `/api/v1/datasets/{id}/readiness/review` | `ReadinessReviewRequest` | `ReadinessResult` |

### Governance

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| GET | `/api/v1/dashboard` | — | `DashboardMetrics` |
| GET | `/api/v1/violations` | query: `?page=1&page_size=20&severity=high` | `PaginatedResponse[PolicyViolation]` |
| POST | `/api/v1/datasets/{id}/sensitivity/review` | `SensitivityReviewRequest` | `SensitivityResult` |

### Auth

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| POST | `/api/v1/auth/login` | `{ email: string, password: string }` | `{ access_token: string, token_type: "bearer", user: UserInfo }` |
| GET | `/api/v1/auth/me` | — | `UserInfo` |

### Import Jobs

| Method | Endpoint | Request | Response |
|--------|----------|---------|----------|
| GET | `/api/v1/imports/{id}` | — | `ImportJobResult` |

---

## 7. Supplementary Schemas

```python
class FilterOptions(BaseModel):
    source_systems: list[str]
    owners: list[OwnerTeam]
    sensitivity_levels: list[str]
    readiness_levels: list[str]
    tags: list[str]

class PolicyViolation(BaseModel):
    id: int
    dataset_id: int
    dataset_name: str
    violation_type: str
    severity: str                    # low|medium|high|critical
    message: str
    status: str                      # open|resolved|dismissed
    created_at: datetime

class UserInfo(BaseModel):
    id: int
    email: str
    full_name: str
    roles: list[str]                 # ["admin", "data_steward", "viewer"]
    is_active: bool
```
