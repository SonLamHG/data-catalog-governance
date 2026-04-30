"use client";

import { use, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Sparkles, Loader2, Pencil, ShieldCheck, ChevronDown, ChevronUp } from "lucide-react";
import { toast } from "sonner";

import { ApiError } from "@/lib/api";
import { endpoints } from "@/lib/endpoints";
import {
  getDimensionLabel,
  getReadinessLabel,
  getReviewStatusLabel,
  formatDate,
  readinessColor,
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
import { DatasetEditDialog } from "@/components/app/dataset-edit-dialog";
import { LineageGraph } from "@/components/app/lineage-graph";
import { LineageImpactView } from "@/components/app/lineage-impact-view";
import { LineageList } from "@/components/app/lineage-list";
import { ReadinessV2Tab } from "@/components/app/readiness-v2-tab";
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

export default function DatasetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const datasetId = Number(id);
  const { hasRole } = useAuth();
  const t = useTranslations();
  const locale = useI18n((s) => s.locale);
  const canWrite = hasRole("admin", "data_steward");
  const [reassessing, setReassessing] = useState(false);
  const [classifying, setClassifying] = useState(false);
  const [lineageView, setLineageView] = useState<"graph" | "list" | "impact">("graph");

  const query = useQuery({
    queryKey: ["dataset", datasetId],
    queryFn: () => endpoints.datasets.detail(datasetId),
  });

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
        description: err instanceof Error ? err.message : t("detail.reassess.error.unknown"),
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
        <Link href="/catalog" className="text-sm text-foreground/80 hover:underline">
          {t("detail.back.link")}
        </Link>
        <div className="mt-6 text-foreground/80">{t("detail.notfound")}</div>
      </div>
    );
  }

  const ds = query.data;

  return (
    <div className="p-6 space-y-5 max-w-7xl">
      <div>
        <Link
          href="/catalog"
          className="text-sm text-foreground/80 hover:underline inline-flex items-center gap-1"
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
            <p className="text-sm text-foreground/90 max-w-3xl">
              {ds.business_description}
            </p>
          )}
          {ds.description && (
            <p className="text-xs text-muted-foreground max-w-3xl">{ds.description}</p>
          )}
          <div className="flex gap-4 text-xs text-muted-foreground pt-1">
            <span>{t("detail.owner")} {ds.owner?.name ?? "—"}</span>
            <span>{t("detail.updated")} {formatDate(ds.updated_at, locale)}</span>
            {ds.last_scanned_at && (
              <span>{t("detail.scan")} {formatDate(ds.last_scanned_at, locale)}</span>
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
                  {t("detail.edit")}
                </Button>
              }
              onSaved={() => query.refetch()}
            />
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
          </div>
        )}
      </div>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">{t("detail.tab.overview")}</TabsTrigger>
          <TabsTrigger value="schema">
            {t("detail.tab.schema", { count: ds.columns.length })}
          </TabsTrigger>
          <TabsTrigger value="readiness">{t("detail.tab.readiness")}</TabsTrigger>
          <TabsTrigger value="sensitivity">{t("detail.tab.sensitivity")}</TabsTrigger>
          <TabsTrigger value="lineage">
            {t("detail.tab.lineage", { count: ds.lineage_incoming.length + ds.lineage_outgoing.length })}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-4 pt-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm text-muted-foreground">
                  {t("detail.overview.score")}
                </CardTitle>
              </CardHeader>
              <CardContent>
                {flags.READINESS_V2 ? (
                  <V2OverviewScore
                    isLoading={v2OverviewQuery.isLoading}
                    data={v2OverviewQuery.data}
                    t={t}
                  />
                ) : (
                  <>
                    <div
                      className={`text-3xl font-semibold ${readinessColor(
                        ds.readiness?.overall_score,
                      )}`}
                    >
                      {ds.readiness
                        ? ds.readiness.overall_score.toFixed(1)
                        : "—"}
                    </div>
                    <div className="text-xs text-muted-foreground mt-1">
                      {ds.readiness
                        ? getReadinessLabel(ds.readiness.current_level, t)
                        : t("detail.overview.not_assessed")}
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm text-muted-foreground">
                  {t("detail.overview.sensitivity")}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <SensitivityBadge value={ds.sensitivity?.label ?? null} />
                {ds.sensitivity && (
                  <div className="text-xs text-muted-foreground mt-2">
                    {t("detail.overview.confidence")}{" "}
                    <span className="font-mono">
                      {(ds.sensitivity.confidence * 100).toFixed(0)}%
                    </span>
                    {" · "}
                    {getReviewStatusLabel(ds.sensitivity.review_status, t)}
                  </div>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm text-muted-foreground">{t("detail.overview.schema")}</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-3xl font-semibold">{ds.columns.length}</div>
                <div className="text-xs text-muted-foreground mt-1">{t("detail.overview.columns")}</div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="schema" className="pt-4">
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
        </TabsContent>

        <TabsContent value="readiness" className="pt-4 space-y-4">
          {flags.READINESS_V2 ? (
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
                      <Badge variant="outline" className="font-mono text-[10px]">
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
                          <span className={`font-mono ${readinessColor(d.score)}`}>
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
                      <CardTitle className="text-sm">{t("detail.readiness.gaps")}</CardTitle>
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
                  {t("detail.readiness.assessed_at")} {formatDate(ds.readiness.assessed_at, locale)} · {t("detail.readiness.review")}{" "}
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
          {!ds.sensitivity ? (
            <Card>
              <CardContent className="py-10 text-center space-y-4">
                <p className="text-muted-foreground">{t("detail.sensitivity.empty")}</p>
                {canWrite && (
                  <Button onClick={triggerClassify} disabled={classifying}>
                    {classifying ? (
                      <Loader2 className="size-3.5 mr-1.5 animate-spin" />
                    ) : (
                      <ShieldCheck className="size-3.5 mr-1.5" />
                    )}
                    {classifying ? t("detail.sensitivity.classifying") : t("detail.sensitivity.classify")}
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
                      {classifying ? t("detail.sensitivity.classifying") : t("detail.sensitivity.reclassify")}
                    </Button>
                  )}
                </div>

                {/* Confidence progress bar */}
                <div>
                  <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                    <span>{t("detail.overview.confidence")}</span>
                    <span className={`font-mono font-medium ${
                      ds.sensitivity.confidence >= 0.8
                        ? "text-emerald-600 dark:text-emerald-400"
                        : ds.sensitivity.confidence >= 0.7
                          ? "text-amber-600 dark:text-amber-400"
                          : "text-red-600 dark:text-red-400"
                    }`}>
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
                      style={{ width: `${(ds.sensitivity.confidence * 100).toFixed(0)}%` }}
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
                          <span className="text-muted-foreground/70 shrink-0">•</span>
                          <span>{e}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* ISO / Regulatory Compliance */}
                {(ds.sensitivity.personal_data_category ||
                  (ds.sensitivity.applicable_regulations && ds.sensitivity.applicable_regulations.length > 0) ||
                  (ds.sensitivity.iso_controls && ds.sensitivity.iso_controls.length > 0) ||
                  ds.sensitivity.handling_instructions) && (
                  <SensitivityComplianceSection sensitivity={ds.sensitivity} t={t} />
                )}

                {/* Footer: classified_at + review button */}
                <div className="flex items-center justify-between pt-3 border-t text-xs text-muted-foreground">
                  <span>{t("detail.sensitivity.classified_at")} {formatDate(ds.sensitivity.classified_at, locale)}</span>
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
          <div className="mb-3 flex items-center justify-between">
            <div className="text-xs text-muted-foreground">
              {t("detail.lineage.incoming", { count: ds.lineage_incoming.length })} · {t("detail.lineage.outgoing", { count: ds.lineage_outgoing.length })}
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
                variant={lineageView === "impact" ? "default" : "ghost"}
                className="h-7 px-3 text-xs"
                onClick={() => setLineageView("impact")}
              >
                Impact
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
              incoming={ds.lineage_incoming}
              outgoing={ds.lineage_outgoing}
            />
          )}
          {lineageView === "impact" && (
            <LineageImpactView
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
        </TabsContent>
      </Tabs>
    </div>
  );
}

function V2OverviewScore({
  isLoading,
  data,
  t,
}: {
  isLoading: boolean;
  data: import("@/lib/endpoints").ReadinessV2Assessment | undefined;
  t: ReturnType<typeof useTranslations>;
}) {
  if (isLoading) {
    return <Skeleton className="h-12" />;
  }
  if (!data) {
    return (
      <>
        <div className="text-3xl font-semibold text-muted-foreground">—</div>
        <div className="text-xs text-muted-foreground mt-1">
          {t("detail.overview.not_assessed")}
        </div>
      </>
    );
  }
  const score = Number(data.score);
  const tierShortLabel = tierLabel(data.tier).split("—")[1]?.trim() ?? "";
  return (
    <>
      <div className="flex items-center gap-2">
        <span className={`text-3xl font-semibold ${readinessColor(score)}`}>
          {score.toFixed(1)}
        </span>
        <TierBadge tier={data.tier} variant="ring" size="sm" />
      </div>
      <div className="text-xs text-muted-foreground mt-1">
        {tierShortLabel}
        <span className="opacity-70 ml-1">· Profile mặc định</span>
      </div>
    </>
  );
}
