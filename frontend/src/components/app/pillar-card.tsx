"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  Cpu,
  Database,
  FileText,
  Lock,
  Shield,
} from "lucide-react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { TierBadge } from "@/components/app/tier-badge";
import { MeasureLabel } from "@/components/app/measure-label";
import { cn } from "@/lib/utils";
import type {
  ReadinessV2MeasureResult,
  ReadinessV2Pillar,
  ReadinessV2PillarScore,
} from "@/lib/endpoints";

const PILLAR_META: Record<
  ReadinessV2Pillar,
  { label: string; sublabel: string; icon: typeof Database }
> = {
  A: { label: "Pillar A", sublabel: "Intrinsic Data Quality", icon: Database },
  B: { label: "Pillar B", sublabel: "Documentation & Findability", icon: FileText },
  C: { label: "Pillar C", sublabel: "Governance & Trust", icon: Shield },
  D: { label: "Pillar D", sublabel: "AI Risk Readiness", icon: Lock },
  E: { label: "Pillar E", sublabel: "ML Operational Fitness", icon: Cpu },
};

export function PillarCard({
  pillar,
  summary,
  measures,
}: {
  pillar: ReadinessV2Pillar;
  summary: ReadinessV2PillarScore;
  measures: ReadinessV2MeasureResult[];
}) {
  const meta = PILLAR_META[pillar];
  const Icon = meta.icon;

  const sorted = useMemo(
    () =>
      [...measures].sort((a, b) => {
        if (a.tier !== b.tier) return a.tier - b.tier;
        return Number(a.score) - Number(b.score);
      }),
    [measures],
  );

  const needAttention = useMemo(
    () => measures.filter((m) => m.tier <= 2).length,
    [measures],
  );

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="size-9 rounded-lg bg-primary/10 text-primary grid place-items-center shrink-0">
              <Icon className="size-4" />
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {meta.label}
              </div>
              <div className="text-sm font-medium truncate">{meta.sublabel}</div>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className="text-lg font-semibold tabular-nums">
              {Number(summary.score).toFixed(1)}
            </span>
            <TierBadge tier={summary.tier} variant="ring" size="sm" />
          </div>
        </div>
        {needAttention > 0 && measures.length > 0 && (
          <div className="mt-2">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium bg-amber-100 text-amber-700 border border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30">
              <AlertTriangle className="size-3 shrink-0" aria-hidden="true" />
              <span>
                {needAttention}/{measures.length} cần chú ý
              </span>
            </span>
          </div>
        )}
      </CardHeader>
      <CardContent>
        {sorted.length === 0 ? (
          <div className="text-xs text-muted-foreground py-2">
            Chưa có measure nào hoạt động cho pillar này.
          </div>
        ) : (
          <ul className="space-y-1">
            {sorted.map((m) => (
              <MeasureRow key={m.id} measure={m} />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function MeasureRow({ measure }: { measure: ReadinessV2MeasureResult }) {
  const [open, setOpen] = useState(false);
  const reason = (measure.raw_value as Record<string, unknown> | null)
    ?.reason as string | undefined;

  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center gap-2 px-2 py-1.5 rounded-md hover:bg-muted/40 transition-colors text-left"
        aria-expanded={open}
      >
        <ChevronDown
          className={cn(
            "size-3.5 text-muted-foreground shrink-0 transition-transform",
            open && "rotate-180",
          )}
          aria-hidden="true"
        />
        <div className="flex-1 min-w-0 overflow-hidden">
          <MeasureLabel code={measure.measure_code} />
        </div>
        <span className="text-[11px] text-muted-foreground tabular-nums w-10 text-right shrink-0">
          {Number(measure.score).toFixed(0)}
        </span>
        <TierBadge tier={measure.tier} variant="ring" size="sm" />
      </button>
      {open && (
        <div className="ml-6 mt-1 mb-2 px-2 py-2 rounded-md bg-muted/30 text-[11px] text-muted-foreground space-y-1.5">
          <div className="font-mono text-[10px] text-muted-foreground/70">
            {measure.measure_code}
          </div>
          {reason && (
            <div>
              <span className="font-medium text-foreground/80">Reason:</span>{" "}
              {reason}
            </div>
          )}
          {measure.method_used && (
            <div>
              <span className="font-medium text-foreground/80">Method:</span>{" "}
              <span className="font-mono">{measure.method_used}</span>
            </div>
          )}
          {measure.raw_value && !reason && (
            <pre className="text-[10px] font-mono bg-card/50 border border-border rounded p-2 max-h-40 overflow-auto">
              {JSON.stringify(measure.raw_value, null, 2)}
            </pre>
          )}
        </div>
      )}
    </li>
  );
}
