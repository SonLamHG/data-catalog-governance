"use client";

/**
 * Phase 8 — auto-fire progress indicator.
 *
 * Renders one line per active background job (readiness + classification).
 * Polls /scan-jobs/{id} every 1.5s until terminal. Stops gracefully when:
 *   - jobId is null (auto-fire didn't trigger: gated off, or recent result)
 *   - status is completed/failed
 *
 * Used by the connect wizard result card and the upload-as-dataset result
 * card so the user sees what's happening between "register OK" and "scores
 * appear in catalog".
 */
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { endpoints } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const POLL_MS = 1500;

type Kind = "assess" | "classify";

export function AutoScoreProgress({
  assessJobId,
  classifyJobId,
}: {
  assessJobId: number | null;
  classifyJobId: number | null;
}) {
  if (assessJobId === null && classifyJobId === null) return null;

  return (
    <div className="space-y-1.5 text-sm">
      {assessJobId !== null && (
        <JobLine kind="assess" jobId={assessJobId} />
      )}
      {classifyJobId !== null && (
        <JobLine kind="classify" jobId={classifyJobId} />
      )}
    </div>
  );
}

function JobLine({ kind, jobId }: { kind: Kind; jobId: number }) {
  const t = useTranslations();
  const { data } = useQuery({
    queryKey: ["scan-job", jobId],
    queryFn: () => endpoints.scanJobs.get(jobId),
    refetchInterval: (query) => {
      const d = query.state.data;
      if (!d) return POLL_MS;
      return d.status === "completed" || d.status === "failed"
        ? false
        : POLL_MS;
    },
    refetchIntervalInBackground: false,
  });

  const status = data?.status ?? "pending";
  const Icon =
    status === "completed"
      ? CheckCircle2
      : status === "failed"
        ? XCircle
        : Loader2;
  const colorCls =
    status === "completed"
      ? "text-emerald-600"
      : status === "failed"
        ? "text-red-600"
        : "text-muted-foreground";

  const labelKey =
    kind === "assess" ? "auto_score.assess" : "auto_score.classify";
  const statusKey = `auto_score.status.${status}` as const;

  return (
    <div className="flex items-center gap-2">
      <Icon
        className={cn(
          "size-3.5 shrink-0",
          status === "pending" || status === "running" ? "animate-spin" : "",
          colorCls,
        )}
      />
      <span className="text-foreground/80">{t(labelKey)}</span>
      <span className="text-muted-foreground">·</span>
      <span className={colorCls}>{t(statusKey)}</span>
      {/* Show summary on completion */}
      {data && status === "completed" && kind === "assess" && data.tier !== null && (
        <span className="text-muted-foreground text-xs">
          (tier {data.tier}, {data.score?.toFixed(1)})
        </span>
      )}
    </div>
  );
}
