"use client";

import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";

export type LifecycleStep = {
  key: string;
  label: string;
  icon: LucideIcon;
};

export type LifecycleStepperProps = {
  steps: LifecycleStep[];
  currentIndex: number;
  failedAtIndex?: number;
  onStepClick?: (step: LifecycleStep, index: number) => void;
  disabledIndices?: number[];
  pending?: boolean;
  className?: string;
  ariaLabel?: string;
};

export function LifecycleStepper({
  steps,
  currentIndex,
  failedAtIndex,
  onStepClick,
  disabledIndices,
  pending,
  className,
  ariaLabel = "Lifecycle progress",
}: LifecycleStepperProps) {
  return (
    <ol
      className={cn("flex w-full items-start", className)}
      aria-label={ariaLabel}
    >
      {steps.map((s, i) => {
        const isFailed = failedAtIndex === i;
        const hasFailure = failedAtIndex !== undefined;
        const isComplete = !hasFailure && i < currentIndex;
        const isCurrent = !hasFailure && i === currentIndex;
        const last = i === steps.length - 1;
        const isDisabled = disabledIndices?.includes(i) ?? false;
        const interactive = !!onStepClick && !isDisabled && !pending;
        const Icon = s.icon;

        const ringCls = isFailed
          ? "bg-red-100 text-red-700 ring-red-300 dark:bg-red-500/20 dark:text-red-300 dark:ring-red-500/40"
          : isCurrent
            ? "bg-primary text-primary-foreground ring-primary shadow-sm"
            : isComplete
              ? "bg-emerald-100 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-300 dark:ring-emerald-500/40"
              : "bg-muted text-muted-foreground ring-border";

        const labelCls = isCurrent
          ? "text-foreground"
          : isComplete
            ? "text-emerald-600 dark:text-emerald-400"
            : isFailed
              ? "text-red-600 dark:text-red-400"
              : "text-muted-foreground";

        const stepInner = (
          <span
            className={cn(
              "size-9 rounded-full grid place-items-center ring-2 transition-all shrink-0",
              ringCls,
              // Hover affordance for the clickable "next allowable" step.
              // Only applies when wrapped in a `group` button (interactive),
              // and never on current/complete/failed/disabled states.
              !isCurrent &&
                !isComplete &&
                !isFailed &&
                !isDisabled &&
                "group-hover:ring-primary group-hover:bg-primary/10 group-hover:text-primary group-hover:scale-110",
            )}
          >
            <Icon className="size-4" />
          </span>
        );

        return (
          <li
            key={s.key}
            className={cn("flex items-start min-w-0", last ? "shrink-0" : "flex-1")}
          >
            <div className="flex flex-col items-center gap-1.5 shrink-0 px-1">
              {interactive ? (
                <button
                  type="button"
                  onClick={() => onStepClick(s, i)}
                  disabled={isDisabled || pending}
                  aria-current={isCurrent ? "step" : undefined}
                  aria-label={s.label}
                  className={cn(
                    "group rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring transition-opacity",
                    isDisabled && "opacity-40 cursor-not-allowed",
                  )}
                >
                  {stepInner}
                </button>
              ) : (
                <div aria-current={isCurrent ? "step" : undefined}>
                  {stepInner}
                </div>
              )}
              <span
                className={cn(
                  "text-[10px] font-medium uppercase tracking-wider whitespace-nowrap",
                  labelCls,
                )}
              >
                {s.label}
              </span>
            </div>
            {!last && (
              <span
                aria-hidden="true"
                className={cn(
                  "h-0.5 flex-1 mt-[18px] mx-1.5 transition-colors",
                  isComplete
                    ? "bg-emerald-300 dark:bg-emerald-500/40"
                    : "bg-border",
                )}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}
