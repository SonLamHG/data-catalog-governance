"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, AlertCircle, XCircle, FileText } from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type ReadinessV2ComplianceReport,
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

const OVERALL_LABEL: Record<
  ReadinessV2ComplianceReport["overall_status"],
  { label: string; cls: string }
> = {
  conforms: {
    label: "Tuân thủ",
    cls: "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300",
  },
  partial: {
    label: "Một phần",
    cls: "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300",
  },
  non_compliant: {
    label: "Không đạt",
    cls: "border-red-300 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-300",
  },
  not_applicable: {
    label: "Không áp dụng",
    cls: "border-border bg-muted text-muted-foreground",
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

  // Derive selected framework: user override wins, else default to first
  // framework from the catalog. Avoids useEffect+setState (which caused Base
  // UI Select to flip from uncontrolled to controlled on first render).
  const [frameworkOverride, setFrameworkOverride] = useState<string | null>(
    null,
  );
  const framework =
    frameworkOverride ?? frameworksQuery.data?.[0]?.code ?? null;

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
      {/* Framework selector + overall badge */}
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-sm font-medium">Framework:</span>
        {frameworksQuery.data && framework && (
          <Select
            value={framework}
            onValueChange={(v) => setFrameworkOverride(v)}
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
          <Badge
            variant="outline"
            className={cn(
              "ml-auto font-medium",
              OVERALL_LABEL[report.overall_status].cls,
            )}
          >
            Overall: {OVERALL_LABEL[report.overall_status].label}
          </Badge>
        )}
      </div>

      {/* Segmented progress summary */}
      {report && report.control_count > 0 && (
        <ComplianceSummary
          conforms={report.summary.conforms}
          partial={report.summary.partial}
          gap={report.summary.gap}
          total={report.control_count}
        />
      )}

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

function ComplianceSummary({
  conforms,
  partial,
  gap,
  total,
}: {
  conforms: number;
  partial: number;
  gap: number;
  total: number;
}) {
  const safeTotal = Math.max(1, total);
  const pctConforms = (conforms / safeTotal) * 100;
  const pctPartial = (partial / safeTotal) * 100;
  const pctGap = (gap / safeTotal) * 100;
  const accountedFor = conforms + partial + gap;
  const na = Math.max(0, total - accountedFor);

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-[11px] flex-wrap gap-x-3 gap-y-1">
        <div className="flex items-center gap-3">
          <SummaryItem
            count={conforms}
            label="đạt"
            cls="text-emerald-700 dark:text-emerald-300"
          />
          <SummaryItem
            count={partial}
            label="một phần"
            cls="text-amber-700 dark:text-amber-300"
          />
          <SummaryItem
            count={gap}
            label="thiếu"
            cls="text-red-700 dark:text-red-300"
          />
          {na > 0 && (
            <SummaryItem
              count={na}
              label="N/A"
              cls="text-muted-foreground"
            />
          )}
        </div>
        <span className="font-mono tabular-nums text-muted-foreground">
          {accountedFor}/{total} controls
        </span>
      </div>
      <div
        className="flex h-2 rounded-full overflow-hidden bg-muted"
        role="progressbar"
        aria-valuenow={accountedFor}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-label={`${conforms} đạt, ${partial} một phần, ${gap} thiếu trên ${total}`}
      >
        {pctConforms > 0 && (
          <div
            className="bg-emerald-500 transition-[width] duration-500"
            style={{ width: `${pctConforms}%` }}
          />
        )}
        {pctPartial > 0 && (
          <div
            className="bg-amber-500 transition-[width] duration-500"
            style={{ width: `${pctPartial}%` }}
          />
        )}
        {pctGap > 0 && (
          <div
            className="bg-red-500 transition-[width] duration-500"
            style={{ width: `${pctGap}%` }}
          />
        )}
      </div>
    </div>
  );
}

function SummaryItem({
  count,
  label,
  cls,
}: {
  count: number;
  label: string;
  cls: string;
}) {
  return (
    <span className={cn("inline-flex items-baseline gap-1", cls)}>
      <span className="font-semibold tabular-nums">{count}</span>
      <span className="text-muted-foreground">{label}</span>
    </span>
  );
}
