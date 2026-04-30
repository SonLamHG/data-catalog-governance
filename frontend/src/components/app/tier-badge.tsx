import { cn } from "@/lib/utils";

const TIER_COLORS: Record<number, string> = {
  0: "bg-red-100 text-red-700 ring-red-200 dark:bg-red-500/15 dark:text-red-300 dark:ring-red-500/30",
  1: "bg-orange-100 text-orange-700 ring-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:ring-orange-500/30",
  2: "bg-amber-100 text-amber-700 ring-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:ring-amber-500/30",
  3: "bg-yellow-100 text-yellow-700 ring-yellow-200 dark:bg-yellow-500/15 dark:text-yellow-300 dark:ring-yellow-500/30",
  4: "bg-lime-100 text-lime-700 ring-lime-200 dark:bg-lime-500/15 dark:text-lime-300 dark:ring-lime-500/30",
  5: "bg-emerald-100 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-500/30",
};

const TIER_RING_COLORS: Record<number, string> = {
  0: "bg-red-500 text-white ring-red-200 dark:ring-red-500/30",
  1: "bg-orange-500 text-white ring-orange-200 dark:ring-orange-500/30",
  2: "bg-amber-500 text-white ring-amber-200 dark:ring-amber-500/30",
  3: "bg-yellow-500 text-yellow-950 ring-yellow-200 dark:ring-yellow-500/30",
  4: "bg-lime-500 text-lime-950 ring-lime-200 dark:ring-lime-500/30",
  5: "bg-emerald-500 text-white ring-emerald-200 dark:ring-emerald-500/30",
};

const TIER_LABEL: Record<number, string> = {
  0: "Tier 0 — Not Ready",
  1: "Tier 1 — Initial",
  2: "Tier 2 — Managed",
  3: "Tier 3 — Defined",
  4: "Tier 4 — Quantified",
  5: "Tier 5 — Optimized",
};

const TIER_LABEL_SHORT: Record<number, string> = {
  0: "T0",
  1: "T1",
  2: "T2",
  3: "T3",
  4: "T4",
  5: "T5",
};

type TierBadgeProps = {
  tier: number;
  size?: "sm" | "md" | "lg";
  variant?: "pill" | "ring";
  showLabel?: boolean;
  className?: string;
};

export function TierBadge({
  tier,
  size = "md",
  variant = "pill",
  showLabel = true,
  className,
}: TierBadgeProps) {
  const safeTier = Math.max(0, Math.min(5, Math.round(tier)));

  if (variant === "ring") {
    const ringSize =
      size === "sm"
        ? "size-6 text-[10px]"
        : size === "lg"
          ? "size-10 text-sm"
          : "size-8 text-xs";
    return (
      <span
        className={cn(
          "inline-flex items-center justify-center rounded-full ring-2 font-mono font-bold tabular-nums shrink-0 select-none",
          ringSize,
          TIER_RING_COLORS[safeTier],
          className,
        )}
        title={TIER_LABEL[safeTier]}
        aria-label={TIER_LABEL[safeTier]}
      >
        {TIER_LABEL_SHORT[safeTier]}
      </span>
    );
  }

  const palette = TIER_COLORS[safeTier];
  const sizeCls =
    size === "sm"
      ? "text-[10px] px-1.5 py-0.5 gap-1"
      : size === "lg"
        ? "text-sm px-3 py-1 gap-2"
        : "text-xs px-2 py-0.5 gap-1.5";
  return (
    <span
      className={cn(
        "inline-flex items-center font-semibold rounded-full ring-1 ring-inset tabular-nums",
        palette,
        sizeCls,
        className,
      )}
      title={TIER_LABEL[safeTier]}
    >
      <span className="font-mono">{TIER_LABEL_SHORT[safeTier]}</span>
      {showLabel && (
        <span className="font-normal opacity-90 hidden sm:inline">
          {TIER_LABEL[safeTier].split("—")[1]?.trim()}
        </span>
      )}
    </span>
  );
}

export function tierLabel(tier: number): string {
  return TIER_LABEL[Math.max(0, Math.min(5, Math.round(tier)))];
}
