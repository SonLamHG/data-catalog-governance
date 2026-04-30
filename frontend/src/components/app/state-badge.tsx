import { cn } from "@/lib/utils";
import type { ReadinessV2AssessmentState } from "@/lib/endpoints";

const STATE_META: Record<
  ReadinessV2AssessmentState,
  { label: string; cls: string }
> = {
  draft: { label: "Draft", cls: "bg-muted text-muted-foreground border-border" },
  computed: {
    label: "Computed",
    cls: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30",
  },
  reviewed: {
    label: "Reviewed",
    cls: "bg-violet-50 text-violet-700 border-violet-200 dark:bg-violet-500/15 dark:text-violet-300 dark:border-violet-500/30",
  },
  certified: {
    label: "Certified",
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  rejected: {
    label: "Rejected",
    cls: "bg-red-50 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-300 dark:border-red-500/30",
  },
  in_use: {
    label: "In Use",
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  expired: {
    label: "Expired",
    cls: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  },
  re_certify_required: {
    label: "Re-certify required",
    cls: "bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-500/30",
  },
};

export function StateBadge({
  state,
  className,
}: {
  state: ReadinessV2AssessmentState;
  className?: string;
}) {
  const meta = STATE_META[state] ?? {
    label: state,
    cls: "bg-muted text-muted-foreground border-border",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded-md text-[11px] border font-medium",
        meta.cls,
        className,
      )}
    >
      {meta.label}
    </span>
  );
}
