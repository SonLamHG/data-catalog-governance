"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Trash2 } from "lucide-react";
import { endpoints } from "@/lib/endpoints";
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
 * Destructive confirmation for dataset deletion. Type-to-confirm pattern:
 * user must type the exact dataset name before the Delete button enables.
 *
 * On success: toast with impact summary, redirect to /catalog, invalidate
 * relevant queries so list views refresh.
 */
export function DatasetDeleteDialog({
  datasetId,
  datasetName,
  open,
  onOpenChange,
}: {
  datasetId: number;
  datasetName: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations();
  const router = useRouter();
  const qc = useQueryClient();
  const [typed, setTyped] = useState("");

  const mutation = useMutation({
    mutationFn: () => endpoints.datasets.delete(datasetId),
    onSuccess: (resp) => {
      // Build a tight summary for the toast — list only the non-zero buckets
      const parts: string[] = [];
      if (resp.columns) parts.push(`${resp.columns} columns`);
      if (resp.source_connection_removed) parts.push("connection");
      if (resp.lineage_edges) parts.push(`${resp.lineage_edges} lineage`);
      if (resp.readiness_assessments)
        parts.push(`${resp.readiness_assessments} assess`);
      if (resp.sensitivity_classifications)
        parts.push(`${resp.sensitivity_classifications} classify`);
      if (resp.policy_violations)
        parts.push(`${resp.policy_violations} violations`);
      if (resp.ai_job_runs) parts.push(`${resp.ai_job_runs} jobs`);
      if (resp.csv_file_unlinked) parts.push("csv file");

      toast.success(
        t("dataset_delete.toast.ok", { name: resp.dataset_name }),
        { description: parts.join(" · ") },
      );

      qc.invalidateQueries({ queryKey: ["datasets"] });
      qc.invalidateQueries({ queryKey: ["connections"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });

      onOpenChange(false);
      router.push("/catalog");
    },
    onError: (err: ApiError | Error) => {
      const detail =
        err instanceof ApiError
          ? String(
              (err.detail as { detail?: unknown } | null)?.detail ?? err.message,
            )
          : err.message;
      toast.error(t("dataset_delete.toast.fail"), { description: detail });
    },
  });

  const canDelete = typed === datasetName && !mutation.isPending;

  function handleClose(o: boolean) {
    if (mutation.isPending) return; // don't close mid-flight
    if (!o) setTyped("");
    onOpenChange(o);
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-red-700">
            <AlertTriangle className="size-4" />
            {t("dataset_delete.title", { name: datasetName })}
          </DialogTitle>
          <DialogDescription>
            {t("dataset_delete.subtitle")}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-900 space-y-1">
            <div className="font-medium">{t("dataset_delete.impact_label")}</div>
            <ul className="list-disc ml-4 text-xs space-y-0.5">
              <li>{t("dataset_delete.impact.columns")}</li>
              <li>{t("dataset_delete.impact.connection")}</li>
              <li>{t("dataset_delete.impact.lineage")}</li>
              <li>{t("dataset_delete.impact.readiness")}</li>
              <li>{t("dataset_delete.impact.sensitivity")}</li>
              <li>{t("dataset_delete.impact.violations")}</li>
              <li>{t("dataset_delete.impact.jobs")}</li>
              <li>{t("dataset_delete.impact.csv")}</li>
            </ul>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="confirm">
              {t("dataset_delete.type_to_confirm", { name: datasetName })}
            </Label>
            <Input
              id="confirm"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              placeholder={datasetName}
              autoComplete="off"
              spellCheck={false}
              className="font-mono"
            />
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => handleClose(false)}
            disabled={mutation.isPending}
          >
            {t("dataset_delete.cancel")}
          </Button>
          <Button
            onClick={() => mutation.mutate()}
            disabled={!canDelete}
            className="bg-red-600 hover:bg-red-700 text-white"
          >
            <Trash2 className="size-3.5 mr-1" />
            {mutation.isPending
              ? t("dataset_delete.deleting")
              : t("dataset_delete.confirm")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
