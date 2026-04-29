"use client";

import { useQuery } from "@tanstack/react-query";
import { Clock } from "lucide-react";
import { endpoints, type ReadinessV2Assessment } from "@/lib/endpoints";
import { Skeleton } from "@/components/ui/skeleton";
import { TierBadge } from "@/components/app/tier-badge";
import { StateBadge } from "@/components/app/state-badge";
import { EmptyState } from "@/components/app/empty-state";

export function ReadinessHistory({
  datasetId,
  profileCode,
}: {
  datasetId: number;
  profileCode: string;
}) {
  const query = useQuery({
    queryKey: ["readiness-v2", "history", datasetId, profileCode],
    queryFn: () => endpoints.readinessV2.history(datasetId, profileCode, 20),
    enabled: !!profileCode,
  });

  if (query.isLoading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 3 }).map((_, i) => (
          <Skeleton key={i} className="h-14" />
        ))}
      </div>
    );
  }

  if (!query.data || query.data.length === 0) {
    return (
      <EmptyState
        icon={Clock}
        title="Chưa có lịch sử"
        description="Lịch sử các lần chấm sẽ xuất hiện ở đây."
        size="sm"
      />
    );
  }

  return (
    <ol className="relative border-l border-border ml-2 space-y-3 py-2">
      {query.data.map((a, i) => (
        <HistoryEntry key={a.id} assessment={a} isLatest={i === 0} />
      ))}
    </ol>
  );
}

function HistoryEntry({
  assessment,
  isLatest,
}: {
  assessment: ReadinessV2Assessment;
  isLatest: boolean;
}) {
  const ts = new Date(assessment.computed_at).toLocaleString("vi-VN");
  const score = Number(assessment.score);
  return (
    <li className="ml-6 relative">
      <span
        className="absolute -left-[1.6rem] top-1.5 size-3 rounded-full ring-2 ring-background"
        style={{
          backgroundColor: isLatest
            ? "rgb(var(--color-primary))"
            : "rgb(148 163 184)",
        }}
      />
      <div className="flex items-center gap-2 flex-wrap">
        <TierBadge tier={assessment.tier} size="sm" showLabel={false} />
        <span className="text-sm tabular-nums font-semibold">
          {score.toFixed(1)}
        </span>
        <StateBadge state={assessment.state} />
        {isLatest && (
          <span className="text-[10px] uppercase tracking-wider text-primary font-semibold">
            latest
          </span>
        )}
      </div>
      <div className="text-[11px] text-muted-foreground mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
        <span>{ts}</span>
        {assessment.computed_by && (
          <span className="font-mono">by {assessment.computed_by}</span>
        )}
        {assessment.expires_at && (
          <span>
            expires {new Date(assessment.expires_at).toLocaleDateString("vi-VN")}
          </span>
        )}
        {assessment.veto_failed && assessment.veto_failed.length > 0 && (
          <span className="text-destructive">
            veto: {assessment.veto_failed.length}
          </span>
        )}
      </div>
    </li>
  );
}
