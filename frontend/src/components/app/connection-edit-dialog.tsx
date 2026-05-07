"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { endpoints, type ConnectionRead } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { ApiError } from "@/lib/api";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/**
 * PATCH-form for a connection row. Covers the fields that don't define
 * identity (DSN/source_table/connector_type are immutable post-create — see
 * backend ConnectionUpdateRequest comment).
 *
 * Uses the same comma-separated-list convention as the create wizard so
 * stewards don't need to learn two patterns.
 */
export function ConnectionEditDialog({
  conn,
  open,
  onOpenChange,
}: {
  conn: ConnectionRead | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations();
  const qc = useQueryClient();

  // Initialise from connection on open. Sentinels: null = "leave alone".
  const [pkColumns, setPkColumns] = useState("");
  const [mandatoryColumns, setMandatoryColumns] = useState("");
  const [freshnessColumn, setFreshnessColumn] = useState("");
  const [freshnessSlaDays, setFreshnessSlaDays] = useState("");
  const [sampleSizeCap, setSampleSizeCap] = useState("");
  const [active, setActive] = useState(true);
  const [hydrated, setHydrated] = useState<number | null>(null);

  // Hydrate when dialog opens for a different connection. We don't useEffect
  // here because the lint rule against setState-in-effect bites; instead
  // detect identity change in render and update via a derived branch.
  if (open && conn && hydrated !== conn.id) {
    setPkColumns((conn.primary_key_columns ?? []).join(", "));
    setMandatoryColumns((conn.mandatory_columns ?? []).join(", "));
    setFreshnessColumn(conn.freshness_column ?? "");
    setFreshnessSlaDays(
      conn.freshness_sla_days != null ? String(conn.freshness_sla_days) : "",
    );
    setSampleSizeCap(String(conn.sample_size_cap));
    setActive(conn.active);
    setHydrated(conn.id);
  }
  if (!open && hydrated !== null) {
    setHydrated(null);
  }

  const mutation = useMutation({
    mutationFn: () => {
      if (!conn) throw new Error("No connection");
      return endpoints.connections.patch(conn.id, {
        primary_key_columns: csvSplit(pkColumns),
        mandatory_columns: csvSplit(mandatoryColumns),
        freshness_column: freshnessColumn || null,
        freshness_sla_days: freshnessSlaDays
          ? Number(freshnessSlaDays)
          : null,
        sample_size_cap: sampleSizeCap ? Number(sampleSizeCap) : null,
        active,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["connections"] });
      qc.invalidateQueries({
        queryKey: ["connection", "by-dataset", conn?.dataset_id],
      });
      toast.success(t("connection_edit.toast.ok"));
      onOpenChange(false);
    },
    onError: (err: ApiError | Error) => {
      const detail =
        err instanceof ApiError
          ? String(
              (err.detail as { detail?: unknown } | null)?.detail ?? err.message,
            )
          : err.message;
      toast.error(t("connection_edit.toast.fail"), { description: detail });
    },
  });

  if (!conn) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {t("connection_edit.title", { name: conn.dataset_name })}
          </DialogTitle>
          <DialogDescription>{t("connection_edit.subtitle")}</DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="pk_columns">{t("connect.field.pk_columns")}</Label>
            <Input
              id="pk_columns"
              value={pkColumns}
              onChange={(e) => setPkColumns(e.target.value)}
              placeholder="id"
            />
            <p className="text-xs text-muted-foreground">
              {t("connect.hint.pk_columns")}
            </p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="mandatory_columns">
              {t("connect.field.mandatory_columns")}
            </Label>
            <Input
              id="mandatory_columns"
              value={mandatoryColumns}
              onChange={(e) => setMandatoryColumns(e.target.value)}
              placeholder="id, customer_id"
            />
            <p className="text-xs text-muted-foreground">
              {t("connect.hint.mandatory_columns")}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="freshness_column">
                {t("connect.field.freshness_column")}
              </Label>
              <Input
                id="freshness_column"
                value={freshnessColumn}
                onChange={(e) => setFreshnessColumn(e.target.value)}
                placeholder="updated_at"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="freshness_sla_days">
                {t("connect.field.freshness_sla_days")}
              </Label>
              <Input
                id="freshness_sla_days"
                type="number"
                min={1}
                value={freshnessSlaDays}
                onChange={(e) => setFreshnessSlaDays(e.target.value)}
                placeholder="30"
              />
            </div>
          </div>
          <p className="text-xs text-muted-foreground -mt-1">
            {t("connect.hint.freshness")}
          </p>
          <div className="space-y-1.5">
            <Label htmlFor="sample_size_cap">
              {t("connection_edit.field.sample_size_cap")}
            </Label>
            <Input
              id="sample_size_cap"
              type="number"
              min={100}
              value={sampleSizeCap}
              onChange={(e) => setSampleSizeCap(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-2 pt-1">
            <input
              id="active"
              type="checkbox"
              checked={active}
              onChange={(e) => setActive(e.target.checked)}
              className="size-4 rounded border-input"
            />
            <Label htmlFor="active" className="text-sm font-normal">
              {t("connection_edit.field.active")}
            </Label>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("connection_edit.cancel")}
          </Button>
          <Button onClick={() => mutation.mutate()} disabled={mutation.isPending}>
            {mutation.isPending
              ? t("connection_edit.saving")
              : t("connection_edit.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function csvSplit(s: string): string[] | null {
  const parts = s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  return parts.length ? parts : null;
}
