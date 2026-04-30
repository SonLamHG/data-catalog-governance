"use client";

import { useState } from "react";
import { ChevronDown, Database, FileText, Shield, Lock, Cpu } from "lucide-react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { TierBadge } from "@/components/app/tier-badge";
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
            <span className="text-xs text-muted-foreground tabular-nums">
              {Number(summary.score).toFixed(1)}
            </span>
            <TierBadge tier={summary.tier} size="sm" showLabel={false} />
          </div>
        </div>
      </CardHeader>
      <CardContent>
        {measures.length === 0 ? (
          <div className="text-xs text-muted-foreground py-2">
            Chưa có measure nào hoạt động cho pillar này.
          </div>
        ) : (
          <ul className="space-y-1">
            {measures.map((m) => (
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
  const reason = (measure.raw_value as Record<string, unknown> | null)?.reason as
    | string
    | undefined;

  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center gap-2 px-2 py-1.5 rounded-md hover:bg-muted/40 transition-colors text-left group"
      >
        <ChevronDown
          className={cn(
            "size-3.5 text-muted-foreground shrink-0 transition-transform",
            open && "rotate-180",
          )}
        />
        <span className="flex-1 text-xs font-mono truncate">{measure.measure_code}</span>
        <span className="text-[11px] text-muted-foreground tabular-nums w-12 text-right">
          {Number(measure.score).toFixed(0)}
        </span>
        <TierBadge tier={measure.tier} size="sm" showLabel={false} />
      </button>
      {open && (
        <div className="ml-6 mt-1 mb-2 px-2 py-2 rounded-md bg-muted/30 text-[11px] text-muted-foreground space-y-1.5">
          {reason && (
            <div>
              <span className="font-medium text-foreground/80">Reason:</span> {reason}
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
