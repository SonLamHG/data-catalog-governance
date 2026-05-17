"use client";

import { useQuery } from "@tanstack/react-query";
import { Eye, EyeOff, Info, Lock } from "lucide-react";

import { endpoints } from "@/lib/endpoints";
import type { DatasetPreviewResponse } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

interface DatasetPreviewTabProps {
  datasetId: number;
  accessDenied?: boolean;
}

const PII_TYPE_LABEL: Record<string, string> = {
  email: "Email",
  phone: "Phone",
  name: "Name",
  id_number: "ID",
  credit_card: "Card",
  date_of_birth: "DOB",
  address: "Address",
  secret: "Secret",
};

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export function DatasetPreviewTab({
  datasetId,
  accessDenied = false,
}: DatasetPreviewTabProps) {
  const t = useTranslations();

  const query = useQuery({
    queryKey: ["dataset-preview", datasetId],
    queryFn: () => endpoints.datasets.preview(datasetId, 10),
    enabled: !accessDenied,
    retry: false,
  });

  if (accessDenied) {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-3 text-muted-foreground">
        <Lock className="size-8 opacity-30" />
        <p className="text-sm">{t("detail.preview.locked")}</p>
      </div>
    );
  }

  if (query.isLoading) {
    return (
      <Card>
        <CardContent className="py-6 space-y-3">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-40 w-full" />
        </CardContent>
      </Card>
    );
  }

  if (query.isError) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-muted-foreground">
          {t("detail.preview.error")}{" "}
          <span className="block text-xs mt-1 opacity-70">
            {query.error instanceof Error ? query.error.message : ""}
          </span>
        </CardContent>
      </Card>
    );
  }

  const data: DatasetPreviewResponse | undefined = query.data;
  if (!data || data.rows.length === 0) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-muted-foreground">
          {t("detail.preview.empty")}
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header strip: sample size + masking indicator */}
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
        <span>
          {t("detail.preview.showing", {
            sample: data.sample_size,
            total: data.total_rows,
          })}
        </span>
        <span aria-hidden="true">·</span>
        <span className="font-mono uppercase tracking-wide">
          {data.sampling_strategy}
        </span>
        <span aria-hidden="true">·</span>
        {data.masked_for_role ? (
          <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400">
            <EyeOff className="size-3.5" />
            {t("detail.preview.masked_active")}
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
            <Eye className="size-3.5" />
            {t("detail.preview.masked_off")}
          </span>
        )}
      </div>

      {/* Disclosure */}
      {data.masking_disclosure && (
        <div className="flex gap-2 rounded-lg border border-amber-200 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/10 px-3 py-2 text-xs text-amber-900 dark:text-amber-200">
          <Info className="size-4 shrink-0 mt-0.5" />
          <p className="leading-relaxed">{data.masking_disclosure}</p>
        </div>
      )}

      {/* Data table */}
      <div className="bg-card rounded-xl border border-border overflow-x-auto shadow-sm">
        <Table zebra>
          <TableHeader sticky>
            <TableRow>
              {data.columns.map((c) => (
                <TableHead key={c.column_name} className="whitespace-nowrap">
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono text-xs">{c.column_name}</span>
                    {c.masked && (
                      <Badge
                        variant="outline"
                        className="font-normal text-[10px] gap-1 border-amber-300 bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300 dark:border-amber-500/30"
                        title={t("detail.preview.column_masked_tooltip", {
                          type: PII_TYPE_LABEL[c.pii_type] ?? c.pii_type,
                        })}
                      >
                        <EyeOff className="size-2.5" />
                        {PII_TYPE_LABEL[c.pii_type] ?? c.pii_type}
                      </Badge>
                    )}
                  </div>
                  <div className="text-[10px] text-muted-foreground font-normal mt-0.5">
                    {c.data_type}
                  </div>
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rows.map((row, rowIdx) => (
              <TableRow key={rowIdx}>
                {data.columns.map((c) => {
                  const cell = formatCell(row[c.column_name]);
                  return (
                    <TableCell
                      key={c.column_name}
                      className={
                        "text-xs whitespace-nowrap max-w-[240px] truncate " +
                        (c.masked
                          ? "font-mono text-amber-700 dark:text-amber-300"
                          : "")
                      }
                      title={cell}
                    >
                      {cell}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
