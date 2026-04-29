"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Loader2, RefreshCcw, Sparkles } from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type ReadinessV2Assessment,
  type ReadinessV2MeasureResult,
  type ReadinessV2Pillar,
} from "@/lib/endpoints";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/app/empty-state";
import { TierBadge, tierLabel } from "@/components/app/tier-badge";
import { ProfileSelector } from "@/components/app/profile-selector";
import { PillarCard } from "@/components/app/pillar-card";

const PILLARS: ReadinessV2Pillar[] = ["A", "B", "C", "D", "E"];

export function ReadinessV2Tab({
  datasetId,
  canWrite,
}: {
  datasetId: number;
  canWrite: boolean;
}) {
  const qc = useQueryClient();

  const profilesQuery = useQuery({
    queryKey: ["readiness-v2", "profiles"],
    queryFn: () => endpoints.readinessV2.profiles(),
    staleTime: 5 * 60_000,
  });

  const [profileCode, setProfileCode] = useState<string | null>(null);

  // Initialize profile to default once profiles load.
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
      // 404 = no assessment yet — don't retry, render CTA.
      if (err instanceof ApiError && err.status === 404) return false;
      return count < 2;
    },
  });

  const assessMutation = useMutation({
    mutationFn: () =>
      endpoints.readinessV2.assess(datasetId, profileCode ?? undefined),
    onSuccess: (data) => {
      toast.success(`Đã chấm — ${tierLabel(data.tier)} (${data.score.toFixed(1)})`);
      qc.invalidateQueries({ queryKey: ["readiness-v2", "latest", datasetId] });
    },
    onError: (err: unknown) => {
      toast.error("Chấm thất bại", {
        description: err instanceof Error ? err.message : "Lỗi không xác định",
      });
    },
  });

  const isLoading = profilesQuery.isLoading || (assessmentQuery.isLoading && !!profileCode);
  const noAssessment =
    assessmentQuery.isError &&
    assessmentQuery.error instanceof ApiError &&
    assessmentQuery.error.status === 404;

  // Header — coerce numeric fields defensively (some serializers stringify Decimals).
  const headerTier = assessmentQuery.data?.tier;
  const headerScoreRaw = assessmentQuery.data?.score;
  const headerScore =
    headerScoreRaw === undefined || headerScoreRaw === null
      ? undefined
      : Number(headerScoreRaw);

  return (
    <div className="space-y-4">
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
                  <span className="text-xs text-muted-foreground ml-1">/100</span>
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
              ) : assessmentQuery.data ? (
                <RefreshCcw className="size-3.5 mr-1.5" />
              ) : (
                <Sparkles className="size-3.5 mr-1.5" />
              )}
              {assessMutation.isPending
                ? "Đang chấm..."
                : assessmentQuery.data
                  ? "Chấm lại"
                  : "Chấm AI ngay"}
            </Button>
          )}
        </div>
      </div>

      {/* ===== Veto warning ===== */}
      {assessmentQuery.data?.veto_failed && assessmentQuery.data.veto_failed.length > 0 && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 flex items-start gap-2.5">
          <AlertTriangle className="size-4 text-destructive shrink-0 mt-0.5" />
          <div className="text-sm">
            <div className="font-medium text-destructive">
              Hard-veto đang chặn: tier bị ép về 0 dù score có cao
            </div>
            <div className="text-xs text-muted-foreground mt-1">
              Measures vi phạm:
              <span className="ml-1 font-mono">
                {assessmentQuery.data.veto_failed.map((c) => (
                  <Badge key={c} variant="outline" className="ml-1 text-[10px]">
                    {c}
                  </Badge>
                ))}
              </span>
            </div>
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
      ) : assessmentQuery.data ? (
        <PillarGrid assessment={assessmentQuery.data} />
      ) : null}

      {/* ===== Footer meta ===== */}
      {assessmentQuery.data && (
        <div className="text-[11px] text-muted-foreground px-1 flex flex-wrap gap-x-4 gap-y-1">
          <span>
            Computed at:{" "}
            <span className="font-mono">
              {assessmentQuery.data.computed_at ? new Date(assessmentQuery.data.computed_at).toLocaleString("vi-VN") : "—"}
            </span>
          </span>
          {assessmentQuery.data.computed_by && (
            <span>By: <span className="font-mono">{assessmentQuery.data.computed_by}</span></span>
          )}
          <span>
            State: <span className="font-mono">{assessmentQuery.data.state}</span>
          </span>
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
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {PILLARS.map((p) => (
        <PillarCard
          key={p}
          pillar={p}
          summary={
            assessment.pillar_scores[p] ?? { tier: 0, score: 0, measure_count: 0 }
          }
          measures={byPillar.get(p) ?? []}
        />
      ))}
    </div>
  );
}
