"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, AlertCircle, XCircle, FileText } from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type ReadinessV2ControlStatus,
} from "@/lib/endpoints";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/app/empty-state";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const STATUS_META: Record<
  ReadinessV2ControlStatus,
  { label: string; icon: typeof CheckCircle2; cls: string }
> = {
  conforms: {
    label: "Đạt",
    icon: CheckCircle2,
    cls: "text-emerald-700 bg-emerald-50 dark:text-emerald-300 dark:bg-emerald-500/15",
  },
  partial: {
    label: "Một phần",
    icon: AlertCircle,
    cls: "text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-500/15",
  },
  gap: {
    label: "Thiếu",
    icon: XCircle,
    cls: "text-red-700 bg-red-50 dark:text-red-300 dark:bg-red-500/15",
  },
  not_applicable: {
    label: "Không áp dụng",
    icon: FileText,
    cls: "text-muted-foreground bg-muted",
  },
};

export function ComplianceTab({
  datasetId,
  profileCode,
}: {
  datasetId: number;
  profileCode: string;
}) {
  const frameworksQuery = useQuery({
    queryKey: ["readiness-v2", "frameworks"],
    queryFn: () => endpoints.readinessV2.frameworks(),
    staleTime: 10 * 60_000,
  });

  const [framework, setFramework] = useState<string | null>(null);
  useEffect(() => {
    if (framework || !frameworksQuery.data) return;
    setFramework(frameworksQuery.data[0]?.code ?? null);
  }, [frameworksQuery.data, framework]);

  const reportQuery = useQuery({
    queryKey: ["readiness-v2", "compliance", datasetId, framework, profileCode],
    queryFn: () =>
      endpoints.readinessV2.compliance(datasetId, framework!, profileCode),
    enabled: !!framework,
    retry: (count, err: unknown) => {
      if (err instanceof ApiError && err.status === 404) return false;
      return count < 2;
    },
  });

  const noAssessment =
    reportQuery.isError &&
    reportQuery.error instanceof ApiError &&
    reportQuery.error.status === 404;

  const report = reportQuery.data;

  return (
    <div className="space-y-4">
      {/* Framework selector */}
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-sm font-medium">Framework:</span>
        {frameworksQuery.data && (
          <Select
            value={framework ?? undefined}
            onValueChange={(v) => setFramework(v)}
          >
            <SelectTrigger className="w-72 h-8">
              <SelectValue placeholder="Chọn framework…" />
            </SelectTrigger>
            <SelectContent>
              {frameworksQuery.data.map((f) => (
                <SelectItem key={f.code} value={f.code}>
                  {f.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {report && (
          <div className="ml-auto flex items-center gap-2 text-xs">
            <Badge
              variant="outline"
              className={cn(
                "font-medium",
                report.overall_status === "conforms"
                  ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                  : report.overall_status === "partial"
                    ? "border-amber-300 bg-amber-50 text-amber-700"
                    : "border-red-300 bg-red-50 text-red-700",
              )}
            >
              Overall: {report.overall_status}
            </Badge>
            <span className="text-muted-foreground">
              ✓ {report.summary.conforms} · ⚠ {report.summary.partial} · ✗{" "}
              {report.summary.gap}
            </span>
          </div>
        )}
      </div>

      {/* Body */}
      {reportQuery.isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-16" />
          ))}
        </div>
      ) : noAssessment ? (
        <Card>
          <CardContent>
            <EmptyState
              icon={FileText}
              title="Chưa có assessment v2"
              description="Cần chấm assessment trước khi xem báo cáo compliance."
            />
          </CardContent>
        </Card>
      ) : report && report.controls.length === 0 ? (
        <Card>
          <CardContent>
            <EmptyState
              icon={FileText}
              title="Không có control nào áp dụng"
              description={`Framework ${framework} không có measure nào được tag trong assessment hiện tại.`}
            />
          </CardContent>
        </Card>
      ) : report ? (
        <div className="space-y-2">
          {report.controls.map((c) => {
            const meta = STATUS_META[c.status];
            const Icon = meta.icon;
            return (
              <Card key={c.control_id}>
                <CardContent className="pt-4 pb-4">
                  <div className="flex items-start gap-3">
                    <div
                      className={cn(
                        "size-8 rounded-md grid place-items-center shrink-0",
                        meta.cls,
                      )}
                    >
                      <Icon className="size-4" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <code className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-muted">
                          {c.control_id}
                        </code>
                        <span className="text-sm font-medium">
                          {c.control_name}
                        </span>
                        <Badge
                          variant="outline"
                          className={cn("text-[10px] ml-auto", meta.cls)}
                        >
                          {meta.label}
                        </Badge>
                      </div>
                      {c.measures.length > 0 && (
                        <ul className="mt-2 flex flex-wrap gap-1.5">
                          {c.measures.map((m) => (
                            <li
                              key={m.code}
                              className="text-[11px] font-mono px-2 py-0.5 rounded-md border border-border bg-card"
                              title={`tier ${m.tier} · ${m.score.toFixed(1)}`}
                            >
                              {m.code}{" "}
                              <span className="text-muted-foreground">
                                T{m.tier}
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
