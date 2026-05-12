"use client";

/**
 * Hook for the async readiness-assess flow (Phase 3 Connector roadmap).
 *
 * 1. POST /readiness/datasets/{id}/assess/async → returns 202 + job_id
 * 2. Poll GET /scan-jobs/{job_id} every 1.5s until status is terminal
 * 3. Bubble up `phase` (idle | queued | running | completed | failed) so the
 *    button can render the right label and the toast can fire once
 *
 * In dev (`CELERY_TASK_ALWAYS_EAGER=True`), the task runs inline before the
 * 202 returns. The poll then sees `completed` immediately — UX still works,
 * just instant.
 *
 * `phase` is derived (not stored) so we don't fall into setState-in-render
 * pitfalls. Terminal-state callbacks fire once via a ref-tracked latch.
 */
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { endpoints } from "@/lib/endpoints";
import type { ScanJobStatus } from "@/lib/endpoints";

export type AssessPhase = "idle" | "pending" | "running" | "completed" | "failed";

const POLL_MS = 1500;

type Callbacks = {
  onCompleted?: (final: ScanJobStatus) => void;
  onFailed?: (final: ScanJobStatus) => void;
};

export function useAsyncAssess(datasetId: number, opts: Callbacks = {}) {
  const qc = useQueryClient();
  const [jobId, setJobId] = useState<number | null>(null);
  const lastFiredPhase = useRef<AssessPhase>("idle");

  const enqueueMutation = useMutation({
    mutationFn: (profileCode?: string) =>
      endpoints.readinessV2.assessAsync(datasetId, profileCode),
    onSuccess: (resp) => {
      setJobId(resp.job_id);
    },
  });

  const statusQuery = useQuery({
    queryKey: ["scan-job", jobId],
    queryFn: () => endpoints.scanJobs.get(jobId!),
    enabled: jobId !== null,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return POLL_MS;
      return data.status === "completed" || data.status === "failed"
        ? false
        : POLL_MS;
    },
    refetchIntervalInBackground: false,
  });

  // Derive phase from server state — no local copy to drift.
  let phase: AssessPhase;
  if (statusQuery.data) {
    phase = statusQuery.data.status;
  } else if (enqueueMutation.isError) {
    phase = "failed";
  } else if (enqueueMutation.isPending || (jobId !== null && !statusQuery.data)) {
    phase = "pending";
  } else {
    phase = "idle";
  }

  // Fire terminal callbacks exactly once per job. Effect-side (refs / side
  // effects belong outside render). Latch via ref so re-renders after the
  // first firing don't re-fire.
  useEffect(() => {
    const data = statusQuery.data;
    if (!data) return;
    if (data.status !== "completed" && data.status !== "failed") return;
    if (lastFiredPhase.current === data.status) return;
    lastFiredPhase.current = data.status;
    if (data.status === "completed") {
      opts.onCompleted?.(data);
      qc.invalidateQueries({ queryKey: ["readiness-v2"] });
      qc.invalidateQueries({ queryKey: ["dataset", datasetId] });
    } else {
      opts.onFailed?.(data);
    }
    // We intentionally don't re-run when callbacks change — they're
    // effectively stable per-component instance and re-running would re-fire
    // toasts. The latch above prevents re-firing on phase identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusQuery.data, datasetId, qc]);

  function trigger(profileCode?: string) {
    if (phase === "pending" || phase === "running") return;
    lastFiredPhase.current = "idle";
    setJobId(null);
    enqueueMutation.mutate(profileCode);
  }

  function reset() {
    setJobId(null);
    lastFiredPhase.current = "idle";
  }

  const isPending = phase === "pending" || phase === "running";

  return {
    trigger,
    reset,
    phase,
    isPending,
    job: statusQuery.data ?? null,
    error: enqueueMutation.error,
  };
}
