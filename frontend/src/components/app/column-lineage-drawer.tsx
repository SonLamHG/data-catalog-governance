"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { endpoints } from "@/lib/endpoints";

const TRANSFORMATION_TYPE_LABEL_VI: Record<string, string> = {
  identity: "Sao chép",
  transformation: "Biến đổi",
  aggregation: "Tổng hợp",
  join: "Kết hợp",
  filter: "Lọc",
};

const TRANSFORMATION_TYPE_COLOR: Record<string, string> = {
  identity: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300",
  transformation:
    "bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300",
  aggregation: "bg-violet-50 text-violet-700 dark:bg-violet-950/40 dark:text-violet-300",
  join: "bg-sky-50 text-sky-700 dark:bg-sky-950/40 dark:text-sky-300",
  filter: "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300",
};

export function ColumnLineageDrawer({
  edgeId,
  edgeLabel,
  open,
  onOpenChange,
}: {
  edgeId: number | null;
  edgeLabel: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const query = useQuery({
    queryKey: ["lineage-columns", edgeId],
    queryFn: () => endpoints.lineage.columns(edgeId!),
    enabled: open && edgeId != null,
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Column lineage</DialogTitle>
        </DialogHeader>

        {edgeLabel && (
          <div className="text-xs text-slate-500 dark:text-slate-400">
            Edge: <span className="font-mono">{edgeLabel}</span>
          </div>
        )}

        {query.isLoading && (
          <div className="space-y-2 py-2">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        )}

        {query.isError && (
          <div className="rounded border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/30 dark:text-rose-300">
            <Loader2 className="mr-2 inline h-4 w-4" />
            Không tải được column lineage
          </div>
        )}

        {query.data && query.data.length === 0 && (
          <div className="rounded border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
            Chưa có column-level lineage cho edge này.
          </div>
        )}

        {query.data && query.data.length > 0 && (
          <ul className="max-h-[60vh] space-y-2 overflow-y-auto">
            {query.data.map((m) => (
              <li
                key={m.id}
                className="rounded border border-slate-200 p-3 text-sm dark:border-slate-700"
              >
                <div className="flex items-center gap-2 font-mono text-xs">
                  <span className="text-slate-700 dark:text-slate-300">
                    {m.source_column_name ?? m.source_field_name ?? "—"}
                  </span>
                  <ArrowRight className="h-3 w-3 text-slate-400" />
                  <span className="text-emerald-700 dark:text-emerald-300">
                    {m.target_column_name ?? `col#${m.target_column_id}`}
                  </span>
                  <Badge
                    variant="outline"
                    className={
                      "ml-auto border-0 text-[10px] font-normal " +
                      (TRANSFORMATION_TYPE_COLOR[m.transformation_type] ?? "")
                    }
                  >
                    {TRANSFORMATION_TYPE_LABEL_VI[m.transformation_type] ??
                      m.transformation_type}
                  </Badge>
                </div>
                {m.transformation_description && (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {m.transformation_description}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  );
}
