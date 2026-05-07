"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Plug, RefreshCw, Activity } from "lucide-react";
import { endpoints } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { ApiError } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { Card, CardContent } from "@/components/ui/card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ConnectionHealthBadge } from "@/components/app/connection-health-badge";
import { cn } from "@/lib/utils";

/**
 * Lives at the top of the Schema tab. Shows whether this dataset is backed
 * by a live source connection and exposes one-click health-check + re-sync.
 *
 * For viewers / readers: just informational. For admin / data_steward: action
 * buttons appear.
 */
export function ConnectionStatusCard({ datasetId }: { datasetId: number }) {
  const t = useTranslations();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canAct = userRoles.some((r) => ["admin", "data_steward"].includes(r));
  const qc = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["connection", "by-dataset", datasetId],
    queryFn: () => endpoints.connections.byDataset(datasetId),
  });

  const conn = data?.[0] ?? null;

  const healthMut = useMutation({
    mutationFn: () => endpoints.connections.health(conn!.id),
    onSuccess: (resp) => {
      qc.invalidateQueries({ queryKey: ["connection", "by-dataset", datasetId] });
      if (resp.status === "ok") {
        toast.success(
          t("connections.health.toast.ok", { rows: resp.total_rows ?? 0 }),
        );
      } else {
        toast.error(t("connections.health.toast.fail"), {
          description: resp.error ?? resp.status,
        });
      }
    },
    onError: (err: Error) =>
      toast.error(t("connections.health.toast.fail"), { description: err.message }),
  });

  const resyncMut = useMutation({
    mutationFn: () => endpoints.connections.resync(conn!.id),
    onSuccess: (resp) => {
      qc.invalidateQueries({ queryKey: ["connection", "by-dataset", datasetId] });
      qc.invalidateQueries({ queryKey: ["dataset", datasetId] });
      toast.success(
        t("connections.resync.toast.ok", {
          added: resp.columns_added,
          type_changed: resp.columns_type_changed,
          nullable_changed: resp.columns_nullable_changed,
          removed: resp.columns_removed,
        }),
      );
    },
    onError: (err: ApiError | Error) => {
      const detail =
        err instanceof ApiError
          ? String(
              (err.detail as { detail?: unknown } | null)?.detail ?? err.message,
            )
          : err.message;
      toast.error(t("connections.resync.toast.fail"), { description: detail });
    },
  });

  function onResync() {
    if (!conn) return;
    if (window.confirm(t("connections.resync.confirm"))) {
      resyncMut.mutate();
    }
  }

  if (isLoading) {
    return (
      <Card>
        <CardContent className="p-3">
          <Skeleton className="h-8 w-full" />
        </CardContent>
      </Card>
    );
  }

  if (!conn) {
    return (
      <Card className="border-dashed">
        <CardContent className="p-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0 text-sm text-muted-foreground">
            <Plug className="size-4 shrink-0" />
            <span className="truncate">{t("detail.connection.none")}</span>
          </div>
          {canAct && (
            <Link
              href="/connect"
              className={buttonVariants({ size: "sm", variant: "outline" })}
            >
              + {t("nav.connect")}
            </Link>
          )}
        </CardContent>
      </Card>
    );
  }

  const busy = healthMut.isPending || resyncMut.isPending;
  const checkedLabel = conn.last_health_check_at
    ? t("detail.connection.last_check", {
        when: relativeTime(conn.last_health_check_at),
      })
    : t("detail.connection.never_checked");

  return (
    <Card>
      <CardContent className="p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <Plug className="size-4 text-primary shrink-0" />
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-muted">
                {conn.connector_type}
              </span>
              <span className="font-mono text-xs text-foreground/80 truncate">
                {conn.source_table}
              </span>
              <ConnectionHealthBadge status={conn.last_health_status} />
            </div>
            <div className="text-[11px] text-muted-foreground mt-0.5">
              {checkedLabel}
            </div>
          </div>
        </div>
        {canAct && (
          <div className="flex items-center gap-1 shrink-0">
            <Button
              size="sm"
              variant="outline"
              onClick={() => healthMut.mutate()}
              disabled={busy}
            >
              <Activity className="size-3.5 mr-1" />
              {healthMut.isPending
                ? t("connections.health.checking")
                : t("connections.action.health")}
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={onResync}
              disabled={busy}
            >
              <RefreshCw
                className={cn("size-3.5 mr-1", resyncMut.isPending && "animate-spin")}
              />
              {t("connections.action.resync")}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
