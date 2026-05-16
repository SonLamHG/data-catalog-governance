"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ClipboardCheck } from "lucide-react";
import { endpoints, type PendingClassificationItem } from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { useTranslations, useI18n } from "@/lib/i18n";
import { formatDate, getSensitivityLabel } from "@/lib/format";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Button, buttonVariants } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/app/empty-state";
import { SensitivityBadge } from "@/components/app/sensitivity-badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

function ConfidenceCell({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone =
    value >= 0.8
      ? "text-emerald-600 dark:text-emerald-400"
      : value >= 0.7
        ? "text-amber-600 dark:text-amber-400"
        : "text-red-600 dark:text-red-400";
  return <span className={`font-mono text-xs ${tone}`}>{pct}%</span>;
}

export default function SensitivityReviewQueuePage() {
  const t = useTranslations();
  const locale = useI18n((s) => s.locale);
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canReview = userRoles.some((r) =>
    ["admin", "data_steward"].includes(r),
  );

  const { data, isLoading } = useQuery({
    queryKey: ["sensitivity-pending"],
    queryFn: () => endpoints.ai.pendingClassifications(100),
    enabled: canReview,
  });

  if (!canReview) {
    return (
      <div className="p-6">
        <EmptyState
          title={t("reviews.no_permission.title")}
          description={t("reviews.no_permission.body")}
        />
      </div>
    );
  }

  return (
    <div className="p-6 space-y-5 max-w-5xl mx-auto w-full">
      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-semibold tracking-tight flex items-center gap-2">
          <span className="inline-flex size-8 items-center justify-center rounded-lg bg-gradient-to-br from-amber-500/20 to-amber-500/5 ring-1 ring-amber-500/20 text-amber-600 dark:text-amber-400">
            <ClipboardCheck className="size-4" />
          </span>
          {t("reviews.sensitivity.title")}
        </h1>
        <p className="text-sm text-muted-foreground">
          {t("reviews.sensitivity.subtitle")}
        </p>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-14 rounded-md" />
          ))}
        </div>
      ) : !data || data.length === 0 ? (
        <Card>
          <CardContent className="p-8">
            <EmptyState
              title={t("reviews.sensitivity.empty.title")}
              description={t("reviews.sensitivity.empty.body")}
            />
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="px-4 py-3 border-b text-xs text-muted-foreground">
              {t("reviews.sensitivity.count", { count: data.length })}
            </div>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("reviews.sensitivity.col.dataset")}</TableHead>
                  <TableHead>{t("reviews.sensitivity.col.label")}</TableHead>
                  <TableHead>{t("reviews.sensitivity.col.confidence")}</TableHead>
                  <TableHead>{t("reviews.sensitivity.col.explanation")}</TableHead>
                  <TableHead>{t("reviews.sensitivity.col.classified_at")}</TableHead>
                  <TableHead className="text-right">
                    {t("reviews.sensitivity.col.actions")}
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.map((row: PendingClassificationItem) => (
                  <TableRow key={row.classification_id}>
                    <TableCell className="font-medium">
                      <Link
                        href={`/catalog/${row.dataset_id}`}
                        className="hover:text-primary"
                      >
                        {row.dataset_name}
                      </Link>
                    </TableCell>
                    <TableCell>
                      <SensitivityBadge value={row.label} />
                    </TableCell>
                    <TableCell>
                      <ConfidenceCell value={row.confidence} />
                    </TableCell>
                    <TableCell className="max-w-[320px]">
                      <p className="text-xs text-muted-foreground line-clamp-2">
                        {row.explanation}
                      </p>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {formatDate(row.classified_at, locale)}
                    </TableCell>
                    <TableCell className="text-right">
                      <Link
                        href={`/catalog/${row.dataset_id}?tab=sensitivity`}
                        className={buttonVariants({
                          variant: "outline",
                          size: "sm",
                        })}
                      >
                        {t("reviews.sensitivity.col.review")}
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
