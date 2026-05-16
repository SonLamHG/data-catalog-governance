import { api } from "./api";
import type { paths } from "@/types/api";

type DatasetSummary =
  paths["/api/v1/datasets"]["get"]["responses"]["200"]["content"]["application/json"]["items"][number];
type DatasetDetail =
  paths["/api/v1/datasets/{dataset_id}"]["get"]["responses"]["200"]["content"]["application/json"];
type LineageGraphResponse =
  paths["/api/v1/datasets/{dataset_id}/lineage/upstream"]["get"]["responses"]["200"]["content"]["application/json"];
type ColumnLineageEdgeRead =
  paths["/api/v1/lineage/{edge_id}/columns"]["get"]["responses"]["200"]["content"]["application/json"][number];
type PaginatedDatasets =
  paths["/api/v1/datasets"]["get"]["responses"]["200"]["content"]["application/json"];
type FilterOptions =
  paths["/api/v1/filters"]["get"]["responses"]["200"]["content"]["application/json"];
type Dashboard =
  paths["/api/v1/dashboard"]["get"]["responses"]["200"]["content"]["application/json"];
type ReadinessResult =
  paths["/api/v1/datasets/{dataset_id}/readiness"]["get"]["responses"]["200"]["content"]["application/json"];
type SensitivityResult =
  paths["/api/v1/datasets/{dataset_id}/sensitivity/review"]["post"]["responses"]["200"]["content"]["application/json"];
type ViolationsList =
  paths["/api/v1/violations"]["get"]["responses"]["200"]["content"]["application/json"];
type LoginResponse =
  paths["/api/v1/auth/login"]["post"]["responses"]["200"]["content"]["application/json"];
type AuthMe =
  paths["/api/v1/auth/me"]["get"]["responses"]["200"]["content"]["application/json"];
type ImportJobResult =
  paths["/api/v1/datasets/imports/{import_id}"]["get"]["responses"]["200"]["content"]["application/json"];

export type {
  DatasetSummary,
  DatasetDetail,
  PaginatedDatasets,
  FilterOptions,
  Dashboard,
  ReadinessResult,
  SensitivityResult,
  ViolationsList,
  LoginResponse,
  AuthMe,
  LineageGraphResponse,
  ColumnLineageEdgeRead,
  ImportJobResult,
};

// /datasets/{id}/preview — declared manually until the OpenAPI types regen
// picks up the new route (then this should switch to `paths["/api/v1/datasets/{dataset_id}/preview"]...`).
export type PreviewColumnMeta = {
  column_name: string;
  data_type: string;
  pii_type: string;
  masked: boolean;
};

export type DatasetPreviewResponse = {
  dataset_id: number;
  columns: PreviewColumnMeta[];
  rows: Array<Record<string, unknown>>;
  total_rows: number;
  sample_size: number;
  sampling_strategy: "full" | "random" | "stratified";
  masked_for_role: boolean;
  masking_disclosure: string | null;
};

export type DatasetListParams = {
  page?: number;
  page_size?: number;
  source_system?: string[] | null;
  sensitivity?: string[] | null;
  readiness?: string[] | null;
  tag?: string[] | null;
  q?: string | null;
  owner_id?: number | null;
};

export type AdminUserItem = {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  avatar_url?: string;
  last_login?: string;
  auth_providers: string[];
  created_at: string;
};

export type AdminUserListResponse = {
  items: AdminUserItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

export const ROLE_OPTIONS = ["admin", "data_steward", "viewer"] as const;
export type RoleOption = (typeof ROLE_OPTIONS)[number];

export const endpoints = {
  auth: {
    login: (email: string, password: string) =>
      api<LoginResponse>("/auth/login", {
        method: "POST",
        body: { email, password },
        skipAuth: true,
      }),
    googleLogin: (credential: string) =>
      api<LoginResponse>("/auth/google", {
        method: "POST",
        body: { credential },
        skipAuth: true,
      }),
    me: () => api<AuthMe>("/auth/me"),
  },

  datasets: {
    list: (params: DatasetListParams = {}) =>
      api<PaginatedDatasets>("/datasets", { query: params }),
    detail: (id: number) => api<DatasetDetail>(`/datasets/${id}`),
    update: (
      id: number,
      body: {
        name?: string | null;
        description?: string | null;
        owner_id?: number | null;
        status?: string | null;
        tags?: string[] | null;
      },
    ) =>
      api<DatasetDetail>(`/datasets/${id}`, {
        method: "PATCH",
        body,
      }),
    enrich: (id: number) =>
      api<DatasetDetail>(`/datasets/${id}/enrich`, {
        method: "POST",
      }),
    preview: (id: number, limit = 10) =>
      api<DatasetPreviewResponse>(`/datasets/${id}/preview`, {
        query: { limit },
      }),
    delete: (id: number) =>
      api<DatasetDeleteResponse>(`/datasets/${id}`, { method: "DELETE" }),
    /**
     * Stream a single dataset's full rows as CSV. Server gates on
     * `check_dataset_access` — restricted datasets need an approved
     * AccessRequest. Fetch + Blob URL since browsers won't attach Bearer
     * tokens to plain anchor downloads.
     */
    dataDownload: async (
      datasetId: number,
      slug: string,
    ): Promise<{ blobUrl: string; filename: string }> => {
      const { API_BASE_URL, API_PREFIX } = await import("./config");
      const { getStoredToken } = await import("./auth");
      const token = getStoredToken();
      const res = await fetch(
        `${API_BASE_URL}${API_PREFIX}/datasets/${datasetId}/data`,
        {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        },
      );
      if (!res.ok) {
        let detail = res.statusText;
        try {
          const body = await res.json();
          if (body?.detail) detail = body.detail;
        } catch {}
        throw new Error(detail);
      }
      const blob = await res.blob();
      return {
        blobUrl: URL.createObjectURL(blob),
        filename: `${slug}.csv`,
      };
    },
  },

  imports: {
    create: (datasetsFile: File, columnsFile: File) => {
      const fd = new FormData();
      fd.append("datasets_file", datasetsFile);
      fd.append("columns_file", columnsFile);
      return api<ImportJobResult>("/datasets/import", {
        method: "POST",
        body: fd,
      });
    },
    bulkEdit: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return api<ImportJobResult>("/datasets/bulk-edit", {
        method: "POST",
        body: fd,
      });
    },
    /**
     * Trigger a CSV download of the catalog via the protected /export.csv
     * endpoint. We can't `window.open(url)` because the browser won't attach
     * our Bearer token; fetch + Blob URL is the standard workaround.
     */
    exportDownload: async (): Promise<{ blobUrl: string; filename: string }> => {
      const { API_BASE_URL, API_PREFIX } = await import("./config");
      const { getStoredToken } = await import("./auth");
      const token = getStoredToken();
      const res = await fetch(
        `${API_BASE_URL}${API_PREFIX}/datasets/export.csv`,
        {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        },
      );
      if (!res.ok) {
        throw new Error(`Export failed: ${res.status} ${res.statusText}`);
      }
      const blob = await res.blob();
      return {
        blobUrl: URL.createObjectURL(blob),
        filename: "datasets.csv",
      };
    },
  },

  connections: {
    listTables: (body: ListTablesRequest) =>
      api<ListTablesResponse>("/connections/list-tables", {
        method: "POST",
        body,
      }),
    test: (body: ConnectionTestRequest) =>
      api<ConnectionTestResponse>("/connections/test", {
        method: "POST",
        body,
      }),
    register: (body: RegisterFromConnectionRequest) =>
      api<RegisterFromConnectionResponse>("/datasets/from-connection", {
        method: "POST",
        body,
      }),
    list: (params: ConnectionListParams = {}) =>
      api<ConnectionRead[]>("/connections", {
        query: params as Record<string, string | number | boolean | undefined>,
      }),
    byDataset: (datasetId: number) =>
      api<ConnectionRead[]>("/connections", {
        query: { dataset_id: datasetId },
      }),
    get: (id: number) => api<ConnectionRead>(`/connections/${id}`),
    patch: (id: number, body: ConnectionPatchBody) =>
      api<ConnectionRead>(`/connections/${id}`, { method: "PATCH", body }),
    delete: (id: number) =>
      api<void>(`/connections/${id}`, { method: "DELETE" }),
    health: (id: number) =>
      api<ConnectionHealthResponse>(`/connections/${id}/health`, {
        method: "POST",
      }),
    resync: (id: number) =>
      api<ResyncSchemaResponse>(`/connections/${id}/resync`, { method: "POST" }),
    uploadCsv: (form: FormData) =>
      api<UploadCsvResponse>("/datasets/upload-csv", {
        method: "POST",
        body: form,
      }),
  },

  search: {
    filters: () => api<FilterOptions>("/filters"),
    search: (q: string, page = 1, page_size = 20) =>
      api<PaginatedDatasets>("/search", {
        query: { q, page, page_size },
      }),
  },

  ai: {
    assessReadiness: (id: number) =>
      api<{
        dataset_id: number;
        assessment_id: number;
        overall_score: number;
        current_level: string;
        status: string;
      }>(`/ai/assess-readiness/${id}`, { method: "POST" }),
    classify: (id: number) =>
      api<SensitivityResult>(`/ai/classify/${id}`, { method: "POST" }),
    classifyBatch: (datasetIds: number[]) =>
      api<Array<{ dataset_id: number; success: boolean; result: SensitivityResult | null; error: string | null }>>(
        "/ai/classify-batch",
        { method: "POST", body: { dataset_ids: datasetIds } },
      ),
    suggestMetadata: (body: SuggestMetadataRequest) =>
      api<SuggestMetadataResponse>("/ai/suggest-metadata", {
        method: "POST",
        body,
      }),
    pendingClassifications: (limit = 100) =>
      api<PendingClassificationItem[]>("/ai/classify/pending", {
        query: { limit },
      }),
  },

  readiness: {
    get: (datasetId: number) =>
      api<ReadinessResult>(`/datasets/${datasetId}/readiness`),
    review: (
      datasetId: number,
      body: {
        assessment_id: number;
        review_status: "pending" | "approved" | "rejected";
        comment?: string;
      },
    ) =>
      api<ReadinessResult>(`/datasets/${datasetId}/readiness/review`, {
        method: "POST",
        body,
      }),
  },

  sensitivity: {
    review: (
      datasetId: number,
      body: {
        classification_id: number;
        review_status: "pending" | "approved" | "rejected";
        override_label?: "public" | "internal" | "confidential" | "restricted";
        comment?: string;
      },
    ) =>
      api<SensitivityResult>(`/datasets/${datasetId}/sensitivity/review`, {
        method: "POST",
        body,
      }),
  },

  dashboard: {
    get: () => api<Dashboard>("/dashboard"),
    driftSummary: (hours = 24) =>
      api<DriftSummaryResponse>("/dashboard/drift-summary", {
        query: { hours },
      }),
  },

  violations: {
    list: (severity?: string, page = 1, page_size = 20) =>
      api<ViolationsList>("/violations", {
        query: { severity, page, page_size },
      }),
    evaluateLLM: (datasetId: number, window?: string) =>
      api<EvaluateLLMResult>(`/violations/evaluate-llm/${datasetId}`, {
        method: "POST",
        query: window ? { window } : undefined,
      }),
  },

  lineage: {
    upstream: (datasetId: number, depth = 3) =>
      api<LineageGraphResponse>(`/datasets/${datasetId}/lineage/upstream`, {
        query: { depth },
      }),
    downstream: (datasetId: number, depth = 3) =>
      api<LineageGraphResponse>(`/datasets/${datasetId}/lineage/downstream`, {
        query: { depth },
      }),
    columns: (edgeId: number) =>
      api<ColumnLineageEdgeRead[]>(`/lineage/${edgeId}/columns`),
    openLineageEvent: (edgeId: number) =>
      api<Record<string, unknown>>(`/lineage/${edgeId}/openlineage-event`),
  },

  // ---- AI-Readiness v2 (Phase 1+) — see backend/app/api/routes/readiness_v2.py
  readinessV2: {
    profiles: () => api<ReadinessV2Profile[]>("/readiness/profiles"),
    measures: (pillar?: "A" | "B" | "C" | "D" | "E") =>
      api<ReadinessV2Measure[]>("/readiness/measures", {
        query: pillar ? { pillar } : {},
      }),
    latest: (datasetId: number, profile?: string) =>
      api<ReadinessV2Assessment>(`/datasets/${datasetId}/readiness`, {
        query: { version: "v2", profile: profile ?? null },
      }),
    assess: (datasetId: number, profileCode?: string) =>
      api<ReadinessV2Assessment>(
        `/readiness/datasets/${datasetId}/assess`,
        {
          method: "POST",
          body: { profile_code: profileCode ?? null, force_recompute: false },
        },
      ),
    // Phase 3 — async assess. Returns 202 + job_id; FE polls scanJob until terminal.
    assessAsync: (datasetId: number, profileCode?: string) =>
      api<ScanJobAccepted>(
        `/readiness/datasets/${datasetId}/assess/async`,
        {
          method: "POST",
          body: { profile_code: profileCode ?? null, force_recompute: false },
        },
      ),
    history: (datasetId: number, profile?: string, limit = 20) =>
      api<ReadinessV2Assessment[]>(`/readiness/datasets/${datasetId}/history`, {
        query: { profile: profile ?? null, limit },
      }),
    measureHistory: (
      datasetId: number,
      measureCode: string,
      profile?: string,
      limit = 30,
    ) =>
      api<ReadinessV2MeasureResult[]>(
        `/readiness/datasets/${datasetId}/measures/${measureCode}/history`,
        { query: { profile: profile ?? null, limit } },
      ),

    // Phase 2: governance
    transition: (
      assessmentId: number,
      to_state: ReadinessV2AssessmentState,
      reason?: string,
    ) =>
      api<ReadinessV2Assessment>(
        `/readiness/assessments/${assessmentId}/transition`,
        { method: "POST", body: { to_state, reason: reason ?? null } },
      ),
    certify: (
      assessmentId: number,
      target_tier: number,
      notes?: string,
    ) =>
      api<ReadinessV2Assessment>(
        `/readiness/assessments/${assessmentId}/certify`,
        {
          method: "POST",
          body: { target_tier, confirm_checklist: true, notes: notes ?? null },
        },
      ),
    certEligibility: (datasetId: number, target_tier: number) =>
      api<ReadinessV2CertEligibility>(
        `/readiness/datasets/${datasetId}/cert-eligibility`,
        { query: { target_tier } },
      ),
    certificateUrl: (assessmentId: number) =>
      `/readiness/assessments/${assessmentId}/certificate.pdf`,
    runSla: () =>
      api<ReadinessV2SlaRun>("/readiness/sla/run", { method: "POST" }),

    // Phase 3 — compliance
    frameworks: () => api<ReadinessV2Framework[]>("/readiness/frameworks"),
    compliance: (datasetId: number, framework: string, profile?: string) =>
      api<ReadinessV2ComplianceReport>(
        `/readiness/datasets/${datasetId}/compliance`,
        { query: { framework, profile: profile ?? null } },
      ),

    // Phase 4 — ML/drift
    listSnapshots: (datasetId: number, limit = 30) =>
      api<ReadinessV2Snapshot[]>(`/readiness/datasets/${datasetId}/snapshots`, {
        query: { limit },
      }),
    snapshot: (snapshotId: number) =>
      api<ReadinessV2SnapshotDetail>(`/readiness/snapshots/${snapshotId}`),
    promoteBaseline: (snapshotId: number, reason: string) =>
      api<ReadinessV2Snapshot>(
        `/readiness/snapshots/${snapshotId}/promote-baseline`,
        { method: "POST", body: { reason } },
      ),
    drift: (datasetId: number, limit = 20) =>
      api<ReadinessV2DriftHistory>(`/readiness/datasets/${datasetId}/drift`, {
        query: { limit },
      }),
  },

  admin: {
    listUsers: (params: {
      q?: string;
      role?: string;
      is_active?: boolean;
      page?: number;
      page_size?: number;
    } = {}) =>
      api<AdminUserListResponse>("/admin/users", {
        query: params as Record<string, string | number | boolean | undefined>,
      }),
    updateUser: (id: number, body: { role?: string; is_active?: boolean }) =>
      api<AdminUserItem>(`/admin/users/${id}`, { method: "PATCH", body }),
    policyRules: {
      list: () => api<PolicyRule[]>("/admin/policy-rules"),
      create: (body: PolicyRuleCreate) => api<PolicyRule>("/admin/policy-rules", { method: "POST", body }),
      update: (name: string, body: PolicyRuleUpdate) => api<PolicyRule>(`/admin/policy-rules/${name}`, { method: "PATCH", body }),
      delete: (name: string) => api<{ message: string }>(`/admin/policy-rules/${name}`, { method: "DELETE" }),
    },
  },

  // Phase 3 (Connector roadmap) — background job status polling
  scanJobs: {
    get: (jobId: number) => api<ScanJobStatus>(`/scan-jobs/${jobId}`),
  },

  // Phase 5 — Audit log
  audit: {
    list: (params: AuditQuery = {}) =>
      api<AuditLogPage>("/audit/logs", {
        query: params as Record<string, string | number | undefined>,
      }),
    actions: () => api<string[]>("/audit/actions"),
    entityTypes: () => api<string[]>("/audit/entity-types"),
  },

  // Access Requests
  accessRequests: {
    create: (datasetId: number, body: AccessRequestCreate) =>
      api<AccessRequestResponse>(`/datasets/${datasetId}/access-requests`, {
        method: "POST",
        body,
      }),
    listByDataset: (datasetId: number) =>
      api<AccessRequestResponse[]>(`/datasets/${datasetId}/access-requests`),
    listAll: (params: {
      status?: string;
      page?: number;
      page_size?: number;
    } = {}) =>
      api<PaginatedAccessRequests>("/access-requests", {
        query: params as Record<string, string | number | undefined>,
      }),
    my: () => api<AccessRequestResponse[]>("/access-requests/my"),
    resolve: (requestId: number, body: { status: "approved" | "rejected"; note?: string }) =>
      api<AccessRequestResponse>(`/access-requests/${requestId}`, {
        method: "PATCH",
        body,
      }),
    aiRecommendation: (requestId: number) =>
      api<AccessRecommendation>(
        `/access-requests/${requestId}/ai-recommendation`,
      ),
  },

  // Phase 3 — DPIA workflow
  dpia: {
    list: (datasetId: number) => api<DPIAItem[]>(`/datasets/${datasetId}/dpia`),
    create: (datasetId: number, body: DPIACreateBody) =>
      api<DPIAItem>(`/datasets/${datasetId}/dpia`, { method: "POST", body }),
    submit: (dpiaId: number) =>
      api<DPIAItem>(`/dpia/${dpiaId}/submit`, { method: "POST" }),
    review: (
      dpiaId: number,
      decision: "approve" | "reject",
      reason?: string,
      expiry_days = 365,
    ) =>
      api<DPIAItem>(`/dpia/${dpiaId}/review`, {
        method: "POST",
        body: { decision, reason: reason ?? null, expiry_days },
      }),
  },
};

// Phase 5 — Audit log types
export type AuditQuery = {
  actor_id?: number;
  action?: string;
  entity_type?: string;
  entity_id?: number;
  since?: string;
  until?: string;
  page?: number;
  page_size?: number;
};

export type AuditLogEntry = {
  id: number;
  actor_id: number;
  actor_email: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: number;
  payload_json: Record<string, unknown> | null;
  created_at: string;
};

export type AuditLogPage = {
  items: AuditLogEntry[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

export type ReadinessV2CertEligibility = {
  allowed: boolean;
  reason: string;
  required_roles: string[];
};

export type ReadinessV2SlaRun = {
  expired_count: number;
  violations_created: number;
  skipped_already_expired: number;
  expired_assessment_ids: number[];
};

// Phase 3 — Compliance + DPIA
export type ReadinessV2Framework = { code: string; name: string };

export type ReadinessV2ControlStatus =
  | "conforms"
  | "partial"
  | "gap"
  | "not_applicable";

export type ReadinessV2Control = {
  control_id: string;
  control_name: string;
  status: ReadinessV2ControlStatus;
  measures: Array<{
    code: string;
    tier: number;
    score: number;
    status: ReadinessV2ControlStatus;
  }>;
};

export type ReadinessV2ComplianceReport = {
  framework: string;
  overall_status:
    | "conforms"
    | "partial"
    | "non_compliant"
    | "not_applicable";
  controls: ReadinessV2Control[];
  control_count: number;
  summary: { conforms: number; partial: number; gap: number };
};

export type DPIALegalBasis =
  | "consent"
  | "contract"
  | "legal_obligation"
  | "vital_interest"
  | "public_task"
  | "legitimate_interest";

export type DPIAStatus =
  | "draft"
  | "submitted"
  | "approved"
  | "rejected"
  | "expired";

export type DPIAItem = {
  id: number;
  dataset_id: number;
  purpose: string;
  legal_basis: DPIALegalBasis;
  data_subjects: string[] | null;
  data_categories: string[] | null;
  risks: string | null;
  mitigations: string | null;
  retention_days: number | null;
  status: DPIAStatus;
  submitted_by: number | null;
  submitted_at: string | null;
  approved_by: number | null;
  approved_at: string | null;
  rejection_reason: string | null;
  expires_at: string | null;
  created_at: string;
};

export type DPIACreateBody = {
  purpose: string;
  legal_basis: DPIALegalBasis;
  data_subjects?: string[] | null;
  data_categories?: string[] | null;
  risks?: string | null;
  mitigations?: string | null;
  retention_days?: number | null;
  submit?: boolean;
};

// Phase 4 — Snapshot + drift
export type ReadinessV2Snapshot = {
  id: number;
  dataset_id: number;
  assessment_id: number | null;
  total_rows: number;
  sample_size: number;
  is_baseline: boolean;
  captured_at: string;
  baseline_promoted_at: string | null;
  baseline_promoted_by: number | null;
  baseline_promote_reason: string | null;
  column_count: number;
};

export type ReadinessV2SnapshotDetail = ReadinessV2Snapshot & {
  column_stats: Record<string, Record<string, unknown>>;
};

export type ReadinessV2DriftPoint = {
  snapshot_id: number;
  captured_at: string;
  average_psi: number;
  severity: "none" | "mild" | "severe";
  per_column: Record<string, number>;
};

export type ReadinessV2DriftHistory = {
  dataset_id: number;
  baseline_snapshot_id: number | null;
  points: ReadinessV2DriftPoint[];
};

// ---- Connections (Phase 1 of Connector roadmap) -------------------------

export const CONNECTOR_TYPES = [
  "postgres",
  "snowflake",
  "bigquery",
  "s3",
] as const;
export type ConnectorType = (typeof CONNECTOR_TYPES)[number];

export type ListTablesRequest = {
  connector_type: ConnectorType;
  dsn: string;
};

export type ListTablesResponse = {
  ok: boolean;
  connector_type: string;
  tables: string[];
  error: string | null;
};

export type ConnectionTestRequest = {
  connector_type: ConnectorType;
  dsn: string;
  source_table: string;
};

export type DiscoveredColumnPreview = {
  name: string;
  data_type: string;
  nullable: boolean;
  ordinal_position: number;
  comment: string | null;
};

export type ConnectionTestResponse = {
  ok: boolean;
  connector_type: string;
  source_table: string;
  total_rows: number | null;
  columns: DiscoveredColumnPreview[];
  error: string | null;
};

export type SuggestMetadataRequest = {
  source_table: string;
  source_system?: string | null;
  columns: Array<{
    name: string;
    data_type?: string;
    nullable?: boolean;
    description?: string | null;
  }>;
  sample_rows?: Array<Record<string, unknown>> | null;
};

export type SuggestMetadataResponse = {
  dataset_name: string;
  description: string;
  business_description: string;
  tags: string[];
  suggested_owner_team: string;
  /** "llm" when AI ran; "fallback" when the deterministic heuristic ran. */
  source: "llm" | "fallback";
};

export type PendingClassificationItem = {
  classification_id: number;
  dataset_id: number;
  dataset_name: string;
  label: string;
  confidence: number;
  classified_at: string;
  explanation: string;
};

export type RegisterFromConnectionRequest = {
  connector_type: ConnectorType;
  dsn: string;
  source_table: string;
  dataset_name: string;
  description?: string | null;
  business_description?: string | null;
  source_system: string;
  owner_team?: string | null;
  tags?: string[];
  primary_key_columns?: string[] | null;
  mandatory_columns?: string[] | null;
  freshness_column?: string | null;
  freshness_sla_days?: number | null;
};

export type RegisterFromConnectionResponse = {
  dataset_id: number;
  dataset_name: string;
  columns_created: number;
  columns_updated: number;
  connection_id: number;
  created_at: string;
  // Phase 8 — auto-fire scoring jobs. null = not fired (disabled / recent / err)
  assess_job_id: number | null;
  classify_job_id: number | null;
};

// ---- Phase 2 — connection lifecycle types -------------------------------

export const HEALTH_STATUSES = [
  "ok",
  "failed",
  "unauthorized",
  "timeout",
] as const;
export type HealthStatus = (typeof HEALTH_STATUSES)[number];

export type LastCrawlSummary = {
  completed_at: string;
  status: "completed" | "failed";
  drift_detected: boolean;
  columns_added: number;
  columns_removed: number;
  columns_type_changed: number;
  columns_nullable_changed: number;
};

export type ConnectionRead = {
  id: number;
  dataset_id: number;
  dataset_name: string;
  connector_type: string;
  dsn_masked: string;
  source_table: string;
  primary_key_columns: string[] | null;
  mandatory_columns: string[] | null;
  freshness_column: string | null;
  freshness_sla_days: number | null;
  sample_size_cap: number;
  active: boolean;
  last_health_check_at: string | null;
  last_health_status: HealthStatus | null;
  last_health_error: string | null;
  last_crawl: LastCrawlSummary | null;
  created_at: string;
};

export type ConnectionListParams = {
  active_only?: boolean;
  connector_type?: string;
  health_status?: HealthStatus;
  dataset_id?: number;
};

export type ConnectionPatchBody = {
  primary_key_columns?: string[] | null;
  mandatory_columns?: string[] | null;
  freshness_column?: string | null;
  freshness_sla_days?: number | null;
  sample_size_cap?: number | null;
  active?: boolean | null;
};

export type ConnectionHealthResponse = {
  connection_id: number;
  status: HealthStatus;
  error: string | null;
  total_rows: number | null;
  checked_at: string;
};

export type SchemaDiffEntry = {
  column_name: string;
  change: "added" | "removed" | "type_changed" | "nullable_changed";
  before: { data_type: string; nullable: boolean } | null;
  after: { data_type: string; nullable: boolean } | null;
};

export type ResyncSchemaResponse = {
  connection_id: number;
  dataset_id: number;
  columns_added: number;
  columns_removed: number;
  columns_type_changed: number;
  columns_nullable_changed: number;
  diff: SchemaDiffEntry[];
  resynced_at: string;
};

// ---- Phase 3 — async assess + scan-job poll types -----------------------

export type ScanJobAccepted = {
  job_id: number;
  dataset_id: number;
  status: "pending" | "running" | "completed" | "failed";
  status_url: string;
};

export type ScanJobStatus = {
  job_id: number;
  dataset_id: number;
  job_type: string;
  status: "pending" | "running" | "completed" | "failed";
  started_at: string;
  completed_at: string | null;
  assessment_id: number | null;
  tier: number | null;
  score: number | null;
  error: string | null;
  error_type: string | null;
};

// ---- Phase 9 — dataset delete ------------------------------------------

export type DatasetDeleteResponse = {
  dataset_id: number;
  dataset_name: string;
  columns: number;
  source_connection_removed: boolean;
  lineage_edges: number;
  column_lineage_edges: number;
  readiness_assessments: number;
  sensitivity_classifications: number;
  policy_violations: number;
  ai_job_runs: number;
  csv_file_unlinked: boolean;
};

// ---- Phase 5 — drift summary -------------------------------------------

export type DriftEvent = {
  dataset_id: number;
  dataset_name: string;
  completed_at: string;
  status: "completed" | "failed";
  columns_added: number;
  columns_removed: number;
  columns_type_changed: number;
  columns_nullable_changed: number;
};

export type DriftSummaryResponse = {
  window_hours: number;
  drift_events: DriftEvent[];
  failed_crawls: DriftEvent[];
};

// ---- Phase 6 — CSV upload ----------------------------------------------

export type UploadCsvResponse = {
  dataset_id: number;
  dataset_name: string;
  connection_id: number;
  columns_created: number;
  file_size_bytes: number;
  stored_path: string;
  created_at: string;
  // Phase 8 — same auto-fire job ids as RegisterFromConnectionResponse
  assess_job_id: number | null;
  classify_job_id: number | null;
};

// ---- v2 types (hand-written; openapi-typescript regen will replace) ------

export type ReadinessV2Pillar = "A" | "B" | "C" | "D" | "E";

export type ReadinessV2Profile = {
  id: number;
  code: string;
  name: string;
  description: string | null;
  pillar_weights: Record<string, number>;
  measure_weights: Record<string, number>;
  is_default: boolean;
  active: boolean;
};

export type ReadinessV2Measure = {
  id: number;
  code: string;
  pillar: ReadinessV2Pillar;
  name_vi: string;
  name_en: string | null;
  description: string | null;
  method: "computed" | "asserted" | "inferred";
  unit: string | null;
  tier_thresholds: Record<string, number> | null;
  is_hard_veto: boolean;
  compliance_tags: string[] | null;
  active: boolean;
};

export type ReadinessV2MeasureResult = {
  id: number;
  measure_id: number;
  measure_code: string;
  measure_pillar: ReadinessV2Pillar;
  tier: number;
  score: number;
  raw_value: Record<string, unknown> | null;
  evidence: Record<string, unknown> | null;
  method_used: "computed" | "asserted" | "inferred" | null;
  computed_at: string;
};

export type ReadinessV2PillarScore = {
  tier: number;
  score: number;
  measure_count: number;
};

export type ReadinessV2AssessmentState =
  | "computed"
  | "reviewing"
  | "certified"
  | "rejected"
  | "expired";

export type ReadinessV2Assessment = {
  id: number;
  dataset_id: number;
  profile_id: number;
  profile_code: string;
  tier: number;
  score: number;
  veto_failed: string[] | null;
  pillar_scores: Record<ReadinessV2Pillar, ReadinessV2PillarScore>;
  state: ReadinessV2AssessmentState;
  certified_by: number | null;
  certified_by_name: string | null;
  certified_at: string | null;
  expires_at: string | null;
  computed_at: string;
  computed_by: string | null;
  computed_by_name: string | null;
  measure_results: ReadinessV2MeasureResult[];
  has_veto: boolean;
};

// Access Requests
export type AccessRequestStatus = "pending" | "approved" | "rejected";
export type AccessRequestUrgency = "low" | "medium" | "high";

export type AccessRequestResponse = {
  id: number;
  dataset_id: number;
  dataset_name: string | null;
  requester_id: number;
  requester_email: string | null;
  requester_name: string | null;
  reason: string;
  intended_use: string;
  urgency: AccessRequestUrgency;
  status: AccessRequestStatus;
  note: string | null;
  created_at: string;
  resolved_at: string | null;
  resolved_by: number | null;
};

export type AccessRecommendation = {
  recommendation: "approve" | "reject" | "review";
  confidence: number;
  reasoning: string;
  /** "llm" when the AI ran; "fallback" when the deterministic heuristic ran. */
  source: "llm" | "fallback";
  signals: {
    dataset?: {
      name?: string | null;
      sensitivity_level?: string | null;
      readiness_level?: string | null;
    };
    requester?: { email?: string | null; roles?: string[] };
    request?: { reason?: string; intended_use?: string; urgency?: string };
    history?: { prior_rejects_same_dataset?: number };
  };
};

export type AccessRequestCreate = {
  reason: string;
  intended_use: string;
  urgency: AccessRequestUrgency;
};

export type PaginatedAccessRequests = {
  items: AccessRequestResponse[];
  total: number;
  page: number;
  page_size: number;
};

type EvaluateLLMResult = {
  dataset_id: number;
  created: number;
  last_evaluated_at: string;
};

export type PolicyRule = {
  name: string;
  label: string | null;
  enabled: boolean;
  severity: string;
  params: Record<string, unknown> | null;
  updated_by: number | null;
  updated_at: string | null;
};

type PolicyRuleCreate = {
  name: string;
  label?: string | null;
  enabled?: boolean;
  severity?: string;
  params?: Record<string, unknown> | null;
};

type PolicyRuleUpdate = {
  enabled?: boolean | null;
  severity?: string | null;
  params?: Record<string, unknown> | null;
  label?: string | null;
};
