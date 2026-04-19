"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  Database,
  FileText,
  ShieldAlert,
  CheckCircle2,
  Users,
  Activity,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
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

const READINESS_BAR_COLORS: Record<string, string> = {
  not_assessed: "#94a3b8",
  findable: "#f59e0b",
  understandable: "#f97316",
  accessible: "#3b82f6",
  trustworthy: "#8b5cf6",
  safe: "#10b981",
};

const SENSITIVITY_BAR_COLOR: Record<string, string> = {
  public: "#10b981",
  internal: "#f59e0b",
  confidential: "#f97316",
  restricted: "#ef4444",
};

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
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-28" />
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Skeleton className="h-56" />
            <Skeleton className="h-56" />
          </div>
        </div>
      ) : (
        <>
          {/* KPI row */}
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
              value={
                data.avg_readiness_score != null
                  ? data.avg_readiness_score.toFixed(1)
                  : "—"
              }
              valueClass={
                data.avg_readiness_score != null
                  ? readinessColor(data.avg_readiness_score)
                  : "text-slate-400"
              }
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
              hint={
                data.recent_violations_count > 0 ? (
                  <Link href="/violations" className="text-red-600 hover:underline font-medium">
                    Xem chi tiết →
                  </Link>
                ) : undefined
              }
            />
          </div>

          {/* Charts row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Phân bố Sensitivity</CardTitle>
              </CardHeader>
              <CardContent>
                <SensitivityChart data={data.datasets_by_sensitivity} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Phân bố Readiness</CardTitle>
              </CardHeader>
              <CardContent>
                <ReadinessChart data={data.datasets_by_readiness_level} />
              </CardContent>
            </Card>
          </div>

          {/* Source breakdown + review + violations */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Theo nguồn hệ thống</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {Object.entries(data.datasets_by_source)
                  .sort((a, b) => b[1] - a[1])
                  .map(([key, count]) => {
                    const pct =
                      data.total_datasets > 0
                        ? (count / data.total_datasets) * 100
                        : 0;
                    return (
                      <div key={key}>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-slate-700">{key}</span>
                          <span className="tabular-nums text-slate-500">
                            {count} ({pct.toFixed(0)}%)
                          </span>
                        </div>
                        <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-primary rounded-full"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <CheckCircle2 className="size-4 text-slate-400" />
                  Chờ review
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-4xl font-semibold tabular-nums text-primary">
                  {data.datasets_pending_review}
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  assessment đang chờ steward duyệt
                </div>
                {data.datasets_pending_review > 0 && (
                  <Link
                    href="/catalog"
                    className="mt-3 inline-flex text-xs text-primary hover:underline font-medium"
                  >
                    Đi đến Catalog →
                  </Link>
                )}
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
  hint?: React.ReactNode;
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
                  : "bg-primary/10 text-primary",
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
        {hint !== undefined && (
          <div className="text-xs text-slate-500 mt-1">{hint}</div>
        )}
      </CardContent>
    </Card>
  );
}

type ChartEntry = { name: string; count: number; color: string; label: string };

function SensitivityChart({ data }: { data: Record<string, number> }) {
  const entries: ChartEntry[] = Object.entries(data).map(([key, count]) => ({
    name: key,
    count,
    color: SENSITIVITY_BAR_COLOR[key] ?? "#94a3b8",
    label: SENSITIVITY_LABEL_VI[key] ?? key,
  }));

  if (entries.length === 0) {
    return <div className="text-sm text-slate-400 py-4 text-center">Chưa có dữ liệu</div>;
  }

  return (
    <div className="h-40">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={entries} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: "#64748b" }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#64748b" }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />
          <Tooltip
            cursor={{ fill: "oklch(0.97 0 0)" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as ChartEntry;
              const colorClass = SENSITIVITY_COLOR[d.name] ?? "bg-slate-100 text-slate-700 border-slate-200";
              return (
                <div className="bg-white border border-slate-200 rounded-md px-3 py-2 shadow-sm text-xs">
                  <span className={`inline-flex items-center px-1.5 py-0.5 rounded border font-medium ${colorClass}`}>
                    {d.label}
                  </span>
                  <span className="ml-2 font-semibold">{d.count} datasets</span>
                </div>
              );
            }}
          />
          <Bar dataKey="count" radius={[4, 4, 0, 0]}>
            {entries.map((e, i) => (
              <Cell key={i} fill={e.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

const READINESS_ORDER = [
  "not_assessed",
  "findable",
  "understandable",
  "accessible",
  "trustworthy",
  "safe",
];

function ReadinessChart({ data }: { data: Record<string, number> }) {
  const entries: ChartEntry[] = READINESS_ORDER.filter(
    (k) => data[k] !== undefined,
  ).map((key) => ({
    name: key,
    count: data[key],
    color: READINESS_BAR_COLORS[key] ?? "#94a3b8",
    label: READINESS_LABEL_VI[key] ?? key,
  }));

  if (entries.length === 0) {
    return <div className="text-sm text-slate-400 py-4 text-center">Chưa có dữ liệu</div>;
  }

  return (
    <div className="h-40">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={entries} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 10, fill: "#64748b" }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#64748b" }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />
          <Tooltip
            cursor={{ fill: "oklch(0.97 0 0)" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as ChartEntry;
              const colorClass = readinessColor(
                d.name === "safe" ? 100
                  : d.name === "trustworthy" ? 80
                  : d.name === "accessible" ? 65
                  : d.name === "understandable" ? 50
                  : d.name === "findable" ? 35
                  : 0,
              );
              return (
                <div className="bg-white border border-slate-200 rounded-md px-3 py-2 shadow-sm text-xs">
                  <span className={`font-semibold ${colorClass}`}>{d.label}</span>
                  <span className="ml-2 text-slate-600">{d.count} datasets</span>
                </div>
              );
            }}
          />
          <Bar dataKey="count" radius={[4, 4, 0, 0]}>
            {entries.map((e, i) => (
              <Cell key={i} fill={e.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
