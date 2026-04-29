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

export const endpoints = {
  auth: {
    login: (email: string, password: string) =>
      api<LoginResponse>("/auth/login", {
        method: "POST",
        body: { email, password },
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
};
