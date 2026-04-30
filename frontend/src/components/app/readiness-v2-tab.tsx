"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Activity,
  AlertTriangle,
  Award,
  CheckCircle2,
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
import { ScoreRing } from "@/components/app/score-ring";
import {
  LifecycleStepper,
  type LifecycleStep,
} from "@/components/app/lifecycle-stepper";
import { AssessmentDeltaPill } from "@/components/app/assessment-delta-pill";
import { FileSignature } from "lucide-react";

const PILLARS: ReadinessV2Pillar[] = ["A", "B", "C", "D", "E"];

const LIFECYCLE_STEPS: LifecycleStep[] = [
  { key: "computed", label: "Computed", icon: Sparkles },
  { key: "reviewed", label: "Reviewed", icon: CheckCircle2 },
  { key: "certified", label: "Certified", icon: Award },
  { key: "in_use", label: "In Use", icon: Activity },
  { key: "renewal", label: "Renewal", icon: RefreshCcw },
];

function stateToIndex(state: ReadinessV2AssessmentState): number {
  switch (state) {
    case "computed":
      return 0;
    case "reviewed":
      return 1;
    case "certified":
      return 2;
    case "in_use":
      return 3;
    case "expired":
    case "re_certify_required":
      return 4;
    default:
      return -1;
  }
}

function nextActionIndex(state: ReadinessV2AssessmentState): number | null {
  switch (state) {
    case "computed":
      return 1;
    case "reviewed":
      return 2;
    case "certified":
      return 3;
    case "expired":
    case "re_certify_required":
      return 4;
    default:
      return null;
  }
}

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

  const historyQuery = useQuery({
    queryKey: ["readiness-v2", "history", datasetId, profileCode],
    queryFn: () =>
      endpoints.readinessV2.history(datasetId, profileCode!, 20),
    enabled: !!profileCode,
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

  const a = assessmentQuery.data;

  const previousScore = ((): number | null => {
    const h = historyQuery.data;
    if (!h || h.length < 2 || !a) return null;
    // history returns latest-first; index 0 is current `a`, index 1 is previous
    const prev = h.find((x) => x.id !== a.id);
    return prev ? Number(prev.score) : null;
  })();

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[1fr_280px] gap-4">
      {/* Main column */}
      <div className="space-y-4 min-w-0">
        {/* ===== Header bar ===== */}
        <div className="flex flex-wrap items-center justify-between gap-4 px-1">
          <div className="flex items-center gap-4 min-w-0">
            {a ? (
              <>
                <ScoreRing
                  score={Number(a.score)}
                  tier={a.tier}
                  size="lg"
                  label="Score"
                />
                <div className="space-y-1.5 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <TierBadge tier={a.tier} size="lg" />
                    <StateBadge state={a.state} />
                    <AssessmentDeltaPill
                      current={Number(a.score)}
                      previous={previousScore}
                    />
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {tierLabel(a.tier)}
                  </div>
                </div>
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

        {/* ===== Lifecycle stepper ===== */}
        {a && (
          <LifecycleSection
            assessment={a}
            canWrite={canWrite}
            canCertify={canCertify}
            onTransition={(to, reason) =>
              transitionMutation.mutate({ assessmentId: a.id, to, reason })
            }
            onOpenCertify={() => setShowCertify(true)}
            onAssess={() => assessMutation.mutate()}
            transitionPending={transitionMutation.isPending}
            assessPending={assessMutation.isPending}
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

function LifecycleSection({
  assessment,
  canWrite,
  canCertify,
  onTransition,
  onOpenCertify,
  onAssess,
  transitionPending,
  assessPending,
}: {
  assessment: ReadinessV2Assessment;
  canWrite: boolean;
  canCertify: boolean;
  onTransition: (to: ReadinessV2AssessmentState, reason?: string) => void;
  onOpenCertify: () => void;
  onAssess: () => void;
  transitionPending: boolean;
  assessPending: boolean;
}) {
  const state = assessment.state;
  const slug = `cert_${assessment.id}.pdf`;
  const pending = transitionPending || assessPending;

  if (state === "rejected") {
    return (
      <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 flex items-start gap-2.5">
        <X className="size-4 text-destructive shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <div className="text-sm font-medium text-destructive">Đã từ chối</div>
          <div className="text-xs text-muted-foreground mt-1">
            Assessment này đã bị reject. Chấm lại để tạo phiên đánh giá mới.
          </div>
        </div>
        {canWrite && (
          <Button size="sm" onClick={onAssess} disabled={pending}>
            {assessPending ? (
              <Loader2 className="size-3.5 mr-1.5 animate-spin" />
            ) : (
              <Sparkles className="size-3.5 mr-1.5" />
            )}
            Chấm lại
          </Button>
        )}
      </div>
    );
  }

  const currentIndex = stateToIndex(state);
  const next = nextActionIndex(state);
  const allowedIdx =
    next === 1 && canWrite
      ? 1
      : next === 2 && canCertify
        ? 2
        : next === 3 && canWrite
          ? 3
          : next === 4 && canWrite
            ? 4
            : -1;

  const disabledIndices = LIFECYCLE_STEPS.map((_, i) => i).filter(
    (i) => i !== allowedIdx,
  );

  const handleClick = (_step: LifecycleStep, idx: number) => {
    if (idx === 1) onTransition("reviewed");
    else if (idx === 2) onOpenCertify();
    else if (idx === 3) onTransition("in_use");
    else if (idx === 4) onAssess();
  };

  const showRejectBtn =
    (state === "computed" || state === "reviewed") && canWrite;
  const showDownload = state === "certified" || state === "in_use";

  return (
    <Card>
      <CardContent className="pt-4 pb-4 space-y-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <span className="text-[11px] text-muted-foreground uppercase tracking-wider">
            Lifecycle
          </span>
          {(showRejectBtn || showDownload) && (
            <div className="flex items-center gap-2">
              {showRejectBtn && (
                <Button
                  variant="outline"
                  size="sm"
                  disabled={pending}
                  onClick={() =>
                    onTransition(
                      "rejected",
                      `Manual reject from ${state} state`,
                    )
                  }
                >
                  <X className="size-3.5 mr-1.5" /> Reject
                </Button>
              )}
              {showDownload && (
                <DownloadCertButton
                  assessmentId={assessment.id}
                  filename={slug}
                />
              )}
            </div>
          )}
        </div>
        <LifecycleStepper
          steps={LIFECYCLE_STEPS}
          currentIndex={currentIndex}
          onStepClick={allowedIdx >= 0 ? handleClick : undefined}
          disabledIndices={disabledIndices}
          pending={pending}
        />
      </CardContent>
    </Card>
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
