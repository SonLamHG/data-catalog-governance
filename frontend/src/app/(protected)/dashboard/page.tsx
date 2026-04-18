"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  Database,
  Users,
  FileText,
  ShieldAlert,
  CheckCircle2,
  Activity,
} from "lucide-react";
import { endpoints } from "@/lib/endpoints";
import {
  READINESS_LABEL_VI,
  SENSITIVITY_COLOR,
  SENSITIVITY_LABEL_VI,
  readinessColor,
} from "@/lib/format";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export default function DashboardPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => endpoints.dashboard.get(),
  });

  const violationsQuery = useQuery({
    queryKey: ["violations", "all"],
    queryFn: () => endpoints.violations.list(undefined, 1, 5),
  });

  return (
    <div className="p-6 space-y-6 max-w-7xl">
      <div>
        <h1 className="text-xl font-semibold">Dashboard</h1>
        <p className="text-sm text-slate-500">
          Tổng quan tình trạng catalog và governance
        </p>
      </div>

      {isLoading || !data ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard
              icon={Database}
              label="Tổng số dataset"
              value={data.total_datasets}
              hint={`${Object.keys(data.datasets_by_source).length} nguồn`}
            />
            <MetricCard
              icon={Activity}
              label="Readiness trung bình"
              value={(data.avg_readiness_score ?? 0).toFixed(1)}
              valueClass={readinessColor(data.avg_readiness_score ?? 0)}
              hint="Thang 0–100"
            />
            <MetricCard
              icon={FileText}
              label="Thiếu description"
              value={data.datasets_missing_description}
              hint={`${data.datasets_missing_owner} thiếu owner`}
              tone={data.datasets_missing_description > 0 ? "warn" : "ok"}
            />
            <MetricCard
              icon={ShieldAlert}
              label="Vi phạm đang mở"
              value={data.recent_violations_count}
              tone={data.recent_violations_count > 0 ? "danger" : "ok"}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <BreakdownCard
              title="Theo nguồn hệ thống"
              data={data.datasets_by_source}
              total={data.total_datasets}
            />
            <BreakdownCard
              title="Theo sensitivity"
              data={data.datasets_by_sensitivity}
              total={data.total_datasets}
              labelMap={SENSITIVITY_LABEL_VI}
              colorMap={SENSITIVITY_COLOR}
              emptyLabel="Chưa phân loại"
            />
            <BreakdownCard
              title="Theo readiness"
              data={data.datasets_by_readiness_level}
              total={data.total_datasets}
              labelMap={READINESS_LABEL_VI}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <CheckCircle2 className="size-4 text-slate-400" />
                  Chờ review
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-3xl font-semibold">
                  {data.datasets_pending_review}
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  assessment đang chờ steward duyệt
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2 flex-row items-center justify-between">
                <CardTitle className="text-sm flex items-center gap-2">
                  <Users className="size-4 text-slate-400" />
                  Vi phạm gần đây
                </CardTitle>
                <Link
                  href="/violations"
                  className="text-xs text-slate-500 hover:underline"
                >
                  Xem tất cả →
                </Link>
              </CardHeader>
              <CardContent>
                {violationsQuery.isLoading ? (
                  <Skeleton className="h-12 w-full" />
                ) : violationsQuery.data &&
                  violationsQuery.data.items.length > 0 ? (
                  <ul className="space-y-2 text-sm">
                    {violationsQuery.data.items.slice(0, 3).map((v) => (
                      <li
                        key={v.id}
                        className="flex items-start gap-2 p-2 rounded border border-slate-200"
                      >
                        <Badge
                          variant="outline"
                          className={cn(
                            "font-normal text-[10px] shrink-0",
                            v.severity === "critical" || v.severity === "high"
                              ? "border-red-300 text-red-700 bg-red-50"
                              : v.severity === "medium"
                                ? "border-amber-300 text-amber-700 bg-amber-50"
                                : "border-slate-200",
                          )}
                        >
                          {v.severity}
                        </Badge>
                        <div className="min-w-0">
                          <Link
                            href={`/catalog/${v.dataset_id}`}
                            className="font-medium hover:underline"
                          >
                            {v.dataset_name}
                          </Link>
                          <div className="text-xs text-slate-500 line-clamp-2">
                            {v.message}
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="text-sm text-slate-500">
                    Không có vi phạm nào.
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function MetricCard({
  icon: Icon,
  label,
  value,
  hint,
  tone,
  valueClass,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string | number;
  hint?: string;
  tone?: "ok" | "warn" | "danger";
  valueClass?: string;
}) {
  return (
    <Card>
      <CardContent className="pt-5">
        <div className="flex items-center justify-between">
          <div className="text-xs font-medium text-slate-500 uppercase tracking-wider">
            {label}
          </div>
          <div
            className={cn(
              "size-8 rounded-md flex items-center justify-center",
              tone === "danger"
                ? "bg-red-50 text-red-600"
                : tone === "warn"
                  ? "bg-amber-50 text-amber-600"
                  : "bg-slate-100 text-slate-600",
            )}
          >
            <Icon className="size-4" />
          </div>
        </div>
        <div
          className={cn(
            "text-3xl font-semibold mt-2 tabular-nums",
            valueClass,
          )}
        >
          {value}
        </div>
        {hint && <div className="text-xs text-slate-500 mt-1">{hint}</div>}
      </CardContent>
    </Card>
  );
}

function BreakdownCard({
  title,
  data,
  total,
  labelMap,
  colorMap,
  emptyLabel,
}: {
  title: string;
  data: Record<string, number>;
  total: number;
  labelMap?: Record<string, string>;
  colorMap?: Record<string, string>;
  emptyLabel?: string;
}) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const missingCount =
    emptyLabel && total > entries.reduce((sum, [, v]) => sum + v, 0)
      ? total - entries.reduce((sum, [, v]) => sum + v, 0)
      : 0;

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {entries.length === 0 ? (
          <div className="text-sm text-slate-500">—</div>
        ) : (
          entries.map(([key, count]) => {
            const pct = total > 0 ? (count / total) * 100 : 0;
            return (
              <div key={key}>
                <div className="flex justify-between text-xs mb-1">
                  <span
                    className={cn(
                      "font-medium",
                      colorMap?.[key]
                        ? `px-1.5 py-0.5 rounded text-[10px] border ${colorMap[key]}`
                        : "",
                    )}
                  >
                    {labelMap?.[key] ?? key}
                  </span>
                  <span className="tabular-nums text-slate-600">
                    {count} ({pct.toFixed(0)}%)
                  </span>
                </div>
                <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-slate-700"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })
        )}
        {missingCount > 0 && (
          <div className="text-xs text-slate-500 pt-2 border-t">
            {emptyLabel}: {missingCount}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
