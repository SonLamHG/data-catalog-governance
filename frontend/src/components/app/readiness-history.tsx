"use client";

import { useQuery } from "@tanstack/react-query";
import { Clock } from "lucide-react";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  YAxis,
} from "recharts";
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
    <div className="space-y-3">
      <HistorySparkline data={query.data} />
      <ol className="relative border-l border-border ml-2 space-y-3 py-2">
        {query.data.map((a, i) => (
          <HistoryEntry key={a.id} assessment={a} isLatest={i === 0} />
        ))}
      </ol>
    </div>
  );
}

function HistorySparkline({ data }: { data: ReadinessV2Assessment[] }) {
  if (data.length < 2) return null;

  // history returns latest-first; reverse so chart reads left→right by time
  const points = [...data].reverse().map((a) => ({
    score: Number(a.score),
    when: new Date(a.computed_at).toLocaleDateString("vi-VN"),
  }));
  const scores = points.map((p) => p.score);
  const min = Math.min(...scores);
  const max = Math.max(...scores);

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-[10px] text-muted-foreground">
        <span>Score trend ({data.length} lần)</span>
        <span className="font-mono tabular-nums">
          {min.toFixed(0)}–{max.toFixed(0)}
        </span>
      </div>
      <div className="h-12 -mx-1">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={points}
            margin={{ top: 4, right: 4, bottom: 4, left: 4 }}
          >
            <YAxis hide domain={["auto", "auto"]} />
            <Tooltip
              contentStyle={{
                background: "var(--popover)",
                border: "1px solid var(--border)",
                borderRadius: 4,
                fontSize: 10,
                padding: "2px 6px",
              }}
              labelStyle={{ color: "var(--popover-foreground)" }}
              formatter={(val) => {
                const n = typeof val === "number" ? val : Number(val ?? 0);
                return [
                  Number.isFinite(n) ? n.toFixed(1) : "—",
                  "Score",
                ];
              }}
              labelFormatter={(_label, payload) => {
                const p = payload?.[0]?.payload as
                  | { when?: string }
                  | undefined;
                return p?.when ?? "";
              }}
            />
            <Line
              type="monotone"
              dataKey="score"
              stroke="oklch(0.55 0.22 264.4)"
              strokeWidth={1.5}
              dot={false}
              activeDot={{ r: 3 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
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
        {(assessment.computed_by_name || assessment.computed_by) && (
          <span>
            by{" "}
            {assessment.computed_by_name ??
              (assessment.computed_by === "system"
                ? "Hệ thống"
                : assessment.computed_by?.startsWith("user:")
                  ? `User #${assessment.computed_by.slice(5)}`
                  : assessment.computed_by)}
          </span>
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
