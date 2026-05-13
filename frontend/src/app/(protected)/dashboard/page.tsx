"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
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
import { useTranslations, type TranslationKey } from "@/lib/i18n";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { EmptyState } from "@/components/app/empty-state";
import { cn } from "@/lib/utils";

export default function DashboardPage() {
  const t = useTranslations();
  const router = useRouter();
  const userRoles = useAuth((s) => s.user?.roles ?? []);

  useEffect(() => {
    const GOVERNANCE_ROLES = ["admin", "data_steward", "dqo", "auditor"];
    if (userRoles.length > 0 && !userRoles.some((r) => GOVERNANCE_ROLES.includes(r))) {
      router.replace("/search");
    }
  }, [userRoles, router]);

  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => endpoints.dashboard.get(),
  });

  const violationsQuery = useQuery({
    queryKey: ["violations", "all"],
    queryFn: () => endpoints.violations.list(undefined, 1, 5),
  });

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto w-full">
      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-semibold tracking-tight">
          {t("dashboard.title")}
        </h1>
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

          {/* Pending review banner — single card with split metrics so the
              steward sees which pool (readiness vs sensitivity) is driving
              the queue, without two duplicate CTAs going to the same page. */}
          <ReviewBanner
            readinessCount={data.pending_readiness_review ?? 0}
            sensitivityCount={data.pending_sensitivity_review ?? 0}
            t={t}
          />

          {/* Source breakdown + violations */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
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
                              className="h-full bg-gradient-to-r from-primary to-primary/70 rounded-full transition-[width] duration-500"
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

function ReviewBanner({
  readinessCount,
  sensitivityCount,
  t,
}: {
  readinessCount: number;
  sensitivityCount: number;
  t: TFunc;
}) {
  const total = readinessCount + sensitivityCount;
  const isClean = total === 0;
  return (
    <Card
      className={cn(
        "relative overflow-hidden",
        isClean
          ? "bg-gradient-to-r from-emerald-500/8 via-emerald-500/4 to-transparent ring-emerald-500/20"
          : "bg-gradient-to-r from-primary/8 via-primary/4 to-transparent ring-primary/20",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "pointer-events-none absolute inset-y-0 left-0 w-1",
          isClean ? "bg-emerald-500" : "bg-primary",
        )}
      />
      <CardContent className="flex flex-wrap items-center justify-between gap-6 py-1">
        <div className="flex items-center gap-5">
          <div
            className={cn(
              "size-12 rounded-xl flex items-center justify-center ring-1 shrink-0",
              isClean
                ? "bg-gradient-to-br from-emerald-500/20 to-emerald-500/5 text-emerald-600 ring-emerald-500/30 dark:text-emerald-400"
                : "bg-gradient-to-br from-primary/25 to-primary/5 text-primary ring-primary/30",
            )}
          >
            <CheckCircle2 className="size-6" />
          </div>
          <div className="text-sm font-medium text-foreground/80">
            {t("dashboard.review.title")}
          </div>
          <div className="flex items-stretch gap-5">
            <ReviewStat
              count={readinessCount}
              titleKey="dashboard.review.readiness.title"
              hintKey="dashboard.review.readiness.hint"
              isClean={isClean}
              t={t}
            />
            <div aria-hidden className="w-px bg-border/60 self-stretch" />
            <ReviewStat
              count={sensitivityCount}
              titleKey="dashboard.review.sensitivity.title"
              hintKey="dashboard.review.sensitivity.hint"
              isClean={isClean}
              t={t}
            />
          </div>
        </div>
        {!isClean && (
          <Link
            href="/catalog"
            className={buttonVariants({ size: "sm", variant: "default" })}
          >
            {t("dashboard.review.goto")}
          </Link>
        )}
      </CardContent>
    </Card>
  );
}

function ReviewStat({
  count,
  titleKey,
  hintKey,
  isClean,
  t,
}: {
  count: number;
  titleKey: TranslationKey;
  hintKey: TranslationKey;
  isClean: boolean;
  t: TFunc;
}) {
  return (
    <div className="space-y-0.5">
      <div className="flex items-baseline gap-2">
        <span
          className={cn(
            "font-heading text-2xl font-semibold tabular-nums tracking-tight",
            isClean
              ? "text-emerald-600 dark:text-emerald-400"
              : count > 0
                ? "text-primary"
                : "text-muted-foreground",
          )}
        >
          {count}
        </span>
        <span className="text-xs font-medium text-foreground/70">
          {t(titleKey)}
        </span>
      </div>
      <div className="text-[11px] text-muted-foreground">{t(hintKey)}</div>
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
  const accent =
    tone === "danger"
      ? "from-red-500/15 to-red-500/0 text-red-600 ring-red-500/20 dark:text-red-400"
      : tone === "warn"
        ? "from-amber-500/15 to-amber-500/0 text-amber-600 ring-amber-500/20 dark:text-amber-400"
        : "from-primary/20 to-primary/0 text-primary ring-primary/20";
  return (
    <Card className="relative overflow-hidden transition-all duration-200 hover:shadow-md hover:-translate-y-0.5 hover:ring-foreground/15">
      <span
        aria-hidden
        className={cn(
          "pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r",
          tone === "danger"
            ? "from-transparent via-red-500/40 to-transparent"
            : tone === "warn"
              ? "from-transparent via-amber-500/40 to-transparent"
              : "from-transparent via-primary/40 to-transparent",
        )}
      />
      <CardContent>
        <div className="flex items-start justify-between gap-3">
          <div className="text-[11px] font-semibold text-muted-foreground uppercase tracking-[0.14em]">
            {label}
          </div>
          <div
            className={cn(
              "size-10 rounded-xl flex items-center justify-center bg-gradient-to-br ring-1 transition-transform group-hover/card:scale-105",
              accent,
            )}
          >
            <Icon className="size-[18px]" />
          </div>
        </div>
        <div
          className={cn(
            "font-heading text-[2.25rem] leading-none font-semibold mt-3 tabular-nums tracking-tight",
            valueClass,
          )}
        >
          {value}
        </div>
        {hint !== undefined && (
          <div className="text-xs text-muted-foreground mt-2">{hint}</div>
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
      <ResponsiveContainer width="100%" height={180} debounce={50}>
        <BarChart data={entries} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <defs>
            {entries.map((e, i) => (
              <linearGradient
                key={i}
                id={`sens-bar-${i}`}
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop offset="0%" stopColor={e.color} stopOpacity={1} />
                <stop offset="100%" stopColor={e.color} stopOpacity={0.55} />
              </linearGradient>
            ))}
          </defs>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
            dy={4}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />
          <Tooltip
            cursor={{ fill: "color-mix(in oklch, currentColor 6%, transparent)" }}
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
          <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={56}>
            {entries.map((e, i) => (
              <Cell key={i} fill={`url(#sens-bar-${i})`} />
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
      <ResponsiveContainer width="100%" height={180} debounce={50}>
        <BarChart data={entries} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <defs>
            {entries.map((e, i) => (
              <linearGradient
                key={i}
                id={`ready-bar-${i}`}
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop offset="0%" stopColor={e.color} stopOpacity={1} />
                <stop offset="100%" stopColor={e.color} stopOpacity={0.55} />
              </linearGradient>
            ))}
          </defs>
          <XAxis
            dataKey="label"
            tick={{ fontSize: 10, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
            dy={4}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "currentColor" }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />
          <Tooltip
            cursor={{ fill: "color-mix(in oklch, currentColor 6%, transparent)" }}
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
          <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={56}>
            {entries.map((e, i) => (
              <Cell key={i} fill={`url(#ready-bar-${i})`} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
