"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/endpoints";
import { formatDate } from "@/lib/format";
import {
  Card,
  CardContent,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const SEVERITIES = ["critical", "high", "medium", "low"] as const;
type Severity = (typeof SEVERITIES)[number];

const SEVERITY_COLOR: Record<Severity, string> = {
  critical: "border-red-400 bg-red-50 text-red-700",
  high: "border-red-300 bg-red-50 text-red-700",
  medium: "border-amber-300 bg-amber-50 text-amber-700",
  low: "border-slate-300 bg-slate-50 text-slate-700",
};

export default function ViolationsPage() {
  const [severity, setSeverity] = useState<Severity | "all">("all");

  const { data, isLoading } = useQuery({
    queryKey: ["violations", severity],
    queryFn: () =>
      endpoints.violations.list(severity === "all" ? undefined : severity),
  });

  return (
    <div className="p-6 space-y-5 max-w-6xl">
      <div>
        <h1 className="text-xl font-semibold">Vi phạm chính sách</h1>
        <p className="text-sm text-slate-500">
          Các vi phạm policy phát hiện trên dataset
        </p>
      </div>

      <div className="flex gap-2">
        <Button
          size="sm"
          variant={severity === "all" ? "default" : "outline"}
          onClick={() => setSeverity("all")}
        >
          Tất cả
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
            <Card key={v.id}>
              <CardContent className="pt-5">
                <div className="flex items-start gap-3">
                  <Badge
                    variant="outline"
                    className={cn(
                      "font-normal shrink-0",
                      SEVERITY_COLOR[v.severity as Severity] ??
                        "border-slate-200",
                    )}
                  >
                    {v.severity}
                  </Badge>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Link
                        href={`/catalog/${v.dataset_id}`}
                        className="font-semibold hover:underline"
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
                          v.status === "open"
                            ? "border-red-300 text-red-700 bg-red-50"
                            : v.status === "resolved"
                              ? "border-emerald-300 text-emerald-700 bg-emerald-50"
                              : "",
                        )}
                      >
                        {v.status}
                      </Badge>
                    </div>
                    <p className="text-sm text-slate-700 mt-1">{v.message}</p>
                    <div className="text-xs text-slate-500 mt-2">
                      {formatDate(v.created_at)}
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <CardContent className="py-12 text-center text-slate-500">
            Không có vi phạm nào
            {severity !== "all" ? ` ở mức "${severity}"` : ""}.
          </CardContent>
        </Card>
      )}
    </div>
  );
}
