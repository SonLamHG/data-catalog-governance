"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Activity,
  Database,
  MoreHorizontal,
  Pencil,
  Plug,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { endpoints, type ConnectionRead } from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import { ApiError } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { Card, CardContent } from "@/components/ui/card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ConnectionHealthBadge } from "@/components/app/connection-health-badge";
import { ConnectionEditDialog } from "@/components/app/connection-edit-dialog";
import { EmptyState } from "@/components/app/empty-state";
import { cn } from "@/lib/utils";

export default function ConnectionsPage() {
  const t = useTranslations();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canUse = userRoles.some((r) => ["admin", "data_steward"].includes(r));

  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["connections"],
    queryFn: () => endpoints.connections.list(),
    enabled: canUse,
  });

  // Track which row has an in-flight action so we can spin/disable per-row
  // without freezing the whole table.
  const [busyId, setBusyId] = useState<number | null>(null);

  const healthMut = useMutation({
    mutationFn: (id: number) => endpoints.connections.health(id),
    onMutate: (id) => setBusyId(id),
    onSettled: () => setBusyId(null),
    onSuccess: (resp) => {
      qc.invalidateQueries({ queryKey: ["connections"] });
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
    mutationFn: (id: number) => endpoints.connections.resync(id),
    onMutate: (id) => setBusyId(id),
    onSettled: () => setBusyId(null),
    onSuccess: (resp) => {
      qc.invalidateQueries({ queryKey: ["connections"] });
      qc.invalidateQueries({ queryKey: ["dataset", resp.dataset_id] });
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

  const deleteMut = useMutation({
    mutationFn: (id: number) => endpoints.connections.delete(id),
    onMutate: (id) => setBusyId(id),
    onSettled: () => setBusyId(null),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["connections"] });
      toast.success(t("connections.delete.toast.ok"));
    },
    onError: (err: Error) =>
      toast.error(t("connections.delete.toast.fail"), { description: err.message }),
  });

  function onResync(id: number) {
    if (window.confirm(t("connections.resync.confirm"))) {
      resyncMut.mutate(id);
    }
  }
  function onDelete(id: number) {
    if (window.confirm(t("connections.delete.confirm"))) {
      deleteMut.mutate(id);
    }
  }

  // Edit dialog state — open + which connection to load
  const [editing, setEditing] = useState<ConnectionRead | null>(null);

  if (!canUse) {
    return (
      <div className="p-6 max-w-2xl">
        <Card>
          <CardContent className="p-6 text-sm text-foreground/80">
            {t("connect.no_permission")}
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-end justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-heading text-2xl font-semibold tracking-tight flex items-center gap-2">
            <span className="inline-flex size-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary/20 to-primary/5 ring-1 ring-primary/20 text-primary">
              <Plug className="size-4" />
            </span>
            {t("connections.title")}
          </h1>
          <p className="text-sm text-muted-foreground">
            {t("connections.subtitle")}
          </p>
        </div>
        <Link href="/connect" className={buttonVariants({ size: "sm" })}>
          + {t("connections.add")}
        </Link>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="p-6 space-y-2">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-10 w-full" />
            ))}
          </CardContent>
        </Card>
      ) : !data || data.length === 0 ? (
        <Card>
          <CardContent>
            <EmptyState
              icon={Database}
              title={t("connections.title")}
              description={t("connections.empty")}
              action={
                <Link href="/connect" className={buttonVariants({ size: "sm" })}>
                  + {t("connections.add")}
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <div className="bg-card rounded-xl border overflow-hidden shadow-sm">
          <Table density="compact">
            <TableHeader>
              <TableRow>
                <TableHead>{t("connections.col.dataset")}</TableHead>
                <TableHead>{t("connections.col.connector")}</TableHead>
                <TableHead>{t("connections.col.source_table")}</TableHead>
                <TableHead>{t("connections.col.health")}</TableHead>
                <TableHead>{t("connections.col.checked")}</TableHead>
                <TableHead className="text-right">
                  {t("connections.col.actions")}
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((c) => (
                <ConnectionRow
                  key={c.id}
                  c={c}
                  busy={busyId === c.id}
                  onHealth={() => healthMut.mutate(c.id)}
                  onResync={() => onResync(c.id)}
                  onDelete={() => onDelete(c.id)}
                  onEdit={() => setEditing(c)}
                  t={t}
                />
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      <ConnectionEditDialog
        conn={editing}
        open={editing !== null}
        onOpenChange={(o) => !o && setEditing(null)}
      />
    </div>
  );
}

function ConnectionRow({
  c,
  busy,
  onHealth,
  onResync,
  onDelete,
  onEdit,
  t,
}: {
  c: ConnectionRead;
  busy: boolean;
  onHealth: () => void;
  onResync: () => void;
  onDelete: () => void;
  onEdit: () => void;
  t: ReturnType<typeof useTranslations>;
}) {
  return (
    <TableRow className={cn(!c.active && "opacity-60")}>
      <TableCell>
        <Link
          href={`/catalog/${c.dataset_id}`}
          className="font-medium hover:underline"
        >
          {c.dataset_name || `dataset #${c.dataset_id}`}
        </Link>
      </TableCell>
      <TableCell>
        <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-muted">
          {c.connector_type}
        </span>
      </TableCell>
      <TableCell className="font-mono text-xs">{c.source_table}</TableCell>
      <TableCell>
        <ConnectionHealthBadge status={c.last_health_status} />
        {c.last_health_status &&
          c.last_health_status !== "ok" &&
          c.last_health_error && (
            <div
              className="text-[11px] text-muted-foreground mt-1 truncate max-w-[200px]"
              title={c.last_health_error}
            >
              {c.last_health_error}
            </div>
          )}
      </TableCell>
      <TableCell className="text-xs text-muted-foreground">
        {c.last_health_check_at
          ? relativeTime(c.last_health_check_at)
          : t("connections.health.never")}
      </TableCell>
      <TableCell className="text-right">
        <DropdownMenu>
          <DropdownMenuTrigger render={
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              aria-label={t("connections.col.actions")}
            >
              {busy ? (
                <RefreshCw className="size-4 animate-spin" />
              ) : (
                <MoreHorizontal className="size-4" />
              )}
            </Button>
          } />
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={onHealth}>
              <Activity className="size-3.5" />
              {t("connections.action.health")}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={onResync}>
              <RefreshCw className="size-3.5" />
              {t("connections.action.resync")}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={onEdit}>
              <Pencil className="size-3.5" />
              {t("connections.action.edit")}
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onClick={onDelete}
              className="text-red-600 focus:text-red-700"
            >
              <Trash2 className="size-3.5" />
              {t("connections.action.delete")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </TableCell>
    </TableRow>
  );
}
