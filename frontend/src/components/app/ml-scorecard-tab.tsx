"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertTriangle,
  Award,
  Camera,
  Loader2,
  TrendingUp,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type ReadinessV2Snapshot,
} from "@/lib/endpoints";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/app/empty-state";
import { cn } from "@/lib/utils";
import { relativeTime } from "@/lib/format";

const PSI_MILD = 0.1;
const PSI_SEVERE = 0.25;

const SEVERITY_CLS: Record<string, string> = {
  none: "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
  mild: "bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300",
  severe: "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300",
};

const SEVERITY_LABEL: Record<string, string> = {
  none: "Ổn định",
  mild: "Drift nhẹ",
  severe: "Drift nghiêm trọng",
};

export function MLScorecardTab({
  datasetId,
  canWrite,
}: {
  datasetId: number;
  canWrite: boolean;
}) {
  const driftQuery = useQuery({
    queryKey: ["readiness-v2", "drift", datasetId],
    queryFn: () => endpoints.readinessV2.drift(datasetId, 30),
  });

  const snapshotsQuery = useQuery({
    queryKey: ["readiness-v2", "snapshots", datasetId],
    queryFn: () => endpoints.readinessV2.listSnapshots(datasetId, 30),
  });

  const isLoading = driftQuery.isLoading || snapshotsQuery.isLoading;
  const drift = driftQuery.data;
  const snapshots = snapshotsQuery.data ?? [];

  if (isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-44" />
        <Skeleton className="h-32" />
      </div>
    );
  }

  if (snapshots.length === 0) {
    return (
      <Card>
        <CardContent>
          <EmptyState
            icon={Camera}
            title="Chưa có snapshot nào"
            description="Snapshots được tạo tự động khi assess với source connection. Cần connect dataset tới Postgres để bắt đầu drift detection."
          />
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <DriftTrendCard drift={drift} hasBaseline={drift?.baseline_snapshot_id != null} />
      <BaselineCard
        snapshots={snapshots}
        baselineId={drift?.baseline_snapshot_id ?? null}
        canWrite={canWrite}
      />
    </div>
  );
}

function DriftTrendCard({
  drift,
  hasBaseline,
}: {
  drift: ReturnType<typeof useQuery>["data"] extends infer T ? T : never;
  hasBaseline: boolean;
}) {
  if (!hasBaseline) {
    return (
      <Card>
        <CardContent className="pt-5">
          <div className="text-sm font-semibold mb-2 flex items-center gap-2">
            <TrendingUp className="size-4" /> Drift trend
          </div>
          <EmptyState
            icon={AlertTriangle}
            title="Chưa có baseline"
            description="Sau 3 snapshots thành công, baseline sẽ được auto-promote. Hoặc steward có thể promote thủ công bên dưới."
            size="sm"
          />
        </CardContent>
      </Card>
    );
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const points: Array<{ captured_at: string; average_psi: number; severity: string }> = ((drift as any)?.points ?? []);
  if (points.length === 0) {
    return (
      <Card>
        <CardContent className="pt-5">
          <div className="text-sm font-semibold mb-2 flex items-center gap-2">
            <TrendingUp className="size-4" /> Drift trend
          </div>
          <div className="text-xs text-muted-foreground">
            Có baseline nhưng chưa có snapshot nào khác để so. Chạy assess lần nữa để bắt đầu trend.
          </div>
        </CardContent>
      </Card>
    );
  }

  const data = points.map((p) => ({
    when: new Date(p.captured_at).toLocaleDateString("vi-VN"),
    psi: p.average_psi,
    severity: p.severity,
  }));

  const latest = points[points.length - 1];
  const sevCls = SEVERITY_CLS[latest.severity] ?? SEVERITY_CLS.none;

  return (
    <Card>
      <CardContent className="pt-5">
        <div className="flex items-center justify-between mb-3">
          <div className="text-sm font-semibold flex items-center gap-2">
            <TrendingUp className="size-4" /> Drift trend (PSI vs baseline)
          </div>
          <span
            className={cn(
              "text-xs px-2 py-0.5 rounded-md font-medium",
              sevCls,
            )}
          >
            Mới nhất: {SEVERITY_LABEL[latest.severity] ?? latest.severity} — PSI{" "}
            {latest.average_psi.toFixed(3)}
          </span>
        </div>
        <div className="w-full" style={{ height: 220 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 5, right: 16, bottom: 4, left: -10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="currentColor" opacity={0.1} />
              <XAxis
                dataKey="when"
                tick={{ fontSize: 11, fill: "currentColor" }}
                className="text-muted-foreground"
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "currentColor" }}
                className="text-muted-foreground"
                axisLine={false}
                tickLine={false}
                domain={[0, (max: number) => Math.max(0.4, max * 1.1)]}
              />
              <Tooltip
                contentStyle={{
                  background: "var(--popover)",
                  border: "1px solid var(--border)",
                  borderRadius: 6,
                  fontSize: 12,
                }}
                labelStyle={{ color: "var(--popover-foreground)" }}
              />
              <ReferenceLine
                y={PSI_MILD}
                stroke="#f59e0b"
                strokeDasharray="3 3"
                label={{ value: "nhẹ 0.1", fontSize: 10, fill: "#f59e0b", position: "right" }}
              />
              <ReferenceLine
                y={PSI_SEVERE}
                stroke="#ef4444"
                strokeDasharray="3 3"
                label={{ value: "nghiêm trọng 0.25", fontSize: 10, fill: "#ef4444", position: "right" }}
              />
              <Line
                type="monotone"
                dataKey="psi"
                stroke="oklch(0.55 0.22 264.4)"
                strokeWidth={2}
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="text-[11px] text-muted-foreground mt-2">
          PSI &lt; 0.1 ổn định · 0.1–0.25 drift nhẹ · ≥ 0.25 drift nghiêm trọng (cần action)
        </div>
      </CardContent>
    </Card>
  );
}

function BaselineCard({
  snapshots,
  baselineId,
  canWrite,
}: {
  snapshots: ReadinessV2Snapshot[];
  baselineId: number | null;
  canWrite: boolean;
}) {
  const qc = useQueryClient();
  const [promoteId, setPromoteId] = useState<number | null>(null);
  const [reason, setReason] = useState("");

  const promoteMutation = useMutation({
    mutationFn: ({ id, r }: { id: number; r: string }) =>
      endpoints.readinessV2.promoteBaseline(id, r),
    onSuccess: () => {
      toast.success("Đã promote snapshot làm baseline");
      qc.invalidateQueries({ queryKey: ["readiness-v2"] });
      setPromoteId(null);
      setReason("");
    },
    onError: (err: unknown) => {
      const msg = err instanceof ApiError ? String(err.message) : String(err);
      toast.error("Promote thất bại", { description: msg });
    },
  });

  return (
    <Card>
      <CardContent className="pt-5">
        <div className="flex items-center justify-between mb-3">
          <div className="text-sm font-semibold flex items-center gap-2">
            <Award className="size-4" /> Snapshots & baseline
          </div>
          <span className="text-[11px] text-muted-foreground">
            {snapshots.length} snapshot{snapshots.length !== 1 ? "s" : ""}
          </span>
        </div>

        <ul className="space-y-1.5">
          {snapshots.map((s) => {
            const isBaseline = s.id === baselineId;
            const captured = new Date(s.captured_at);
            return (
              <li
                key={s.id}
                title={`Snapshot #${s.id}`}
                className={cn(
                  "flex items-center gap-3 px-2.5 py-2 rounded-md border text-xs transition-colors",
                  isBaseline
                    ? "border-primary/40 bg-primary/5"
                    : "border-border hover:bg-muted/30",
                )}
              >
                <div className="flex-1 min-w-0">
                  <div className="text-foreground/90 truncate">
                    {captured.toLocaleString("vi-VN")}
                  </div>
                  <div className="text-[11px] text-muted-foreground tabular-nums truncate">
                    {relativeTime(s.captured_at, "vi")}
                    {" · "}
                    {s.sample_size.toLocaleString()} rows
                    {" · "}
                    {s.column_count} cols
                  </div>
                </div>
                {isBaseline ? (
                  <Badge
                    variant="outline"
                    className="text-[10px] border-primary/40 text-primary shrink-0"
                  >
                    BASELINE
                  </Badge>
                ) : canWrite ? (
                  <Button
                    size="xs"
                    variant="outline"
                    onClick={() => setPromoteId(s.id)}
                    className="shrink-0"
                  >
                    Promote
                  </Button>
                ) : null}
              </li>
            );
          })}
        </ul>

        {promoteId !== null && (
          <div className="mt-3 rounded-md border border-border bg-muted/30 p-3 space-y-2">
            <div className="text-xs font-medium">
              Promote snapshot #{promoteId} làm baseline
            </div>
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Lý do (tối thiểu 5 ký tự) — vd: 'snapshot này là sau khi data warehouse đã được làm sạch'"
              rows={2}
              className="w-full text-xs px-2 py-1.5 rounded border border-border bg-background"
            />
            <div className="flex gap-2 justify-end">
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setPromoteId(null);
                  setReason("");
                }}
              >
                Huỷ
              </Button>
              <Button
                size="sm"
                onClick={() =>
                  promoteMutation.mutate({ id: promoteId, r: reason })
                }
                disabled={reason.trim().length < 5 || promoteMutation.isPending}
              >
                {promoteMutation.isPending && (
                  <Loader2 className="size-3.5 mr-1.5 animate-spin" />
                )}
                Promote
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
