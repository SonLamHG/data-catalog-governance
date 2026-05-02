"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints, type ReadinessV2Measure } from "@/lib/endpoints";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const MEASURE_QUERY_KEY = ["readiness-v2", "measures", "catalog"] as const;

type MeasureCatalog = {
  list: ReadinessV2Measure[];
  map: Map<string, ReadinessV2Measure>;
};

export function useMeasureCatalog() {
  return useQuery({
    queryKey: MEASURE_QUERY_KEY,
    queryFn: () => endpoints.readinessV2.measures(),
    staleTime: 10 * 60_000,
    select: (data): MeasureCatalog => {
      const map = new Map<string, ReadinessV2Measure>();
      for (const m of data) map.set(m.code, m);
      return { list: data, map };
    },
  });
}

export function useMeasureName(code: string): string {
  const locale = useI18n((s) => s.locale);
  const { data } = useMeasureCatalog();
  const m = data?.map.get(code);
  if (!m) return code;
  if (locale === "en" && m.name_en) return m.name_en;
  return m.name_vi;
}

export function MeasureLabel({
  code,
  withCode = false,
  className,
}: {
  code: string;
  withCode?: boolean;
  className?: string;
}) {
  const name = useMeasureName(code);
  const isFallback = name === code;

  if (isFallback) {
    return (
      <span className={cn("font-mono text-xs", className)} title={code}>
        {code}
      </span>
    );
  }

  return (
    <span
      className={cn("flex items-baseline gap-1.5 min-w-0 overflow-hidden", className)}
      title={name}
    >
      <span className="text-sm truncate">{name}</span>
      {withCode && (
        <span className="text-[10px] font-mono text-muted-foreground shrink-0">
          {code}
        </span>
      )}
    </span>
  );
}
