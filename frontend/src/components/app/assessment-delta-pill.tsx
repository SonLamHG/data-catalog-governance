import { ArrowDown, ArrowUp, Minus } from "lucide-react";
import { cn } from "@/lib/utils";

export function AssessmentDeltaPill({
  current,
  previous,
  precision = 1,
  className,
  flatThreshold = 0.05,
}: {
  current: number;
  previous: number | null | undefined;
  precision?: number;
  className?: string;
  flatThreshold?: number;
}) {
  if (
    previous === null ||
    previous === undefined ||
    Number.isNaN(previous) ||
    Number.isNaN(current)
  ) {
    return null;
  }

  const delta = current - previous;
  const abs = Math.abs(delta);
  const isFlat = abs < flatThreshold;
  const isUp = delta > 0;

  const cls = isFlat
    ? "bg-muted text-muted-foreground border-border"
    : isUp
      ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30"
      : "bg-red-50 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-300 dark:border-red-500/30";

  const Icon = isFlat ? Minus : isUp ? ArrowUp : ArrowDown;
  const sign = isFlat ? "" : isUp ? "+" : "−";
  const valueStr = abs.toFixed(precision);

  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border text-[11px] font-medium tabular-nums",
        cls,
        className,
      )}
      title={`Δ vs lần trước: ${sign}${valueStr}`}
      aria-label={`Delta ${sign}${valueStr}`}
    >
      <Icon className="size-3" aria-hidden="true" />
      <span>
        {sign}
        {valueStr}
      </span>
    </span>
  );
}
