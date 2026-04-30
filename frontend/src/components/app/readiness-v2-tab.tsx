"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertTriangle,
  Award,
  Check,
  Loader2,
  RefreshCcw,
  Sparkles,
  X,
} from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type ReadinessV2Assessment,
  type ReadinessV2AssessmentState,
  type ReadinessV2MeasureResult,
  type ReadinessV2Pillar,
} from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState } from "@/components/app/empty-state";
import { TierBadge, tierLabel } from "@/components/app/tier-badge";
import { StateBadge } from "@/components/app/state-badge";
import { ProfileSelector } from "@/components/app/profile-selector";
import { PillarCard } from "@/components/app/pillar-card";
import { ReadinessHistory } from "@/components/app/readiness-history";
import {
  CertifyDialog,
  DownloadCertButton,
} from "@/components/app/certify-dialog";
import { DPIADialog } from "@/components/app/dpia-dialog";
import { ComplianceTab } from "@/components/app/compliance-tab";
import { MLScorecardTab } from "@/components/app/ml-scorecard-tab";
import { FileSignature } from "lucide-react";

const PILLARS: ReadinessV2Pillar[] = ["A", "B", "C", "D", "E"];

export function ReadinessV2Tab({
  datasetId,
  canWrite,
}: {
  datasetId: number;
  canWrite: boolean;
}) {
  const qc = useQueryClient();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canCertify =
    canWrite || userRoles.includes("dqo") || userRoles.includes("admin");

  const profilesQuery = useQuery({
    queryKey: ["readiness-v2", "profiles"],
    queryFn: () => endpoints.readinessV2.profiles(),
    staleTime: 5 * 60_000,
  });

  const [profileCode, setProfileCode] = useState<string | null>(null);
  const [showCertify, setShowCertify] = useState(false);
  const [showDpia, setShowDpia] = useState(false);

  useEffect(() => {
    if (profileCode || !profilesQuery.data) return;
    const def = profilesQuery.data.find((p) => p.is_default);
    setProfileCode(def?.code ?? profilesQuery.data[0]?.code ?? null);
  }, [profilesQuery.data, profileCode]);

  const assessmentQuery = useQuery({
    queryKey: ["readiness-v2", "latest", datasetId, profileCode],
    queryFn: () =>
      endpoints.readinessV2.latest(datasetId, profileCode ?? undefined),
    enabled: !!profileCode,
    retry: (count, err: unknown) => {
      if (err instanceof ApiError && err.status === 404) return false;
      return count < 2;
    },
  });

  const assessMutation = useMutation({
    mutationFn: () =>
      endpoints.readinessV2.assess(datasetId, profileCode ?? undefined),
    onSuccess: (data) => {
      toast.success(`Đã chấm — ${tierLabel(data.tier)} (${data.score.toFixed(1)})`);
      qc.invalidateQueries({ queryKey: ["readiness-v2"] });
    },
    onError: (err: unknown) => {
      toast.error("Chấm thất bại", {
        description: err instanceof Error ? err.message : "Lỗi không xác định",
      });
    },
  });

  const transitionMutation = useMutation({
    mutationFn: ({
      assessmentId,
      to,
      reason,
    }: {
      assessmentId: number;
      to: ReadinessV2AssessmentState;
      reason?: string;
    }) => endpoints.readinessV2.transition(assessmentId, to, reason),
    onSuccess: (data) => {
      toast.success(`State → ${data.state}`);
      qc.invalidateQueries({ queryKey: ["readiness-v2"] });
    },
    onError: (err: unknown) => {
      toast.error("Transition thất bại", {
        description: err instanceof Error ? err.message : "Lỗi không xác định",
      });
    },
  });

  const isLoading =
    profilesQuery.isLoading || (assessmentQuery.isLoading && !!profileCode);
  const noAssessment =
    assessmentQuery.isError &&
    assessmentQuery.error instanceof ApiError &&
    assessmentQuery.error.status === 404;

  const headerTier = assessmentQuery.data?.tier;
  const headerScoreRaw = assessmentQuery.data?.score;
  const headerScore =
    headerScoreRaw === undefined || headerScoreRaw === null
      ? undefined
      : Number(headerScoreRaw);

  const a = assessmentQuery.data;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[1fr_280px] gap-4">
      {/* Main column */}
      <div className="space-y-4 min-w-0">
        {/* ===== Header bar ===== */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-1">
          <div className="flex items-center gap-3">
            {headerTier !== undefined ? (
              <>
                <TierBadge tier={headerTier} size="lg" />
                <div>
                  <div className="text-xs text-muted-foreground">Score</div>
                  <div className="text-2xl font-semibold tabular-nums">
                    {headerScore?.toFixed(1) ?? "—"}
                    <span className="text-xs text-muted-foreground ml-1">
                      /100
                    </span>
                  </div>
                </div>
                {a && <StateBadge state={a.state} />}
              </>
            ) : (
              <div className="text-sm text-muted-foreground">
                Chưa có đánh giá v2 cho profile này
              </div>
            )}
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {profilesQuery.data && profileCode && (
              <ProfileSelector
                profiles={profilesQuery.data}
                value={profileCode}
                onChange={setProfileCode}
                disabled={assessMutation.isPending}
              />
            )}
            {canWrite && (
              <Button
                size="sm"
                onClick={() => assessMutation.mutate()}
                disabled={assessMutation.isPending || !profileCode}
              >
                {assessMutation.isPending ? (
                  <Loader2 className="size-3.5 mr-1.5 animate-spin" />
                ) : a ? (
                  <RefreshCcw className="size-3.5 mr-1.5" />
                ) : (
                  <Sparkles className="size-3.5 mr-1.5" />
                )}
                {assessMutation.isPending
                  ? "Đang chấm..."
                  : a
                    ? "Chấm lại"
                    : "Chấm AI ngay"}
              </Button>
            )}
          </div>
        </div>

        {/* ===== Lifecycle action bar ===== */}
        {a && canWrite && (
          <LifecycleActions
            assessment={a}
            canCertify={canCertify}
            onTransition={(to, reason) =>
              transitionMutation.mutate({ assessmentId: a.id, to, reason })
            }
            transitionPending={transitionMutation.isPending}
            onOpenCertify={() => setShowCertify(true)}
          />
        )}

        {/* ===== Veto warning ===== */}
        {a?.veto_failed && a.veto_failed.length > 0 && (
          <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 flex items-start gap-2.5">
            <AlertTriangle className="size-4 text-destructive shrink-0 mt-0.5" />
            <div className="text-sm flex-1">
              <div className="font-medium text-destructive">
                Hard-veto đang chặn: tier bị ép về 0 dù score có cao
              </div>
              <div className="text-xs text-muted-foreground mt-1">
                Measures vi phạm:
                <span className="ml-1">
                  {a.veto_failed.map((c) => (
                    <Badge key={c} variant="outline" className="ml-1 text-[10px]">
                      {c}
                    </Badge>
                  ))}
                </span>
              </div>
              {canWrite &&
                a.veto_failed.some((c) =>
                  c.startsWith("risk.privacy"),
                ) && (
                  <div className="mt-2">
                    <Button
                      size="sm"
                      onClick={() => setShowDpia(true)}
                      variant="outline"
                    >
                      <FileSignature className="size-3.5 mr-1.5" />
                      Bắt đầu DPIA để lift veto
                    </Button>
                  </div>
                )}
            </div>
          </div>
        )}

        {/* ===== Body ===== */}
        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-44" />
            ))}
          </div>
        ) : noAssessment ? (
          <Card>
            <CardContent>
              <EmptyState
                icon={Sparkles}
                title="Chưa có v2 assessment"
                description={
                  canWrite
                    ? "Bấm 'Chấm AI ngay' để chạy assessment đầu tiên cho profile này."
                    : "Yêu cầu data steward chấm cho dataset này."
                }
                action={
                  canWrite ? (
                    <Button
                      onClick={() => assessMutation.mutate()}
                      disabled={assessMutation.isPending || !profileCode}
                    >
                      {assessMutation.isPending && (
                        <Loader2 className="size-4 mr-2 animate-spin" />
                      )}
                      Chấm AI ngay
                    </Button>
                  ) : undefined
                }
              />
            </CardContent>
          </Card>
        ) : a ? (
          <Tabs defaultValue="overview">
            <TabsList>
              <TabsTrigger value="overview">Pillars</TabsTrigger>
              <TabsTrigger value="compliance">Compliance</TabsTrigger>
              <TabsTrigger value="ml">ML &amp; Drift</TabsTrigger>
            </TabsList>
            <TabsContent value="overview" className="pt-3">
              <PillarGrid assessment={a} />
            </TabsContent>
            <TabsContent value="compliance" className="pt-3">
              {profileCode && (
                <ComplianceTab datasetId={datasetId} profileCode={profileCode} />
              )}
            </TabsContent>
            <TabsContent value="ml" className="pt-3">
              <MLScorecardTab datasetId={datasetId} canWrite={canWrite} />
            </TabsContent>
          </Tabs>
        ) : null}

        {/* ===== Footer meta ===== */}
        {a && (
          <div className="text-[11px] text-muted-foreground px-1 flex flex-wrap gap-x-4 gap-y-1">
            <span>
              Computed:{" "}
              <span className="font-mono">
                {a.computed_at
                  ? new Date(a.computed_at).toLocaleString("vi-VN")
                  : "—"}
              </span>
            </span>
            {a.computed_by && (
              <span>
                By: <span className="font-mono">{a.computed_by}</span>
              </span>
            )}
            {a.certified_at && (
              <span>
                Certified:{" "}
                <span className="font-mono">
                  {new Date(a.certified_at).toLocaleDateString("vi-VN")}
                </span>
              </span>
            )}
            {a.expires_at && (
              <span>
                Expires:{" "}
                <span className="font-mono">
                  {new Date(a.expires_at).toLocaleDateString("vi-VN")}
                </span>
              </span>
            )}
          </div>
        )}
      </div>

      {/* History sidebar */}
      <Card className="h-fit lg:sticky lg:top-20">
        <CardContent className="pt-5 space-y-3">
          <div className="text-sm font-semibold flex items-center gap-2">
            Lịch sử chấm
          </div>
          {profileCode && (
            <ReadinessHistory datasetId={datasetId} profileCode={profileCode} />
          )}
        </CardContent>
      </Card>

      {a && (
        <CertifyDialog
          datasetId={datasetId}
          assessment={a}
          open={showCertify}
          onOpenChange={setShowCertify}
        />
      )}
      <DPIADialog
        datasetId={datasetId}
        open={showDpia}
        onOpenChange={setShowDpia}
        detectedPiiTypes={extractDetectedPiiTypes(a)}
      />
    </div>
  );
}

function extractDetectedPiiTypes(a: ReadinessV2Assessment | undefined): string[] {
  if (!a) return [];
  const piiResult = a.measure_results.find(
    (m) => m.measure_code === "risk.privacy.pii_detected",
  );
  if (!piiResult || !piiResult.raw_value) return [];
  const detected = (piiResult.raw_value as { detected?: Array<{ types: string[] }> })
    .detected;
  if (!Array.isArray(detected)) return [];
  const types = new Set<string>();
  for (const d of detected) {
    if (Array.isArray(d.types)) d.types.forEach((t) => types.add(t));
  }
  return Array.from(types);
}

function LifecycleActions({
  assessment,
  canCertify,
  onTransition,
  transitionPending,
  onOpenCertify,
}: {
  assessment: ReadinessV2Assessment;
  canCertify: boolean;
  onTransition: (to: ReadinessV2AssessmentState, reason?: string) => void;
  transitionPending: boolean;
  onOpenCertify: () => void;
}) {
  const state = assessment.state;
  const slug = `cert_${assessment.id}.pdf`;

  return (
    <div className="flex flex-wrap items-center gap-2 px-1 py-2 rounded-lg border border-border bg-muted/30">
      <span className="text-[11px] text-muted-foreground uppercase tracking-wider">
        Lifecycle:
      </span>

      {state === "computed" && (
        <>
          <Button
            size="sm"
            variant="outline"
            disabled={transitionPending}
            onClick={() => onTransition("reviewed")}
          >
            <Check className="size-3.5 mr-1.5" /> Mark reviewed
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={transitionPending}
            onClick={() => onTransition("rejected", "Computed assessment rejected")}
          >
            <X className="size-3.5 mr-1.5" /> Reject
          </Button>
        </>
      )}

      {state === "reviewed" && (
        <>
          {canCertify && (
            <Button size="sm" onClick={onOpenCertify} disabled={transitionPending}>
              <Award className="size-3.5 mr-1.5" /> Cấp chứng chỉ
            </Button>
          )}
          <Button
            size="sm"
            variant="outline"
            disabled={transitionPending}
            onClick={() => onTransition("rejected", "Reviewed assessment rejected")}
          >
            <X className="size-3.5 mr-1.5" /> Reject
          </Button>
        </>
      )}

      {state === "certified" && (
        <>
          <DownloadCertButton assessmentId={assessment.id} filename={slug} />
          <Button
            size="sm"
            variant="outline"
            disabled={transitionPending}
            onClick={() => onTransition("in_use")}
          >
            Đưa vào sử dụng
          </Button>
        </>
      )}

      {state === "in_use" && (
        <DownloadCertButton assessmentId={assessment.id} filename={slug} />
      )}

      {(state === "expired" || state === "re_certify_required") && (
        <span className="text-xs text-amber-700 dark:text-amber-300">
          Chứng chỉ đã hết hạn — chấm lại để tạo assessment mới.
        </span>
      )}
    </div>
  );
}

function PillarGrid({ assessment }: { assessment: ReadinessV2Assessment }) {
  const byPillar = new Map<ReadinessV2Pillar, ReadinessV2MeasureResult[]>();
  for (const m of assessment.measure_results) {
    if (!byPillar.has(m.measure_pillar)) byPillar.set(m.measure_pillar, []);
    byPillar.get(m.measure_pillar)!.push(m);
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {PILLARS.map((p) => (
        <PillarCard
          key={p}
          pillar={p}
          summary={
            assessment.pillar_scores[p] ?? {
              tier: 0,
              score: 0,
              measure_count: 0,
            }
          }
          measures={byPillar.get(p) ?? []}
        />
      ))}
    </div>
  );
}
