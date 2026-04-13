# AI20K-153 ER Diagram

Sơ đồ quan hệ thực thể cho toàn bộ database schema. Chi tiết từng bảng xem [Architecture.md §6](AI20K-153_Architecture.md).

## Database Schema

```mermaid
erDiagram
    %% ========== AUTH ==========
    users {
        int id PK
        varchar email UK
        varchar password_hash
        varchar full_name
        boolean is_active
        timestamp created_at
    }

    roles {
        int id PK
        varchar name UK
    }

    user_roles {
        int user_id FK
        int role_id FK
    }

    users ||--o{ user_roles : has
    roles ||--o{ user_roles : has

    %% ========== OWNERS ==========
    owners {
        int id PK
        varchar name UK
        varchar type "team | department | individual"
        varchar department "nullable"
        timestamp created_at
    }

    %% ========== CATALOG ==========
    datasets {
        int id PK
        varchar name UK
        varchar slug UK
        text description "nullable"
        text business_description "nullable - AI generated"
        varchar source_system
        int owner_id FK "nullable"
        varchar sensitivity_level "nullable - AI classified"
        varchar readiness_level "nullable - AI assessed"
        float readiness_score "nullable - AI assessed"
        varchar status "draft | active | archived"
        timestamp last_scanned_at "nullable"
        timestamp last_reviewed_at "nullable"
        timestamp created_at
        timestamp updated_at
    }

    owners ||--o{ datasets : owns

    dataset_columns {
        int id PK
        int dataset_id FK
        varchar column_name
        varchar data_type
        text description "nullable"
        boolean nullable
        varchar sample_hint "nullable - user adds later"
    }

    datasets ||--o{ dataset_columns : contains

    dataset_tags {
        int id PK
        int dataset_id FK
        varchar tag
    }

    datasets ||--o{ dataset_tags : tagged

    lineage_edges {
        int id PK
        int source_dataset_id FK "nullable - NULL if external source"
        varchar source_system
        varchar source_reference "nullable - freeform ID for external sources"
        int target_dataset_id FK
        varchar edge_type "derived | copied | aggregated | filtered"
        float confidence "nullable"
        timestamp created_at
    }

    datasets |o--o{ lineage_edges : "source (optional)"
    datasets ||--o{ lineage_edges : "target"

    %% ========== AI ==========
    sensitivity_classifications {
        int id PK
        int dataset_id FK
        varchar label "public | internal | confidential | restricted"
        float confidence
        text explanation
        jsonb evidence_json
        varchar model_version
        varchar prompt_version
        varchar review_status "pending | approved | rejected"
        int reviewed_by FK "nullable"
        timestamp classified_at
    }

    datasets ||--o{ sensitivity_classifications : classified
    users |o--o{ sensitivity_classifications : reviews

    readiness_assessments {
        int id PK
        int dataset_id FK
        float overall_score
        varchar current_level "findable | understandable | accessible | trustworthy | safe"
        float confidence
        jsonb blocking_gaps_json
        jsonb recommended_actions_json
        varchar model_version
        varchar prompt_version
        varchar review_status "pending | approved | rejected"
        int reviewed_by FK "nullable"
        timestamp assessed_at
    }

    datasets ||--o{ readiness_assessments : assessed
    users |o--o{ readiness_assessments : reviews

    readiness_dimension_scores {
        int id PK
        int readiness_assessment_id FK
        varchar dimension_name "findable | understandable | accessible | trustworthy | safe"
        float score
        text explanation
    }

    readiness_assessments ||--o{ readiness_dimension_scores : has

    %% ========== GOVERNANCE ==========
    policy_violations {
        int id PK
        int dataset_id FK
        varchar violation_type
        varchar severity "low | medium | high | critical"
        text message
        varchar status "open | resolved | dismissed"
        timestamp created_at
    }

    datasets ||--o{ policy_violations : flagged

    audit_logs {
        int id PK
        int actor_id FK
        varchar action
        varchar entity_type
        int entity_id
        jsonb payload_json
        timestamp created_at
    }

    users ||--o{ audit_logs : performs

    %% ========== OPERATIONS ==========
    import_jobs {
        int id PK
        varchar filename
        varchar status "pending | processing | completed | failed"
        int total_rows
        int processed_rows
        jsonb errors_json "nullable"
        timestamp created_at
        timestamp completed_at "nullable"
    }

    ai_job_runs {
        int id PK
        int dataset_id FK
        varchar job_type "enrichment | classification | readiness"
        varchar status "pending | running | completed | failed"
        jsonb result_json "nullable"
        varchar model_version
        timestamp started_at
        timestamp completed_at "nullable"
    }

    datasets ||--o{ ai_job_runs : processed
```

## Design Decisions

1. **`owners` tách riêng khỏi `users`** — Owner là team/department (vd: "commerce-ops", "finance-team"), không cần có login account. `datasets.owner_id` FK → `owners.id`.

2. **`lineage_edges.source_dataset_id` nullable** — Khi source là hệ thống external chưa trong catalog, `source_dataset_id = NULL` và dùng `source_system` + `source_reference` (string) để mô tả nguồn gốc.

3. **`sensitivity_classifications` và `readiness_assessments` lưu history** — Mỗi lần AI chạy tạo record mới. Frontend hiển thị record mới nhất. Cho phép audit trail theo thời gian.

4. **`reviewed_by` nullable** — Chỉ có giá trị khi `review_status != pending`. FK tới `users.id`.

## Migration Order

| Migration | Tables |
|-----------|--------|
| **Migration 1** | users, roles, user_roles, owners, datasets, dataset_columns, dataset_tags |
| **Migration 2** | lineage_edges, sensitivity_classifications, readiness_assessments, readiness_dimension_scores |
| **Migration 3** | policy_violations, audit_logs, import_jobs, ai_job_runs |
