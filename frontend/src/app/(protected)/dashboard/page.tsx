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
  Inbox,
  BarChart3,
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
  READINESS_BAR_COLORS,
  READINESS_ORDER,
  SENSITIVITY_BAR_COLORS,
  SENSITIVITY_COLOR,
  getSensitivityLabel,
  getReadinessLabel,
  readinessColor,
} from "@/lib/format";
import { useTranslations } from "@/lib/i18n";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/app/empty-state";
import { cn } from "@/lib/utils";

export default function DashboardPage() {
  const t = useTranslations();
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
        <h1 className="text-xl font-semibold">{t("dashboard.title")}</h1>
        <p className="text-sm text-muted-foreground">
          {t("dashboard.subtitle")}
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
              label={t("dashboard.kpi.total")}
              value={data.total_datasets}
              hint={t("dashboard.kpi.sources", { count: Object.keys(data.datasets_by_source).length })}
            />
            <MetricCard
              icon={Activity}
              label={t("dashboard.kpi.readiness")}
              value={
                data.avg_readiness_score != null
                  ? data.avg_readiness_score.toFixed(1)
                  : "—"
              }
              valueClass={
                data.avg_readiness_score != null
                  ? readinessColor(data.avg_readiness_score)
                  : "text-muted-foreground"
              }
              hint={t("dashboard.kpi.readiness.hint")}
            />
            <MetricCard
              icon={FileText}
              label={t("dashboard.kpi.missing_desc")}
              value={data.datasets_missing_description}
              hint={t("dashboard.kpi.missing_owner", { count: data.datasets_missing_owner })}
              tone={data.datasets_missing_description > 0 ? "warn" : "ok"}
            />
            <MetricCard
              icon={ShieldAlert}
              label={t("dashboard.kpi.violations")}
              value={data.recent_violations_count}
              tone={data.recent_violations_count > 0 ? "danger" : "ok"}
              hint={
                data.recent_violations_count > 0 ? (
                  <Link
                    href="/violations"
                    className="text-destructive hover:underline font-medium"
                  >
                    {t("dashboard.kpi.violations.detail")}
                  </Link>
                ) : undefined
              }
            />
          </div>

          {/* Charts row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">{t("dashboard.chart.sensitivity")}</CardTitle>
              </CardHeader>
              <CardContent>
                <SensitivityChart data={data.datasets_by_sensitivity} t={t} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">{t("dashboard.chart.readiness")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ReadinessChart data={data.datasets_by_readiness_level} t={t} />
              </CardContent>
            </Card>
          </div>

          {/* Source breakdown + review + violations */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">{t("dashboard.source.title")}</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {Object.entries(data.datasets_by_source).length === 0 ? (
                  <EmptyState
                    icon={BarChart3}
                    title={t("dashboard.source.empty")}
                    size="sm"
                  />
                ) : (
                  Object.entries(data.datasets_by_source)
                    .sort((a, b) => b[1] - a[1])
                    .map(([key, count]) => {
                      const pct =
                        data.total_datasets > 0
                          ? (count / data.total_datasets) * 100
                          : 0;
                      return (
                        <div key={key}>
                          <div className="flex justify-between text-xs mb-1">
                            <span className="font-medium text-foreground">
                              {key}
                            </span>
                            <span className="tabular-nums text-muted-foreground">
                              {count} ({pct.toFixed(0)}%)
                            </span>
                          </div>
                          <div className="h-1.5 bg-muted rounded-full overflow-hidden">
                            <div
                              className="h-full bg-primary rounded-full transition-[width] duration-500"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <CheckCircle2 className="size-4 text-muted-foreground" />
                  {t("dashboard.review.title")}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-4xl font-semibold tabular-nums text-primary">
                  {data.datasets_pending_review}
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  {t("dashboard.review.hint")}
                </div>
                {data.datasets_pending_review > 0 && (
                  <Link
                    href="/catalog"
                    className="mt-3 inline-flex text-xs text-primary hover:underline font-medium"
                  >
                    {t("dashboard.review.goto")}
                  </Link>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2 flex-row items-center justify-between">
                <CardTitle className="text-sm flex items-center gap-2">
                  <Users className="size-4 text-muted-foreground" />
                  {t("dashboard.violations.title")}
                </CardTitle>
                <Link
                  href="/violations"
                  className="text-xs text-muted-foreground hover:text-foreground hover:underline transition-colors"
                >
                  {t("dashboard.violations.viewall")}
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
                        className="flex items-start gap-2 p-2 rounded-md border border-border bg-muted/30 transition-colors hover:bg-muted/60"
                      >
                        <Badge
                          variant="outline"
                          className={cn(
                            "font-normal text-[10px] shrink-0",
                            v.severity === "critical" || v.severity === "high"
                              ? "border-red-300 text-red-700 bg-red-50 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300"
                              : v.severity === "medium"
                                ? "border-amber-300 text-amber-700 bg-amber-50 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300"
                                : "border-border",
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
                          <div className="text-xs text-muted-foreground line-clamp-2">
                            {v.message}
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState
                    icon={Inbox}
                    title={t("dashboard.violations.empty.title")}
                    description={t("dashboard.violations.empty.desc")}
                    size="sm"
                  />
                )}
              </CardContent>
            </Card>
          </div>

          <DriftWidget t={t} />
        </>
      )}
    </div>
  );
}

/**
 * Phase 5 surfacing — show recent drift events + failed crawls so admin
 * doesn't have to dig through audit logs to know what happened overnight.
 */
function DriftWidget({ t }: { t: TFunc }) {
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard", "drift-summary"],
    queryFn: () => endpoints.dashboard.driftSummary(24),
    // Refetch on focus so an admin coming back to the page sees fresh state
    refetchOnWindowFocus: true,
  });

  if (isLoading) {
    return <Skeleton className="h-32" />;
  }
  const drift = data?.drift_events ?? [];
  const failed = data?.failed_crawls ?? [];
  if (drift.length === 0 && failed.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Activity className="size-4 text-amber-600" />
          {t("dashboard.drift.title", { hours: data?.window_hours ?? 24 })}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {failed.length > 0 && (
          <div>
            <div className="text-xs font-semibold text-red-700 mb-1.5">
              {t("dashboard.drift.failed_label", { n: failed.length })}
            </div>
            <ul className="space-y-1">
              {failed.slice(0, 5).map((e) => (
                <li key={`f-${e.dataset_id}-${e.completed_at}`} className="text-sm">
                  <Link
                    href={`/catalog/${e.dataset_id}`}
                    className="hover:underline font-medium"
                  >
                    {e.dataset_name}
                  </Link>
                  <span className="text-xs text-muted-foreground ml-2">
                    {new Date(e.completed_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {drift.length > 0 && (
          <div>
            <div className="text-xs font-semibold text-amber-700 mb-1.5">
              {t("dashboard.drift.drift_label", { n: drift.length })}
            </div>
            <ul className="space-y-1">
              {drift.slice(0, 8).map((e) => (
                <li
                  key={`d-${e.dataset_id}-${e.completed_at}`}
                  className="text-sm flex items-center justify-between gap-3"
                >
                  <Link
                    href={`/catalog/${e.dataset_id}`}
                    className="hover:underline font-medium truncate"
                  >
                    {e.dataset_name}
                  </Link>
                  <span className="text-xs text-muted-foreground shrink-0">
                    +{e.columns_added} / -{e.columns_removed}
                    {e.columns_type_changed
                      ? ` / Δ${e.columns_type_changed}`
                      : ""}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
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
      <CardContent>
        <div className="flex items-center justify-between">
          <div className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
            {label}
          </div>
          <div
            className={cn(
              "size-8 rounded-md flex items-center justify-center transition-colors",
              tone === "danger"
                ? "bg-red-50 text-red-600 dark:bg-red-500/15 dark:text-red-400"
                : tone === "warn"
                  ? "bg-amber-50 text-amber-600 dark:bg-amber-500/15 dark:text-amber-400"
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
          <div className="text-xs text-muted-foreground mt-1">{hint}</div>
        )}
      </CardContent>
    </Card>
  );
}

type ChartEntry = { name: string; count: number; color: string; label: string };
type TFunc = ReturnType<typeof useTranslations>;

function SensitivityChart({ data, t }: { data: Record<string, number>; t: TFunc }) {
  const entries: ChartEntry[] = Object.entries(data).map(([key, count]) => ({
    name: key,
    count,
    color: SENSITIVITY_BAR_COLORS[key] ?? "#94a3b8",
    label: getSensitivityLabel(key, t),
  }));

  if (entries.length === 0) {
    return (
      <EmptyState icon={BarChart3} title={t("dashboard.chart.empty")} size="sm" />
    );
  }

  return (
    <div className="w-full text-muted-foreground">
      <ResponsiveContainer width="100%" height={160} debounce={50}>
        <BarChart data={entries} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />
          <Tooltip
            cursor={{ fill: "color-mix(in oklch, currentColor 8%, transparent)" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as ChartEntry;
              const colorClass =
                SENSITIVITY_COLOR[d.name] ??
                "bg-muted text-muted-foreground border-border";
              return (
                <div className="bg-popover border border-border rounded-md px-3 py-2 shadow-md text-xs text-popover-foreground">
                  <span
                    className={`inline-flex items-center px-1.5 py-0.5 rounded border font-medium ${colorClass}`}
                  >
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

function ReadinessChart({ data, t }: { data: Record<string, number>; t: TFunc }) {
  const entries: ChartEntry[] = READINESS_ORDER.filter(
    (k) => data[k] !== undefined,
  ).map((key) => ({
    name: key,
    count: data[key],
    color: READINESS_BAR_COLORS[key] ?? "#94a3b8",
    label: getReadinessLabel(key, t),
  }));

  if (entries.length === 0) {
    return (
      <EmptyState icon={BarChart3} title={t("dashboard.chart.empty")} size="sm" />
    );
  }

  return (
    <div className="w-full text-muted-foreground">
      <ResponsiveContainer width="100%" height={160} debounce={50}>
        <BarChart data={entries} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 10, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />
          <Tooltip
            cursor={{ fill: "color-mix(in oklch, currentColor 8%, transparent)" }}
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
                <div className="bg-popover border border-border rounded-md px-3 py-2 shadow-md text-xs text-popover-foreground">
                  <span className={`font-semibold ${colorClass}`}>{d.label}</span>
                  <span className="ml-2 text-muted-foreground">
                    {d.count} datasets
                  </span>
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
