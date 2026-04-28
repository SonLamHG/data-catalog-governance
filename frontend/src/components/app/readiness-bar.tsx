"use client";

import { cn } from "@/lib/utils";
import { getReadinessLabel, readinessColor } from "@/lib/format";
import { useTranslations } from "@/lib/i18n";

export function ReadinessBar({
  score,
  level,
  compact = false,
}: {
  score: number | null | undefined;
  level: string | null | undefined;
  compact?: boolean;
}) {
  const t = useTranslations();
  const val = score ?? 0;
  return (
    <div className={cn("flex items-center gap-2", compact ? "text-xs" : "text-sm")}>
      <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden min-w-[60px]">
        <div
          className={cn(
            "h-full rounded-full transition-[width] duration-500",
            val >= 80
              ? "bg-emerald-500"
              : val >= 60
                ? "bg-amber-500"
                : "bg-red-500",
          )}
          style={{ width: `${Math.min(100, val)}%` }}
        />
      </div>
      <span className={cn("font-mono tabular-nums shrink-0 w-10 text-right", readinessColor(val))}>
        {val.toFixed(0)}
      </span>
      {level && !compact && (
        <span className="text-xs text-muted-foreground shrink-0">
          {getReadinessLabel(level, t)}
        </span>
      )}
    </div>
  );
}
