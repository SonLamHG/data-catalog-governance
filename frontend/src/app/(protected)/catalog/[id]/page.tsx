"use client";

import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, CheckCircle, Clock, Database, Download, Lock, Sparkles, Loader2, ShieldCheck, Trash2, Upload, XCircle, ChevronDown, ChevronUp } from "lucide-react";
import { toast } from "sonner";

import { ApiError } from "@/lib/api";
import { endpoints } from "@/lib/endpoints";
import { AccessRequestDialog } from "@/components/app/access-request-dialog";
import {
  getDimensionLabel,
  getReadinessLabel,
  getReviewStatusLabel,
  getSensitivityLabel,
  formatDate,
  readinessColor,
  relativeTime,
} from "@/lib/format";
import { useTranslations, useI18n } from "@/lib/i18n";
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
import { TierBadge, tierLabel } from "@/components/app/tier-badge";
import { ReadinessBar } from "@/components/app/readiness-bar";
import { SensitivityReviewDialog } from "@/components/app/sensitivity-review-dialog";
import { ReadinessReviewDialog } from "@/components/app/readiness-review-dialog";
import { DatasetDeleteDialog } from "@/components/app/dataset-delete-dialog";
import { LineageGraph } from "@/components/app/lineage-graph";
import { LineageList } from "@/components/app/lineage-list";
import { ReadinessV2Tab } from "@/components/app/readiness-v2-tab";
import { MetadataTab } from "@/components/app/metadata-tab";
import { DatasetPreviewTab } from "@/components/app/dataset-preview-tab";
import { EmptyState } from "@/components/app/empty-state";
import { ConnectionStatusCard } from "@/components/app/connection-status-card";
import { useAuth } from "@/lib/auth";
import { flags } from "@/lib/feature-flags";

type SensitivityData = NonNullable<import("@/lib/endpoints").DatasetDetail["sensitivity"]>;

function SensitivityComplianceSection({
  sensitivity,
  t,
}: {
  sensitivity: SensitivityData;
  t: ReturnType<typeof useTranslations>;
}) {
  const [open, setOpen] = useState(false);

  const pdcKey = sensitivity.personal_data_category
    ? `detail.sensitivity.pdc.${sensitivity.personal_data_category}` as import("@/lib/i18n").TranslationKey
    : null;

  const pdcColors: Record<string, string> = {
    none: "bg-gray-100 text-gray-700 border-gray-200 dark:bg-gray-500/15 dark:text-gray-300",
    personal_data: "bg-amber-100 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300",
    sensitive_personal_data: "bg-red-100 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-300",
  };

  return (
    <div className="border rounded-lg overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wide hover:bg-muted/50 transition-colors"
      >
        {t("detail.sensitivity.compliance_label")}
        {open ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
      </button>

      {open && (
        <div className="px-4 pb-4 space-y-3 border-t">
          {/* Personal Data Category */}
          {pdcKey && (
            <div className="pt-3">
              <div className="text-[11px] text-muted-foreground mb-1.5">{t("detail.sensitivity.pdc_label")}</div>
              <span className={`inline-flex items-center text-xs px-2 py-0.5 rounded-full border font-medium ${pdcColors[sensitivity.personal_data_category!] ?? ""}`}>
                {t(pdcKey)}
              </span>
            </div>
          )}

          {/* Applicable Regulations */}
          {sensitivity.applicable_regulations && sensitivity.applicable_regulations.length > 0 && (
            <div>
              <div className="text-[11px] text-muted-foreground mb-1.5">{t("detail.sensitivity.regulations_label")}</div>
              <div className="flex flex-wrap gap-1.5">
                {sensitivity.applicable_regulations.map((reg) => (
                  <span key={reg} className="inline-flex items-center text-xs px-2 py-0.5 rounded-full border font-medium bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30">
                    {reg}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* ISO Controls */}
          {sensitivity.iso_controls && sensitivity.iso_controls.length > 0 && (
            <div>
              <div className="text-[11px] text-muted-foreground mb-1.5">{t("detail.sensitivity.iso_controls_label")}</div>
              <ul className="space-y-0.5">
                {sensitivity.iso_controls.map((ctrl) => (
                  <li key={ctrl} className="text-xs text-foreground/80 font-mono">{ctrl}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Handling Instructions */}
          {sensitivity.handling_instructions && (
            <div>
              <div className="text-[11px] text-muted-foreground mb-1.5">{t("detail.sensitivity.handling_label")}</div>
              <p className="text-xs text-foreground/80 leading-relaxed">{sensitivity.handling_instructions}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const RESTRICTED_LEVELS = ["confidential", "restricted"];

function ViewerActionPanel({
  datasetId,
  datasetName,
  sensitivityLevel,
  existingRequest,
  onRequestSubmitted,
  onDownloadData,
  downloadingData,
  t,
}: {
  datasetId: number;
  datasetName: string;
  sensitivityLevel: string | null | undefined;
  existingRequest: import("@/lib/endpoints").AccessRequestResponse | undefined;
  onRequestSubmitted: () => void;
  onDownloadData: () => void;
  downloadingData: boolean;
  t: ReturnType<typeof useTranslations>;
}) {
  const needsRequest = RESTRICTED_LEVELS.includes(sensitivityLevel ?? "");

  function renderDownloadButton(statusLabelKey: "dataset.access.free" | "dataset.actions.approved") {
    // Approved/free state: show the access state as a small inline confirmation
    // chip, and a primary Download CTA right next to it — that's the natural
    // next step after access is granted.
    return (
      <div className="flex items-center gap-3 flex-wrap">
        <span className="inline-flex items-center gap-1.5 text-sm text-emerald-600 dark:text-emerald-400 font-medium">
          <CheckCircle className="h-4 w-4" />
          {t(statusLabelKey)}
        </span>
        <Button
          size="sm"
          onClick={onDownloadData}
          disabled={downloadingData}
          className="gap-1.5"
        >
          {downloadingData ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <Download className="size-3.5" />
          )}
          {downloadingData
            ? t("dataset.actions.downloadingData")
            : t("dataset.actions.downloadData")}
        </Button>
      </div>
    );
  }

  function renderAccessStatus() {
    if (!needsRequest) {
      return renderDownloadButton("dataset.access.free");
    }
    if (!existingRequest) {
      return (
        <AccessRequestDialog
          datasetId={datasetId}
          datasetName={datasetName}
          trigger={
            <Button size="sm" className="gap-1.5">
              {t("dataset.actions.requestAccess")}
            </Button>
          }
          onSubmitted={onRequestSubmitted}
        />
      );
    }
    if (existingRequest.status === "pending") {
      return (
        <span className="inline-flex items-center gap-1.5 text-sm text-amber-600 dark:text-amber-400">
          <Clock className="h-4 w-4" />
          {t("dataset.actions.pending")}
        </span>
      );
    }
    if (existingRequest.status === "approved") {
      return renderDownloadButton("dataset.actions.approved");
    }
    return (
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="inline-flex items-center gap-1.5 text-sm text-red-600 dark:text-red-400">
            <XCircle className="h-4 w-4" />
            {t("dataset.actions.rejected")}
          </span>
          <AccessRequestDialog
            datasetId={datasetId}
            datasetName={datasetName}
            trigger={
              <Button size="sm" variant="outline" className="h-7 text-xs gap-1.5">
                {t("accessRequest.requestAgain")}
              </Button>
            }
            onSubmitted={onRequestSubmitted}
          />
        </div>
        {existingRequest.note && (
          <p className="text-xs text-muted-foreground italic">
            {t("accessRequest.rejected.note")} {existingRequest.note}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-card/60 px-4 py-3">
      {renderAccessStatus()}
    </div>
  );
}

export default function DatasetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const datasetId = Number(id);
  const { hasRole } = useAuth();
  const token = useAuth((s) => s.token);
  const t = useTranslations();
  const locale = useI18n((s) => s.locale);
  const router = useRouter();
  const canWrite = hasRole("admin", "data_steward");
  const GOVERNANCE_ROLES = ["admin", "data_steward", "dqo", "auditor"] as const;
  const isViewer = !hasRole(...GOVERNANCE_ROLES);

  const handleBack = () => {
    if (window.history.length > 1) router.back();
    else router.replace(isViewer ? "/search" : "/catalog");
  };

  const [reassessing, setReassessing] = useState(false);
  const [classifying, setClassifying] = useState(false);
  const [lineageView, setLineageView] = useState<"graph" | "list">("graph");
  const [activeTab, setActiveTab] = useState<string>("readiness");
  const [showDelete, setShowDelete] = useState(false);
  const [downloadingData, setDownloadingData] = useState(false);

  async function handleDownloadData(slug: string) {
    setDownloadingData(true);
    try {
      const { blobUrl, filename } = await endpoints.datasets.dataDownload(
        datasetId,
        slug,
      );
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(blobUrl);
    } catch (err) {
      toast.error(t("dataset.actions.downloadFailed"), {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setDownloadingData(false);
    }
  }

  const query = useQuery({
    queryKey: ["dataset", datasetId],
    queryFn: () => endpoints.datasets.detail(datasetId),
  });

  const myRequestsQuery = useQuery({
    queryKey: ["my-access-requests"],
    queryFn: () => endpoints.accessRequests.my(),
    enabled: !!token && isViewer,
  });

  const myRequestForDataset = myRequestsQuery.data?.find(
    (r) => r.dataset_id === datasetId,
  );

  // When READINESS_V2 is on, overview KPI reads from the default v2 profile so
  // it shows the same scoring system as the Readiness tab. Off → v1 fallback.
  const v2OverviewQuery = useQuery({
    queryKey: ["readiness-v2", "latest", datasetId, null],
    queryFn: () => endpoints.readinessV2.latest(datasetId),
    enabled: flags.READINESS_V2,
    retry: (count, err: unknown) => {
      if (err instanceof ApiError && err.status === 404) return false;
      return count < 2;
    },
  });

  async function triggerReassess() {
    setReassessing(true);
    try {
      const res = await endpoints.ai.assessReadiness(datasetId);
      toast.success(t("detail.reassess.success"), {
        description: `Score ${res.overall_score.toFixed(1)} · ${getReadinessLabel(res.current_level, t)}`,
      });
      await query.refetch();
    } catch (err) {
      toast.error(t("detail.reassess.error"), {
        description:
          err instanceof Error
            ? err.message
            : t("detail.reassess.error.unknown"),
      });
    } finally {
      setReassessing(false);
    }
  }

  async function triggerClassify() {
    setClassifying(true);
    try {
      await endpoints.ai.classify(datasetId);
      toast.success(t("detail.sensitivity.classify.success"));
      await query.refetch();
    } catch (err) {
      toast.error(t("detail.sensitivity.classify.error"), {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setClassifying(false);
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
        <button
          onClick={handleBack}
          className="text-sm text-foreground/80 hover:underline"
        >
          {t("detail.back.link")}
        </button>
        <div className="mt-6 text-foreground/80">{t("detail.notfound")}</div>
      </div>
    );
  }

  const ds = query.data;

  return (
    <div className="p-6 space-y-5 max-w-[1600px]">
      <div>
        <button
          onClick={handleBack}
          className="text-sm text-foreground/80 hover:underline inline-flex items-center gap-1"
        >
          <ArrowLeft className="size-3.5" />
          {isViewer ? t("detail.back.search") : t("detail.back.catalog")}
        </button>
      </div>

      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="space-y-2 min-w-0">
          {/* Title row — name + source + tags as a single categorization line. */}
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-2xl font-semibold mr-1">{ds.name}</h1>
            <Badge variant="outline" className="font-normal">
              {ds.source_system}
            </Badge>
            {ds.tags.map((tag) => (
              <Badge key={tag} variant="secondary" className="font-normal">
                {tag}
              </Badge>
            ))}
          </div>
          {/* Prefer business_description; fall back to description only when
              business_description is empty (avoid showing duplicate prose). */}
          {(ds.business_description || ds.description) && (
            <p className="text-sm text-foreground/85 max-w-3xl leading-relaxed">
              {ds.business_description || ds.description}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <span>
              {t("detail.owner")}{" "}
              <span className="text-foreground/80">
                {ds.owner?.name ?? "—"}
              </span>
            </span>
            <span aria-hidden="true">·</span>
            <span title={formatDate(ds.updated_at, locale)}>
              {t("detail.updated")} {relativeTime(ds.updated_at, locale)}
            </span>
            {ds.last_scanned_at && (
              <>
                <span aria-hidden="true">·</span>
                <span title={formatDate(ds.last_scanned_at, locale)}>
                  {t("detail.scan")} {relativeTime(ds.last_scanned_at, locale)}
                </span>
              </>
            )}
          </div>
        </div>

        {canWrite && (
          <div className="flex gap-2 shrink-0">
            {/* v1 reassess: hidden when v2 is on to avoid confusion with the
                in-tab "Chấm lại" button (v2 assess via profile). */}
            {!flags.READINESS_V2 && (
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
                {t("detail.reassess")}
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => handleDownloadData(ds.slug)}
              disabled={downloadingData}
              className="gap-1.5"
            >
              {downloadingData ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Download className="size-3.5" />
              )}
              {t("dataset.actions.downloadData")}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowDelete(true)}
              className="text-red-600 hover:text-red-700 hover:bg-red-50 border-red-200"
              title={t("dataset_delete.menu")}
            >
              <Trash2 className="size-3.5" />
            </Button>
          </div>
        )}
      </div>

      {/* Viewer action panel */}
      {isViewer && (
        <ViewerActionPanel
          datasetId={datasetId}
          datasetName={ds.name}
          sensitivityLevel={ds.sensitivity_level ?? null}
          existingRequest={myRequestForDataset}
          onRequestSubmitted={() => myRequestsQuery.refetch()}
          onDownloadData={() => handleDownloadData(ds.slug)}
          downloadingData={downloadingData}
          t={t}
        />
      )}

      {canWrite && (
        <DatasetDeleteDialog
          datasetId={ds.id}
          datasetName={ds.name}
          open={showDelete}
          onOpenChange={setShowDelete}
        />
      )}

      {/* Status strip: always-visible KPIs, click jumps to corresponding tab */}
      <StatusStrip
        ds={ds}
        v2Score={
          flags.READINESS_V2 && v2OverviewQuery.data
            ? {
                score: Number(v2OverviewQuery.data.score),
                tier: v2OverviewQuery.data.tier,
              }
            : null
        }
        v2Loading={flags.READINESS_V2 && v2OverviewQuery.isLoading}
        t={t}
        activeTab={activeTab}
        onJumpTo={setActiveTab}
      />

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="readiness">
            {t("detail.tab.readiness")}
          </TabsTrigger>
          <TabsTrigger value="schema">{t("detail.tab.schema")}</TabsTrigger>
          <TabsTrigger value="sample">{t("detail.tab.sample")}</TabsTrigger>
          <TabsTrigger value="sensitivity">
            {t("detail.tab.sensitivity")}
          </TabsTrigger>
          <TabsTrigger value="lineage">{t("detail.tab.lineage")}</TabsTrigger>
          <TabsTrigger value="metadata">{t("detail.tab.metadata")}</TabsTrigger>
        </TabsList>

        <TabsContent value="schema" className="pt-4 space-y-4">
          <ConnectionStatusCard datasetId={ds.id} />
          {isViewer && ds.access_denied ? (
            <LockedTabContent message={t("detail.locked.schema")} />
          ) : ds.columns.length === 0 ? (
            <Card>
              <CardContent>
                <EmptyState
                  icon={Database}
                  title="Chưa có schema columns"
                  description="Dataset này chưa có cột nào được scan/import. Cần thêm schema để chấm Readiness và phát hiện PII."
                  action={
                    canWrite ? (
                      <Link href="/import">
                        <Button size="sm">
                          <Upload className="size-3.5 mr-1.5" />
                          Import schema
                        </Button>
                      </Link>
                    ) : undefined
                  }
                />
              </CardContent>
            </Card>
          ) : (
            <div className="bg-card rounded-xl border border-border overflow-hidden shadow-sm">
              <Table zebra>
                <TableHeader sticky>
                  <TableRow>
                    <TableHead>{t("detail.schema.name")}</TableHead>
                    <TableHead>{t("detail.schema.type")}</TableHead>
                    <TableHead>{t("detail.schema.nullable")}</TableHead>
                    <TableHead>{t("detail.schema.desc")}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {ds.columns.map((c) => (
                    <TableRow key={c.id}>
                      <TableCell className="font-mono text-sm">
                        {c.column_name}
                      </TableCell>
                      <TableCell className="text-sm text-foreground/80">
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
                      <TableCell className="text-sm text-foreground/80">
                        {c.description || (
                          <span className="text-muted-foreground/70">—</span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </TabsContent>

        <TabsContent value="sample" className="pt-4">
          <DatasetPreviewTab
            datasetId={datasetId}
            accessDenied={isViewer && !!ds.access_denied}
          />
        </TabsContent>

        <TabsContent value="readiness" className="pt-4 space-y-4">
          {isViewer && ds.access_denied ? (
            <>
              <Card>
                <CardContent className="py-6">
                  <ReadinessBar
                    score={ds.readiness_score ?? null}
                    level={ds.readiness_level ?? null}
                  />
                </CardContent>
              </Card>
              <LockedTabContent message={t("detail.locked.readiness")} />
            </>
          ) : flags.READINESS_V2 ? (
            <ReadinessV2Tab datasetId={datasetId} canWrite={canWrite} />
          ) : !ds.readiness ? (
            <Card>
              <CardContent className="py-8 text-center text-muted-foreground">
                {t("detail.readiness.empty")}
              </CardContent>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card>
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between">
                      <CardTitle className="text-sm">
                        {t("detail.readiness.dimensions")}
                      </CardTitle>
                      <Badge
                        variant="outline"
                        className="font-mono text-[10px]"
                      >
                        {ds.readiness.model_version}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {ds.readiness.dimension_scores.map((d) => (
                      <div key={d.dimension_name}>
                        <div className="flex items-center justify-between text-xs text-foreground/80 mb-1">
                          <span className="font-medium">
                            {getDimensionLabel(d.dimension_name, t)}
                          </span>
                          <span
                            className={`font-mono ${readinessColor(d.score)}`}
                          >
                            {d.score.toFixed(0)}
                          </span>
                        </div>
                        <ReadinessBar score={d.score} level={null} compact />
                        {d.explanation && (
                          <div className="text-[11px] text-muted-foreground mt-1">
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
                      <CardTitle className="text-sm">
                        {t("detail.readiness.gaps")}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      {ds.readiness.blocking_gaps.length === 0 ? (
                        <div className="text-sm text-muted-foreground">
                          {t("detail.readiness.gaps.empty")}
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
                        {t("detail.readiness.actions")}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      {ds.readiness.recommended_actions.length === 0 ? (
                        <div className="text-sm text-muted-foreground">—</div>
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

              <div className="flex items-center justify-between text-xs text-muted-foreground pt-2">
                <span>
                  {t("detail.readiness.assessed_at")}{" "}
                  {formatDate(ds.readiness.assessed_at, locale)} ·{" "}
                  {t("detail.readiness.review")}{" "}
                  {getReviewStatusLabel(ds.readiness.review_status, t)}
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
          {isViewer && ds.access_denied ? (
            <>
              {ds.sensitivity_level && (
                <div className="flex items-center gap-2 mb-4">
                  <SensitivityBadge value={ds.sensitivity_level} />
                </div>
              )}
              <LockedTabContent message={t("detail.locked.sensitivity")} />
            </>
          ) : !ds.sensitivity ? (
            <Card>
              <CardContent className="py-10 text-center space-y-4">
                <p className="text-muted-foreground">
                  {t("detail.sensitivity.empty")}
                </p>
                {canWrite && (
                  <Button onClick={triggerClassify} disabled={classifying}>
                    {classifying ? (
                      <Loader2 className="size-3.5 mr-1.5 animate-spin" />
                    ) : (
                      <ShieldCheck className="size-3.5 mr-1.5" />
                    )}
                    {classifying
                      ? t("detail.sensitivity.classifying")
                      : t("detail.sensitivity.classify")}
                  </Button>
                )}
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="pt-6 space-y-5">
                {/* Header row: badge + model badge + review status */}
                <div className="flex items-center gap-3 flex-wrap">
                  <SensitivityBadge value={ds.sensitivity.label} />
                  <Badge variant="outline" className="font-mono text-[10px]">
                    {ds.sensitivity.model_version}
                  </Badge>
                  <Badge variant="secondary">
                    {getReviewStatusLabel(ds.sensitivity.review_status, t)}
                  </Badge>
                  {canWrite && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="ml-auto h-7 text-xs"
                      onClick={triggerClassify}
                      disabled={classifying}
                    >
                      {classifying ? (
                        <Loader2 className="size-3 mr-1 animate-spin" />
                      ) : (
                        <Sparkles className="size-3 mr-1" />
                      )}
                      {classifying
                        ? t("detail.sensitivity.classifying")
                        : t("detail.sensitivity.reclassify")}
                    </Button>
                  )}
                </div>

                {/* Confidence progress bar */}
                <div>
                  <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                    <span>{t("detail.overview.confidence")}</span>
                    <span
                      className={`font-mono font-medium ${
                        ds.sensitivity.confidence >= 0.8
                          ? "text-emerald-600 dark:text-emerald-400"
                          : ds.sensitivity.confidence >= 0.7
                            ? "text-amber-600 dark:text-amber-400"
                            : "text-red-600 dark:text-red-400"
                      }`}
                    >
                      {(ds.sensitivity.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        ds.sensitivity.confidence >= 0.8
                          ? "bg-emerald-500"
                          : ds.sensitivity.confidence >= 0.7
                            ? "bg-amber-500"
                            : "bg-red-500"
                      }`}
                      style={{
                        width: `${(ds.sensitivity.confidence * 100).toFixed(0)}%`,
                      }}
                    />
                  </div>
                </div>

                {/* Explanation */}
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1">
                    {t("detail.sensitivity.explanation_label")}
                  </div>
                  <p className="text-sm">{ds.sensitivity.explanation}</p>
                </div>

                {/* Evidence */}
                {ds.sensitivity.evidence.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1">
                      {t("detail.sensitivity.evidence_label")}
                    </div>
                    <ul className="text-sm space-y-1">
                      {ds.sensitivity.evidence.map((e, i) => (
                        <li key={i} className="flex gap-2">
                          <span className="text-muted-foreground/70 shrink-0">
                            •
                          </span>
                          <span>{e}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* ISO / Regulatory Compliance */}
                {(ds.sensitivity.personal_data_category ||
                  (ds.sensitivity.applicable_regulations &&
                    ds.sensitivity.applicable_regulations.length > 0) ||
                  (ds.sensitivity.iso_controls &&
                    ds.sensitivity.iso_controls.length > 0) ||
                  ds.sensitivity.handling_instructions) && (
                  <SensitivityComplianceSection
                    sensitivity={ds.sensitivity}
                    t={t}
                  />
                )}

                {/* Footer: classified_at + review button */}
                <div className="flex items-center justify-between pt-3 border-t text-xs text-muted-foreground">
                  <span>
                    {t("detail.sensitivity.classified_at")}{" "}
                    {formatDate(ds.sensitivity.classified_at, locale)}
                  </span>
                  {canWrite && (
                    <SensitivityReviewDialog
                      datasetId={datasetId}
                      classificationId={ds.sensitivity.id}
                      currentLabel={ds.sensitivity.label}
                      confidence={ds.sensitivity.confidence}
                      explanation={ds.sensitivity.explanation}
                      evidence={ds.sensitivity.evidence}
                      modelVersion={ds.sensitivity.model_version}
                      promptVersion={ds.sensitivity.prompt_version}
                      onDone={() => query.refetch()}
                    />
                  )}
                </div>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="lineage" className="pt-4">
          {isViewer && ds.access_denied ? (
            <LockedTabContent message={t("detail.locked.lineage")} />
          ) : (
            <>
              <div className="mb-3 flex items-center justify-between">
                <div className="text-xs text-muted-foreground">
                  {t("detail.lineage.incoming", {
                    count: ds.lineage_incoming.length,
                  })}{" "}
                  ·{" "}
                  {t("detail.lineage.outgoing", {
                    count: ds.lineage_outgoing.length,
                  })}
                </div>
                <div className="inline-flex rounded-md border border-border p-0.5">
                  <Button
                    size="sm"
                    variant={lineageView === "graph" ? "default" : "ghost"}
                    className="h-7 px-3 text-xs"
                    onClick={() => setLineageView("graph")}
                  >
                    Graph
                  </Button>
                  <Button
                    size="sm"
                    variant={lineageView === "list" ? "default" : "ghost"}
                    className="h-7 px-3 text-xs"
                    onClick={() => setLineageView("list")}
                  >
                    List
                  </Button>
                </div>
              </div>
              {lineageView === "graph" && (
                <LineageGraph
                  datasetId={ds.id}
                  datasetName={ds.name}
                  rootSystem={ds.source_system}
                />
              )}
              {lineageView === "list" && (
                <LineageList
                  incoming={ds.lineage_incoming}
                  outgoing={ds.lineage_outgoing}
                />
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="metadata" className="pt-4">
          <MetadataTab
            dataset={ds}
            onRefetch={async () => { await query.refetch(); }}
            canWrite={canWrite}
            accessDenied={isViewer && !!ds.access_denied}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function LockedTabContent({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 gap-3 text-muted-foreground">
      <Lock className="size-8 opacity-30" />
      <p className="text-sm">{message}</p>
    </div>
  );
}

// Map sensitivity label to a text-only color class for KPI value text.
const SENSITIVITY_TEXT_COLOR: Record<string, string> = {
  public: "text-emerald-700 dark:text-emerald-300",
  internal: "text-amber-700 dark:text-amber-300",
  confidential: "text-orange-700 dark:text-orange-300",
  restricted: "text-red-700 dark:text-red-300",
};

function StatusStrip({
  ds,
  v2Score,
  v2Loading,
  t,
  activeTab,
  onJumpTo,
}: {
  ds: import("@/lib/endpoints").DatasetDetail;
  v2Score: { score: number; tier: number } | null;
  v2Loading: boolean;
  t: ReturnType<typeof useTranslations>;
  activeTab: string;
  onJumpTo: (tab: string) => void;
}) {
  const accessDenied = ds.access_denied ?? false;
  const lineageCount = ds.lineage_incoming.length + ds.lineage_outgoing.length;
  const colCount = ds.columns.length;
  const colsEmpty = colCount === 0;

  // ---- compute the "value + caption" for each card up-front so the JSX
  // below stays uniform — every tile is just <KpiTile><Value /><Caption /></>.
  let scoreValue: React.ReactNode;
  let scoreCaption: string;
  if (v2Loading) {
    scoreValue = <Skeleton className="h-8 w-20" />;
    scoreCaption = "";
  } else if (v2Score) {
    scoreValue = (
      <KpiValue
        text={v2Score.score.toFixed(1)}
        colorCls={readinessColor(v2Score.score)}
        adornment={<TierBadge tier={v2Score.tier} variant="ring" size="sm" />}
      />
    );
    scoreCaption = tierLabel(v2Score.tier).split("—")[1]?.trim() ?? "—";
  } else if (ds.readiness) {
    scoreValue = (
      <KpiValue
        text={ds.readiness.overall_score.toFixed(1)}
        colorCls={readinessColor(ds.readiness.overall_score)}
      />
    );
    scoreCaption = getReadinessLabel(ds.readiness.current_level, t);
  } else if (ds.readiness_score != null) {
    scoreValue = (
      <KpiValue
        text={ds.readiness_score.toFixed(1)}
        colorCls={readinessColor(ds.readiness_score)}
      />
    );
    scoreCaption = ds.readiness_level ? getReadinessLabel(ds.readiness_level, t) : "";
  } else {
    scoreValue = (
      <KpiValue text="—" colorCls="text-muted-foreground" />
    );
    scoreCaption = t("detail.overview.not_assessed");
  }

  const sensitivityLabel = ds.sensitivity?.label ?? ds.sensitivity_level ?? null;
  const sensitivityValue = (
    <KpiValue
      text={
        sensitivityLabel
          ? getSensitivityLabel(sensitivityLabel, t)
          : "—"
      }
      colorCls={
        sensitivityLabel
          ? SENSITIVITY_TEXT_COLOR[sensitivityLabel] ?? "text-foreground"
          : "text-muted-foreground"
      }
    />
  );
  const sensitivityCaption = ds.sensitivity
    ? `${(ds.sensitivity.confidence * 100).toFixed(0)}% · ${getReviewStatusLabel(ds.sensitivity.review_status, t)}`
    : t("detail.sensitivity.empty");

  const schemaValue = accessDenied ? (
    <KpiValue text="—" colorCls="text-muted-foreground" adornment={<Lock className="size-3 opacity-50" />} />
  ) : (
    <KpiValue
      text={String(colCount)}
      colorCls={
        colsEmpty
          ? "text-amber-600 dark:text-amber-400"
          : "text-foreground"
      }
      adornment={
        colsEmpty ? (
          <span
            className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-medium bg-amber-100 text-amber-700 border border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30"
            title="Dataset chưa có schema columns"
          >
            <AlertTriangle className="size-3" aria-hidden="true" />
            cần schema
          </span>
        ) : null
      }
    />
  );
  const schemaCaption = accessDenied
    ? ""
    : colsEmpty
      ? t("detail.sensitivity.empty")
      : t("detail.overview.columns");

  const lineageValue = accessDenied ? (
    <KpiValue text="—" colorCls="text-muted-foreground" adornment={<Lock className="size-3 opacity-50" />} />
  ) : (
    <KpiValue text={String(lineageCount)} colorCls="text-foreground" />
  );
  const lineageCaption = accessDenied
    ? ""
    : lineageCount === 0
      ? "—"
      : `${ds.lineage_incoming.length} in · ${ds.lineage_outgoing.length} out`;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      <KpiTile
        label="Score"
        isActive={activeTab === "readiness"}
        onClick={() => onJumpTo("readiness")}
      >
        {scoreValue}
        {scoreCaption && <KpiCaption>{scoreCaption}</KpiCaption>}
      </KpiTile>
      <KpiTile
        label="Sensitivity"
        isActive={activeTab === "sensitivity"}
        onClick={() => onJumpTo("sensitivity")}
      >
        {sensitivityValue}
        <KpiCaption>{sensitivityCaption}</KpiCaption>
      </KpiTile>
      <KpiTile
        label="Schema"
        isActive={activeTab === "schema"}
        onClick={() => onJumpTo("schema")}
      >
        {schemaValue}
        <KpiCaption>{schemaCaption}</KpiCaption>
      </KpiTile>
      <KpiTile
        label="Lineage"
        isActive={activeTab === "lineage"}
        onClick={() => onJumpTo("lineage")}
      >
        {lineageValue}
        <KpiCaption>{lineageCaption}</KpiCaption>
      </KpiTile>
    </div>
  );
}

function KpiTile({
  label,
  isActive,
  onClick,
  children,
}: {
  label: string;
  isActive: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={isActive ? "true" : undefined}
      className={
        "group text-left rounded-xl border bg-card p-4 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-ring " +
        (isActive
          ? "border-primary ring-1 ring-primary/30 bg-primary/5"
          : "border-border hover:bg-muted/30 hover:border-primary/30")
      }
    >
      <div
        className={
          "text-[10px] font-semibold uppercase tracking-wider mb-1.5 transition-colors " +
          (isActive ? "text-primary" : "text-muted-foreground")
        }
      >
        {label}
      </div>
      {children}
    </button>
  );
}

function KpiValue({
  text,
  colorCls,
  adornment,
}: {
  text: string;
  colorCls: string;
  adornment?: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-2 min-h-8">
      <span className={`text-2xl font-semibold tabular-nums truncate ${colorCls}`}>
        {text}
      </span>
      {adornment}
    </div>
  );
}

function KpiCaption({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[11px] text-muted-foreground mt-1 truncate">
      {children}
    </div>
  );
}
