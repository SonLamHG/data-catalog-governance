"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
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
import { relativeTime } from "@/lib/format";
import { useI18n, useTranslations } from "@/lib/i18n";
import { useAsyncAssess } from "@/lib/hooks/use-async-assess";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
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
import { VetoBanner } from "@/components/app/veto-banner";

const PILLARS: ReadinessV2Pillar[] = ["A", "B", "C", "D", "E"];

const LIFECYCLE_STEPS: LifecycleStep[] = [
  { key: "computed", label: "Computed", icon: Sparkles },
  { key: "reviewing", label: "Reviewing", icon: CheckCircle2 },
  { key: "certified", label: "Certified", icon: Award },
];

function stateToIndex(state: ReadinessV2AssessmentState): number {
  switch (state) {
    case "computed":
      return 0;
    case "reviewing":
      return 1;
    case "certified":
      return 2;
    // `expired` reuses the Certified step (cert was earned, just lapsed).
    // The state badge + Re-assess button surface the renewal action.
    case "expired":
      return 2;
    default:
      return -1;
  }
}

function nextActionIndex(state: ReadinessV2AssessmentState): number | null {
  switch (state) {
    case "computed":
      return 1;
    case "reviewing":
      return 2;
    // After cert (or expiry), no further stepper action — Re-assess button
    // handles the renewal flow.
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

  const [profileOverride, setProfileOverride] = useState<string | null>(null);
  const [showCertify, setShowCertify] = useState(false);
  const [showDpia, setShowDpia] = useState(false);

  // Derive selected profile from user override + catalog default. Avoids the
  // useEffect+setState cascade that flips controlled inputs uncontrolled→controlled.
  const profileCode =
    profileOverride ??
    profilesQuery.data?.find((p) => p.is_default)?.code ??
    profilesQuery.data?.[0]?.code ??
    null;
  const setProfileCode = setProfileOverride;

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

  const t = useTranslations();

  // Phase 3 — async assess. Polls /scan-jobs/{id} until terminal. In dev
  // (eager Celery), the task runs inline so the first poll already returns
  // 'completed'; in prod the user sees a "Worker running..." button label
  // until the job finishes.
  const asyncAssess = useAsyncAssess(datasetId, {
    onCompleted: (job) => {
      const tier = job.tier ?? 0;
      const score = job.score ?? 0;
      toast.success(
        t("assess.async.completed", { tier, score: score.toFixed(1) }),
      );
    },
    onFailed: (job) => {
      toast.error(t("assess.async.failed"), {
        description: job.error ?? job.error_type ?? undefined,
      });
    },
  });

  // Compatibility shim — existing call sites use `assessMutation.mutate()` and
  // `assessMutation.isPending`. Map to the async hook so we don't have to
  // refactor every JSX site below.
  const assessMutation = {
    mutate: () => asyncAssess.trigger(profileCode ?? undefined),
    isPending: asyncAssess.isPending,
  };

  function assessButtonLabel(): string {
    if (asyncAssess.phase === "pending") return t("assess.async.queued");
    if (asyncAssess.phase === "running") return t("assess.async.running");
    return a ? t("assess.button.recompute") : t("assess.button.first");
  }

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
                    <TierBadge tier={a.tier} variant="ring" size="md" />
                    <StateBadge state={a.state} />
                    <AssessmentDeltaPill
                      current={Number(a.score)}
                      previous={previousScore}
                    />
                  </div>
                  <div className="text-sm font-medium text-foreground">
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
          <div className="flex flex-col items-stretch gap-2 shrink-0 w-full sm:w-[16rem]">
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
                size="lg"
                onClick={() => assessMutation.mutate()}
                disabled={assessMutation.isPending || !profileCode}
              >
                {assessMutation.isPending ? (
                  <Loader2 className="animate-spin" />
                ) : a ? (
                  <RefreshCcw />
                ) : (
                  <Sparkles />
                )}
                {assessButtonLabel()}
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
              transitionMutation.mutateAsync({ assessmentId: a.id, to, reason })
            }
            onOpenCertify={() => setShowCertify(true)}
            onAssess={() => assessMutation.mutate()}
            transitionPending={transitionMutation.isPending}
            assessPending={assessMutation.isPending}
          />
        )}

        {/* ===== Veto warning ===== */}
        {a?.veto_failed && a.veto_failed.length > 0 && (
          <VetoBanner
            vetoCodes={a.veto_failed}
            measureResults={a.measure_results}
            canWrite={canWrite}
            onOpenDpia={() => setShowDpia(true)}
          />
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
                    ? "Bấm 'Chấm tự động' để chạy assessment đầu tiên cho profile này (rule-based, deterministic)."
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
                      {assessButtonLabel()}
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
  onTransition: (
    to: ReadinessV2AssessmentState,
    reason?: string,
  ) => Promise<unknown>;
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
    if (idx === 1) onTransition("reviewing");
    else if (idx === 2) onOpenCertify();
  };

  const showRejectBtn =
    (state === "computed" || state === "reviewing") && canWrite;
  const showApproveBtn = state === "reviewing" && canCertify;
  const showDownload = state === "certified" || state === "expired";

  return (
    <Card>
      <CardContent className="space-y-3">
        <span className="text-[11px] text-muted-foreground uppercase tracking-wider font-medium">
          Lifecycle
        </span>
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_220px] gap-4 lg:gap-6 items-start">
          <LifecycleStepper
            steps={LIFECYCLE_STEPS}
            currentIndex={currentIndex}
            onStepClick={allowedIdx >= 0 ? handleClick : undefined}
            disabledIndices={disabledIndices}
            pending={pending}
          />
          <AssessmentMetaPanel
            assessment={assessment}
            showRejectBtn={showRejectBtn}
            showApproveBtn={showApproveBtn}
            showDownload={showDownload}
            slug={slug}
            pending={pending}
            onReject={async () => {
              // Reject = audit the rejection, then re-assess for a fresh score.
              await onTransition("rejected", `Manual reject from ${state} state`);
              onAssess();
            }}
            onApprove={onOpenCertify}
          />
        </div>
      </CardContent>
    </Card>
  );
}

function AssessmentMetaPanel({
  assessment: a,
  showRejectBtn,
  showApproveBtn,
  showDownload,
  slug,
  pending,
  onReject,
  onApprove,
}: {
  assessment: ReadinessV2Assessment;
  showRejectBtn: boolean;
  showApproveBtn: boolean;
  showDownload: boolean;
  slug: string;
  pending: boolean;
  onReject: () => void;
  onApprove: () => void;
}) {
  const locale = useI18n((s) => s.locale);

  const fmtDate = (iso: string | null) =>
    iso ? new Date(iso).toLocaleDateString("vi-VN") : "—";

  // Prefer the server-resolved display name; fall back to the raw tag only
  // when the backend couldn't map it (e.g. unknown user id, future tag).
  const fmtBy = (
    name: string | null | undefined,
    raw: string | null | undefined,
  ) => {
    if (name) return name;
    if (!raw) return null;
    if (raw === "system") return "Hệ thống";
    if (raw.startsWith("user:")) return `User #${raw.slice(5)}`;
    return raw;
  };

  const computedBy = fmtBy(a.computed_by_name, a.computed_by);
  const certifiedBy = a.certified_by_name ?? (a.certified_by ? `User #${a.certified_by}` : null);

  return (
    <div className="lg:border-l lg:pl-4 border-border space-y-3">
      <div className="space-y-1 text-xs text-muted-foreground leading-relaxed">
        <p>
          <span>Chấm </span>
          <span
            className="text-foreground/90 font-medium"
            title={a.computed_at ?? undefined}
          >
            {relativeTime(a.computed_at, locale)}
          </span>
          {computedBy && (
            <>
              <span className="mx-1 opacity-40">·</span>
              <span className="text-foreground/80">{computedBy}</span>
            </>
          )}
        </p>
        {a.certified_at && (
          <p>
            <span>Certified </span>
            <span className="text-foreground/90">{fmtDate(a.certified_at)}</span>
            {certifiedBy && (
              <>
                <span className="mx-1 opacity-40">·</span>
                <span className="text-foreground/80">{certifiedBy}</span>
              </>
            )}
          </p>
        )}
        {a.expires_at && (
          <p>
            <span>Hết hạn </span>
            <span className="text-foreground/90">{fmtDate(a.expires_at)}</span>
          </p>
        )}
      </div>
      {(showRejectBtn || showApproveBtn || showDownload) && (
        <div className="pt-2 border-t border-border flex flex-wrap gap-2">
          {showApproveBtn && (
            <Button
              size="sm"
              disabled={pending}
              onClick={onApprove}
              className="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white"
            >
              Approve
            </Button>
          )}
          {showRejectBtn && (
            <Button
              variant="destructive"
              size="sm"
              disabled={pending}
              onClick={onReject}
              className="flex-1"
            >
              Reject
            </Button>
          )}
          {showDownload && (
            <DownloadCertButton assessmentId={a.id} filename={slug} />
          )}
        </div>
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
    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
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
