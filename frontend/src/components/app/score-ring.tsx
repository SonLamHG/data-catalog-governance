"use client";

import { cn } from "@/lib/utils";

const TIER_TEXT_COLOR: Record<number, string> = {
  0: "text-red-500 dark:text-red-400",
  1: "text-orange-500 dark:text-orange-400",
  2: "text-amber-500 dark:text-amber-400",
  3: "text-yellow-500 dark:text-yellow-400",
  4: "text-lime-500 dark:text-lime-400",
  5: "text-emerald-500 dark:text-emerald-400",
};

function colorByScore(score: number): string {
  if (score >= 80) return "text-emerald-500 dark:text-emerald-400";
  if (score >= 60) return "text-amber-500 dark:text-amber-400";
  return "text-red-500 dark:text-red-400";
}

const SIZES = {
  sm: { box: 48, stroke: 4, font: "text-xs", sub: "text-[9px]" },
  md: { box: 72, stroke: 5, font: "text-base", sub: "text-[10px]" },
  lg: { box: 112, stroke: 7, font: "text-2xl", sub: "text-xs" },
} as const;

export type ScoreRingProps = {
  score: number;
  tier?: number;
  size?: keyof typeof SIZES;
  showValue?: boolean;
  label?: string;
  ariaLabel?: string;
  className?: string;
};

export function ScoreRing({
  score,
  tier,
  size = "md",
  showValue = true,
  label,
  ariaLabel,
  className,
}: ScoreRingProps) {
  const { box, stroke, font, sub } = SIZES[size];
  const safe = Math.max(0, Math.min(100, Number.isFinite(score) ? score : 0));
  const colorCls =
    tier !== undefined
      ? TIER_TEXT_COLOR[Math.max(0, Math.min(5, Math.round(tier)))]
      : colorByScore(safe);

  // viewBox is 36×36 with center at (18, 18). Outer extent of the stroked
  // ring is r + stroke/2; keep that strictly inside the viewBox so the ring
  // is not clipped at the edges (round line-caps + antialiasing add a hair).
  const radius = 18 - stroke / 2 - 0.5;
  const circumference = 2 * Math.PI * radius;
  const dash = (safe / 100) * circumference;

  return (
    <div
      role="img"
      aria-label={ariaLabel ?? `${label ?? "Score"}: ${safe.toFixed(1)} / 100`}
      className={cn(
        "relative inline-flex items-center justify-center shrink-0",
        colorCls,
        className,
      )}
      style={{ width: box, height: box }}
    >
      <svg
        viewBox="0 0 36 36"
        width={box}
        height={box}
        className="-rotate-90"
        aria-hidden="true"
      >
        <circle
          cx="18"
          cy="18"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth={stroke}
          opacity={0.18}
        />
        <circle
          cx="18"
          cy="18"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${dash} ${circumference}`}
          className="transition-[stroke-dasharray] duration-700 ease-out"
        />
      </svg>
      {showValue && (
        <div className="absolute inset-0 flex flex-col items-center justify-center text-foreground">
          <span className={cn("font-semibold tabular-nums leading-none", font)}>
            {safe >= 99.95 ? "100" : safe.toFixed(1)}
          </span>
          {label && (
            <span
              className={cn(
                "text-muted-foreground uppercase tracking-wider mt-0.5 leading-none",
                sub,
              )}
            >
              {label}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
