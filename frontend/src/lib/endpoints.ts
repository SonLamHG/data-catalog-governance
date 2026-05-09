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

export const ROLE_OPTIONS = ["admin", "data_steward", "dqo", "auditor", "viewer"] as const;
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
  },

  violations: {
    list: (severity?: string, page = 1, page_size = 20) =>
      api<ViolationsList>("/violations", {
        query: { severity, page, page_size },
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
  },

  apiKeys: {
    create: (body: { name: string; description?: string | null; expires_in_days?: number | null }) =>
      api<ApiKeyCreated>("/api-keys", { method: "POST", body }),
    list: () => api<ApiKeyItem[]>("/api-keys"),
    revoke: (id: number) => api<void>(`/api-keys/${id}`, { method: "DELETE" }),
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
  | "draft"
  | "computed"
  | "reviewed"
  | "certified"
  | "rejected"
  | "in_use"
  | "expired"
  | "re_certify_required";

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
  certified_at: string | null;
  expires_at: string | null;
  computed_at: string;
  computed_by: string | null;
  measure_results: ReadinessV2MeasureResult[];
  has_veto: boolean;
};

// API Keys
export type ApiKeyCreated = {
  id: number;
  name: string;
  prefix: string;
  key: string;
  expires_at: string | null;
};

export type ApiKeyItem = {
  id: number;
  name: string;
  description: string | null;
  prefix: string;
  is_active: boolean;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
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
