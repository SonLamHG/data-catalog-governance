"use client";

import { use, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Sparkles, Loader2, Pencil } from "lucide-react";
import { toast } from "sonner";

import { endpoints } from "@/lib/endpoints";
import {
  DIMENSION_LABEL_VI,
  READINESS_LABEL_VI,
  REVIEW_STATUS_LABEL_VI,
  formatDate,
  readinessColor,
} from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { SensitivityBadge } from "@/components/app/sensitivity-badge";
import { ReadinessBar } from "@/components/app/readiness-bar";
import { SensitivityReviewDialog } from "@/components/app/sensitivity-review-dialog";
import { ReadinessReviewDialog } from "@/components/app/readiness-review-dialog";
import { DatasetEditDialog } from "@/components/app/dataset-edit-dialog";
import { useAuth } from "@/lib/auth";

export default function DatasetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const datasetId = Number(id);
  const { hasRole } = useAuth();
  const canWrite = hasRole("admin", "data_steward");
  const [reassessing, setReassessing] = useState(false);

  const query = useQuery({
    queryKey: ["dataset", datasetId],
    queryFn: () => endpoints.datasets.detail(datasetId),
  });

  async function triggerReassess() {
    setReassessing(true);
    try {
      const res = await endpoints.ai.assessReadiness(datasetId);
      toast.success("Đã chấm điểm lại", {
        description: `Score ${res.overall_score.toFixed(1)} · ${
          READINESS_LABEL_VI[res.current_level] ?? res.current_level
        }`,
      });
      await query.refetch();
    } catch (err) {
      toast.error("Không thể chấm điểm lại", {
        description: err instanceof Error ? err.message : "Lỗi không xác định",
      });
    } finally {
      setReassessing(false);
    }
  }

  if (query.isLoading) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <div className="p-6">
        <Link href="/catalog" className="text-sm text-slate-600 hover:underline">
          ← Quay lại catalog
        </Link>
        <div className="mt-6 text-slate-600">Không tìm thấy dataset.</div>
      </div>
    );
  }

  const ds = query.data;

  return (
    <div className="p-6 space-y-5 max-w-7xl">
      <div>
        <Link
          href="/catalog"
          className="text-sm text-slate-600 hover:underline inline-flex items-center gap-1"
        >
          <ArrowLeft className="size-3.5" />
          Catalog
        </Link>
      </div>

      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="space-y-1 min-w-0">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">{ds.name}</h1>
            <Badge variant="outline" className="font-normal">
              {ds.source_system}
            </Badge>
            <SensitivityBadge value={ds.sensitivity?.label ?? null} />
          </div>
          {ds.business_description && (
            <p className="text-sm text-slate-700 max-w-3xl">
              {ds.business_description}
            </p>
          )}
          {ds.description && (
            <p className="text-xs text-slate-500 max-w-3xl">{ds.description}</p>
          )}
          <div className="flex gap-4 text-xs text-slate-500 pt-1">
            <span>Owner: {ds.owner?.name ?? "—"}</span>
            <span>Cập nhật: {formatDate(ds.updated_at)}</span>
            {ds.last_scanned_at && (
              <span>Scan: {formatDate(ds.last_scanned_at)}</span>
            )}
          </div>
          <div className="flex flex-wrap gap-1 pt-1">
            {ds.tags.map((t) => (
              <Badge key={t} variant="secondary" className="font-normal">
                {t}
              </Badge>
            ))}
          </div>
        </div>

        {canWrite && (
          <div className="flex gap-2">
            <DatasetEditDialog
              dataset={ds}
              trigger={
                <Button variant="outline" size="sm">
                  <Pencil className="size-3.5 mr-1" />
                  Sửa metadata
                </Button>
              }
              onSaved={() => query.refetch()}
            />
            <Button
              onClick={triggerReassess}
              disabled={reassessing}
              size="sm"
            >
              {reassessing ? (
                <Loader2 className="size-3.5 mr-1 animate-spin" />
              ) : (
                <Sparkles className="size-3.5 mr-1" />
              )}
              AI chấm lại Readiness
            </Button>
          </div>
        )}
      </div>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Tổng quan</TabsTrigger>
          <TabsTrigger value="schema">
            Schema ({ds.columns.length})
          </TabsTrigger>
          <TabsTrigger value="readiness">Readiness</TabsTrigger>
          <TabsTrigger value="sensitivity">Sensitivity</TabsTrigger>
          <TabsTrigger value="lineage">
            Lineage (
            {ds.lineage_incoming.length + ds.lineage_outgoing.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-4 pt-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm text-slate-500">
                  Readiness Score
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div
                  className={`text-3xl font-semibold ${readinessColor(
                    ds.readiness?.overall_score,
                  )}`}
                >
                  {ds.readiness ? ds.readiness.overall_score.toFixed(1) : "—"}
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  {ds.readiness
                    ? READINESS_LABEL_VI[ds.readiness.current_level] ??
                      ds.readiness.current_level
                    : "Chưa chấm"}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm text-slate-500">
                  Sensitivity
                </CardTitle>
              </CardHeader>
              <CardContent>
                <SensitivityBadge value={ds.sensitivity?.label ?? null} />
                {ds.sensitivity && (
                  <div className="text-xs text-slate-500 mt-2">
                    Confidence:{" "}
                    <span className="font-mono">
                      {(ds.sensitivity.confidence * 100).toFixed(0)}%
                    </span>
                    {" · "}
                    {REVIEW_STATUS_LABEL_VI[ds.sensitivity.review_status] ??
                      ds.sensitivity.review_status}
                  </div>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm text-slate-500">Schema</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-3xl font-semibold">{ds.columns.length}</div>
                <div className="text-xs text-slate-500 mt-1">cột</div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="schema" className="pt-4">
          <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow className="bg-slate-50">
                  <TableHead>Tên cột</TableHead>
                  <TableHead>Kiểu dữ liệu</TableHead>
                  <TableHead>Nullable</TableHead>
                  <TableHead>Mô tả</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {ds.columns.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell className="font-mono text-sm">
                      {c.column_name}
                    </TableCell>
                    <TableCell className="text-sm text-slate-600">
                      {c.data_type}
                    </TableCell>
                    <TableCell>
                      {c.nullable ? (
                        <Badge variant="secondary" className="font-normal">
                          yes
                        </Badge>
                      ) : (
                        <Badge variant="outline" className="font-normal">
                          no
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-sm text-slate-600">
                      {c.description || (
                        <span className="text-slate-400">—</span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="readiness" className="pt-4 space-y-4">
          {!ds.readiness ? (
            <Card>
              <CardContent className="py-8 text-center text-slate-500">
                Dataset chưa có readiness assessment.
              </CardContent>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card>
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between">
                      <CardTitle className="text-sm">
                        5 Dimensions (DAMA)
                      </CardTitle>
                      <Badge variant="outline" className="font-mono text-[10px]">
                        {ds.readiness.model_version}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {ds.readiness.dimension_scores.map((d) => (
                      <div key={d.dimension_name}>
                        <div className="flex items-center justify-between text-xs text-slate-600 mb-1">
                          <span className="font-medium">
                            {DIMENSION_LABEL_VI[d.dimension_name] ??
                              d.dimension_name}
                          </span>
                          <span className={`font-mono ${readinessColor(d.score)}`}>
                            {d.score.toFixed(0)}
                          </span>
                        </div>
                        <ReadinessBar score={d.score} level={null} compact />
                        {d.explanation && (
                          <div className="text-[11px] text-slate-500 mt-1">
                            {d.explanation}
                          </div>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>

                <div className="space-y-4">
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm">Blocking Gaps</CardTitle>
                    </CardHeader>
                    <CardContent>
                      {ds.readiness.blocking_gaps.length === 0 ? (
                        <div className="text-sm text-slate-500">
                          Không có gap nào cần lưu ý.
                        </div>
                      ) : (
                        <ul className="space-y-1.5 text-sm">
                          {ds.readiness.blocking_gaps.map((g, i) => (
                            <li key={i} className="flex gap-2">
                              <span className="text-red-500 shrink-0">•</span>
                              <span>{g}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm">
                        Recommended Actions
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      {ds.readiness.recommended_actions.length === 0 ? (
                        <div className="text-sm text-slate-500">—</div>
                      ) : (
                        <ul className="space-y-1.5 text-sm">
                          {ds.readiness.recommended_actions.map((a, i) => (
                            <li key={i} className="flex gap-2">
                              <span className="text-emerald-600 shrink-0">
                                →
                              </span>
                              <span>{a}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </CardContent>
                  </Card>
                </div>
              </div>

              <div className="flex items-center justify-between text-xs text-slate-500 pt-2">
                <span>
                  Chấm lúc: {formatDate(ds.readiness.assessed_at)} · Review:{" "}
                  {REVIEW_STATUS_LABEL_VI[ds.readiness.review_status] ??
                    ds.readiness.review_status}
                </span>
                {canWrite && (
                  <ReadinessReviewDialog
                    datasetId={datasetId}
                    assessmentId={ds.readiness.id}
                    currentStatus={ds.readiness.review_status}
                    onDone={() => query.refetch()}
                  />
                )}
              </div>
            </>
          )}
        </TabsContent>

        <TabsContent value="sensitivity" className="pt-4">
          {!ds.sensitivity ? (
            <Card>
              <CardContent className="py-8 text-center text-slate-500">
                Dataset chưa được phân loại sensitivity.
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="pt-6 space-y-4">
                <div className="flex items-center gap-3">
                  <SensitivityBadge value={ds.sensitivity.label} />
                  <span className="text-sm text-slate-600">
                    Confidence:{" "}
                    <span className="font-mono">
                      {(ds.sensitivity.confidence * 100).toFixed(0)}%
                    </span>
                  </span>
                  <Badge variant="outline" className="font-mono text-[10px]">
                    {ds.sensitivity.model_version}
                  </Badge>
                  <Badge variant="secondary">
                    {REVIEW_STATUS_LABEL_VI[ds.sensitivity.review_status] ??
                      ds.sensitivity.review_status}
                  </Badge>
                </div>
                <div>
                  <div className="text-xs font-semibold text-slate-500 uppercase mb-1">
                    Giải thích
                  </div>
                  <p className="text-sm">{ds.sensitivity.explanation}</p>
                </div>
                {ds.sensitivity.evidence.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold text-slate-500 uppercase mb-1">
                      Evidence
                    </div>
                    <ul className="text-sm space-y-1">
                      {ds.sensitivity.evidence.map((e, i) => (
                        <li key={i} className="flex gap-2">
                          <span className="text-slate-400">•</span>
                          <span>{e}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="flex items-center justify-between pt-3 border-t text-xs text-slate-500">
                  <span>Chấm lúc: {formatDate(ds.sensitivity.classified_at)}</span>
                  {canWrite && (
                    <SensitivityReviewDialog
                      datasetId={datasetId}
                      classificationId={ds.sensitivity.id}
                      currentLabel={ds.sensitivity.label}
                      onDone={() => query.refetch()}
                    />
                  )}
                </div>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="lineage" className="pt-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Đầu vào ({ds.lineage_incoming.length})
                </CardTitle>
              </CardHeader>
              <CardContent>
                {ds.lineage_incoming.length === 0 ? (
                  <div className="text-sm text-slate-500">—</div>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {ds.lineage_incoming.map((e) => (
                      <li
                        key={e.id}
                        className="flex items-center gap-2 p-2 rounded border border-slate-200"
                      >
                        <Badge variant="outline" className="font-normal">
                          {e.source_system ?? "external"}
                        </Badge>
                        <span className="text-slate-400">→</span>
                        <span>
                          {e.source_dataset_name ?? e.source_reference ?? "—"}
                        </span>
                        <Badge
                          variant="secondary"
                          className="ml-auto font-normal text-[10px]"
                        >
                          {e.edge_type}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Đầu ra ({ds.lineage_outgoing.length})
                </CardTitle>
              </CardHeader>
              <CardContent>
                {ds.lineage_outgoing.length === 0 ? (
                  <div className="text-sm text-slate-500">—</div>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {ds.lineage_outgoing.map((e) => (
                      <li
                        key={e.id}
                        className="flex items-center gap-2 p-2 rounded border border-slate-200"
                      >
                        <span>{e.target_dataset_name ?? "—"}</span>
                        <Badge
                          variant="secondary"
                          className="ml-auto font-normal text-[10px]"
                        >
                          {e.edge_type}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
