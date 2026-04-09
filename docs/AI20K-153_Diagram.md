# AI20K-153 Product Canvas v2: Diagram Flow

Tài liệu này chuyển nội dung trong `AI20K-153_Product_Canvas_v2.md` và định hướng `AI-first` thành các sơ đồ Mermaid để hỗ trợ thiết kế solution, chia module, và thảo luận MVP.

## 1. Big Picture: End-to-End Product Flow

```mermaid
flowchart LR
    A[Source Systems<br/>OMS / PIM / CRM / Inventory / HR / Finance] --> B[Ingestion Layer<br/>CSV import / connector / scheduled scan]
    B --> C[Metadata Extraction<br/>schema / sample fields / owner hint / last update]
    C --> D[AI Agent Orchestrator]
    D --> E[LLM Metadata Generation<br/>business description / tags / semantic summary]
    D --> F[Sensitivity Classifier<br/>Public / Internal / Confidential / Restricted]
    D --> R[AI-Readiness Engine<br/>Findable / Understandable / Accessible / Trustworthy / Safe]
    D --> G[Lineage Builder<br/>source-to-destination mapping]
    D --> H[Policy Engine<br/>access rules / compliance checks]
    E --> I[(Catalog Metadata Store)]
    F --> I
    R --> I
    G --> I
    H --> J[(Governance Events / Alerts)]
    I --> K[Web App]
    J --> K
    I --> L[Internal Read-only API]
    K --> M[Data Steward]
    K --> N[IT Admin / CIO]
    K --> O[Business Analyst / Marketing]
    K --> P[Leadership Dashboard]
```

## 2. Catalog Ingestion and Enrichment Flow

```mermaid
flowchart TD
    A[Start scheduled scan or manual import] --> B{Data source reachable?}
    B -- No --> B1[Log scan failure<br/>raise ingestion alert] --> Z[End]
    B -- Yes --> C[Collect technical metadata<br/>dataset name / schema / location / timestamps]
    C --> D{Enough metadata?}
    D -- No --> D1[Mark dataset as partial metadata<br/>needs steward review] --> I
    D -- Yes --> E[Send metadata context to AI agent]
    E --> F[Generate business description and tags]
    F --> G[Infer owner candidate and domain]
    G --> H[Create or update catalog record]
    D1 --> I[Attach provenance and source system]
    H --> I
    I --> J[Build basic lineage<br/>system source to catalog asset]
    J --> K[Save dataset version]
    K --> L[Queue sensitivity classification]
    L --> M[Queue AI-readiness assessment]
    M --> N[Store readiness level<br/>gaps and recommended actions]
    N --> O[Publish searchable asset to catalog]
    O --> Z[End]
```

## 3. Sensitivity Classification and Governance Decision Flow

```mermaid
flowchart TD
    A[Dataset enters classification queue] --> B[Extract signals<br/>column names / sample values / source domain / tags]
    B --> C[Classifier + rules engine]
    C --> D{Predicted sensitivity level}
    D -- Public --> P[Mark Public]
    D -- Internal --> I[Mark Internal]
    D -- Confidential --> C1[Mark Confidential]
    D -- Restricted --> R[Mark Restricted]

    P --> E[Apply baseline access policy]
    I --> E
    C1 --> F[Require tighter access scope<br/>audit logging]
    R --> G[Block broad access<br/>require explicit approval]

    E --> H{Policy violation detected?}
    F --> H
    G --> H

    H -- No --> J[Store classification result<br/>update catalog badge]
    H -- Yes --> K[Create governance alert]
    K --> L[Notify IT Admin / Data Steward]
    L --> M[Review exception or remediation]
    M --> J
    J --> N[Expose result to UI and internal API]
```

## 4. User Search and Access Journey

```mermaid
flowchart LR
    A[User logs in] --> B{Role}
    B -- Viewer / Analyst --> C[Search catalog by keyword]
    B -- Data Steward --> D[Search + edit owned metadata]
    B -- IT Admin --> E[Search + manage policy / alerts]

    C --> F[Filter by owner / sensitivity / tags]
    D --> F
    E --> F

    F --> G[Open dataset detail]
    G --> H[Read description / schema / owner / lineage / sensitivity]
    H --> I{Allowed to access?}
    I -- Yes --> J[Use metadata / call internal API / request downstream access]
    I -- No --> K[Show restriction reason<br/>policy / owner / sensitivity]
    K --> L[Submit access request or contact owner]
    J --> M[Dataset discovered in under 60s]
    L --> N[Governance-reviewed access path]
```

## 5. AI-Readiness Assessment Flow

```mermaid
flowchart TD
    A[Dataset metadata snapshot ready] --> B[Run rules-based readiness checks]
    B --> C[Evaluate 5 dimensions]
    C --> C1[Findable]
    C --> C2[Understandable]
    C --> C3[Accessible]
    C --> C4[Trustworthy]
    C --> C5[Safe]

    C1 --> D[LLM assesses semantic completeness]
    C2 --> D
    C3 --> D
    C4 --> D
    C5 --> D

    D --> E[Generate overall readiness score]
    E --> F[Produce blocking gaps]
    F --> G[Recommend next actions]
    G --> H{Human review needed?}
    H -- Yes --> I[Send to data steward review queue]
    H -- No --> J[Persist readiness result]
    I --> J
    J --> K[Expose score in dataset page and dashboard]
```

## 6. Sequence Diagram: AI Agent in MVP

```mermaid
sequenceDiagram
    participant S as Source System
    participant X as Scanner
    participant A as AI Agent
    participant C as Classifier
    participant R as Readiness Engine
    participant L as Lineage Service
    participant M as Catalog Store
    participant G as Governance Engine
    participant U as Web App User

    S->>X: Expose metadata or CSV export
    X->>A: Send technical metadata
    A->>A: Generate business summary, tags, owner hints
    A->>C: Request sensitivity classification
    C-->>A: Sensitivity level + confidence
    A->>R: Request AI-readiness assessment
    R-->>A: Readiness level + gaps + actions
    A->>L: Register source-to-destination lineage
    L-->>A: Lineage record
    A->>M: Upsert catalog asset
    M-->>G: Trigger policy evaluation
    G-->>M: Compliance status / violations
    U->>M: Search dataset
    M-->>U: Dataset detail + lineage + sensitivity + readiness + policy state
```

## 7. AI-Readiness Progression

```mermaid
flowchart TD
    A[1. Findable<br/>dataset is registered and searchable]
    B[2. Understandable<br/>metadata is complete and meaningful]
    C[3. Accessible<br/>access path is defined and programmatic]
    D[4. Trustworthy<br/>lineage is traceable]
    E[5. Safe<br/>AI usage boundary is explicit]

    A --> B --> C --> D --> E
```

## 8. Suggested MVP Module Breakdown

```mermaid
flowchart TB
    subgraph FE[Frontend]
        FE1[Catalog Search UI]
        FE2[Dataset Detail UI]
        FE3[Lineage Viewer]
        FE4[Governance Dashboard]
        FE6[AI-Readiness Scorecard]
        FE5[Auth and Role-based Views]
    end

    subgraph BE[Backend Services]
        BE1[Auth API]
        BE2[Catalog API]
        BE3[Search Service]
        BE4[Ingestion Orchestrator]
        BE5[Policy Engine]
        BE6[Alert Service]
        BE7[Readiness Service]
    end

    subgraph AI[AI/ML Components]
        AI1[Metadata Generator]
        AI2[Sensitivity Classifier]
        AI3[AI-Readiness Assessor]
        AI4[Optional semantic search later]
    end

    subgraph DATA[Data Layer]
        D1[(Catalog DB)]
        D2[(Audit / Alert Store)]
        D3[(Lineage Store)]
        D4[(Readiness History Store)]
    end

    FE1 --> BE2
    FE2 --> BE2
    FE3 --> BE2
    FE4 --> BE5
    FE6 --> BE7
    FE5 --> BE1

    BE4 --> AI1
    BE4 --> AI2
    BE4 --> AI3
    BE2 --> D1
    BE2 --> D3
    BE5 --> D2
    BE6 --> D2
    BE7 --> D4
    AI1 --> D1
    AI2 --> D1
    AI3 --> D4
    BE5 --> D1
```

## 9. Notes for Implementation

- MVP nên ưu tiên lineage ở mức `source system -> cataloged dataset`, không cố giải hết lineage chi tiết từng transformation ngay từ đầu.
- Sensitivity classification nên là hybrid: `rules + LLM/ML`, không nên chỉ dựa vào prompt vì edge case dữ liệu nhạy cảm trong e-commerce rất dễ miss.
- AI-readiness là core feature, nên phải có `score + level + blocking gaps + recommended actions`, không chỉ là badge đơn giản.
- Search nên bắt đầu bằng keyword + filter chuẩn hóa; semantic search bằng embedding là phần mở rộng rất nên có sau khi core workflow ổn định.
- Governance enforcement trong MVP nên tập trung vào `detect + alert + explain`, chưa cần auto-remediation phức tạp.
- Internal API nên là read-only để giữ scope chặt và giảm rủi ro bảo mật.
