"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { endpoints } from "@/lib/endpoints";
import {
  SEVERITY_COLOR,
  VIOLATION_STATUS_COLOR,
  formatDate,
} from "@/lib/format";
import { useTranslations, useI18n } from "@/lib/i18n";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/app/empty-state";
import { cn } from "@/lib/utils";

const SEVERITIES = ["critical", "high", "medium", "low"] as const;
type Severity = (typeof SEVERITIES)[number];

export default function ViolationsPage() {
  const t = useTranslations();
  const locale = useI18n((s) => s.locale);
  const [severity, setSeverity] = useState<Severity | "all">("all");

  const { data, isLoading } = useQuery({
    queryKey: ["violations", severity],
    queryFn: () =>
      endpoints.violations.list(severity === "all" ? undefined : severity),
  });

  return (
    <div className="p-6 space-y-5 max-w-6xl">
      <div>
        <h1 className="text-xl font-semibold">{t("violations.title")}</h1>
        <p className="text-sm text-muted-foreground">
          {t("violations.subtitle")}
        </p>
      </div>

      <div className="flex gap-2 flex-wrap">
        <Button
          size="sm"
          variant={severity === "all" ? "default" : "outline"}
          onClick={() => setSeverity("all")}
        >
          {t("violations.filter.all")}
        </Button>
        {SEVERITIES.map((s) => (
          <Button
            key={s}
            size="sm"
            variant={severity === s ? "default" : "outline"}
            onClick={() => setSeverity(s)}
          >
            {s}
          </Button>
        ))}
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-20" />
          ))}
        </div>
      ) : data && data.items.length > 0 ? (
        <div className="space-y-3">
          {data.items.map((v) => (
            <Card key={v.id} interactive>
              <CardContent className="pt-5">
                <div className="flex items-start gap-3">
                  <Badge
                    variant="outline"
                    className={cn(
                      "font-normal shrink-0",
                      SEVERITY_COLOR[v.severity] ?? "border-border",
                    )}
                  >
                    {v.severity}
                  </Badge>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Link
                        href={`/catalog/${v.dataset_id}`}
                        className="font-semibold hover:text-primary hover:underline transition-colors"
                      >
                        {v.dataset_name}
                      </Link>
                      <Badge variant="secondary" className="text-[10px]">
                        {v.violation_type}
                      </Badge>
                      <Badge
                        variant="outline"
                        className={cn(
                          "text-[10px] font-normal",
                          VIOLATION_STATUS_COLOR[v.status] ?? "",
                        )}
                      >
                        {v.status}
                      </Badge>
                    </div>
                    <p className="text-sm text-foreground/80 mt-1">
                      {v.message}
                    </p>
                    <div className="text-xs text-muted-foreground mt-2">
                      {formatDate(v.created_at, locale)}
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <CardContent>
            <EmptyState
              icon={ShieldCheck}
              title={t("violations.empty.title")}
              description={
                severity !== "all"
                  ? t("violations.empty.desc.filtered", { severity })
                  : t("violations.empty.desc")
              }
              action={
                severity !== "all" ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setSeverity("all")}
                  >
                    {t("violations.show_all")}
                  </Button>
                ) : undefined
              }
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
