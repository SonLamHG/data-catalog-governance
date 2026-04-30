"use client";

import { useMemo } from "react";
import { AlertTriangle, FileSignature, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { MeasureLabel } from "@/components/app/measure-label";
import type { ReadinessV2MeasureResult } from "@/lib/endpoints";

type VetoCtaType = "dpia" | "generic";

const VETO_PREFIX_MAP: Array<{ prefix: string; cta: VetoCtaType }> = [
  { prefix: "risk.privacy", cta: "dpia" },
];

function classifyVeto(code: string): VetoCtaType {
  for (const m of VETO_PREFIX_MAP) {
    if (code.startsWith(m.prefix)) return m.cta;
  }
  return "generic";
}

export function VetoBanner({
  vetoCodes,
  measureResults,
  canWrite,
  onOpenDpia,
}: {
  vetoCodes: string[];
  measureResults: ReadinessV2MeasureResult[];
  canWrite: boolean;
  onOpenDpia: () => void;
}) {
  const measureByCode = useMemo(() => {
    const m = new Map<string, ReadinessV2MeasureResult>();
    for (const r of measureResults) m.set(r.measure_code, r);
    return m;
  }, [measureResults]);

  if (vetoCodes.length === 0) return null;

  return (
    <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 space-y-2.5">
      <div className="flex items-start gap-2.5">
        <AlertTriangle
          className="size-4 text-destructive shrink-0 mt-0.5"
          aria-hidden="true"
        />
        <div className="text-sm flex-1 min-w-0">
          <div className="font-medium text-destructive">
            Hard-veto đang chặn ({vetoCodes.length}): tier bị ép về 0 dù score
            có cao
          </div>
          <div className="text-xs text-muted-foreground mt-0.5">
            Cần xử lý từng measure dưới đây để lift veto.
          </div>
        </div>
      </div>
      <ul className="space-y-1.5 ml-6">
        {vetoCodes.map((code) => (
          <VetoRow
            key={code}
            code={code}
            measure={measureByCode.get(code)}
            canWrite={canWrite}
            onOpenDpia={onOpenDpia}
          />
        ))}
      </ul>
    </div>
  );
}

function VetoRow({
  code,
  measure,
  canWrite,
  onOpenDpia,
}: {
  code: string;
  measure: ReadinessV2MeasureResult | undefined;
  canWrite: boolean;
  onOpenDpia: () => void;
}) {
  const cta = classifyVeto(code);
  const reason =
    measure?.raw_value && typeof measure.raw_value === "object"
      ? ((measure.raw_value as Record<string, unknown>).reason as
          | string
          | undefined)
      : undefined;

  return (
    <li className="flex items-start gap-2 text-xs">
      <X
        className="size-3 text-destructive shrink-0 mt-1"
        aria-hidden="true"
      />
      <div className="flex-1 min-w-0">
        <MeasureLabel code={code} withCode />
        {reason && (
          <div className="text-muted-foreground mt-0.5">{reason}</div>
        )}
      </div>
      {canWrite && cta === "dpia" && (
        <Button
          size="xs"
          variant="outline"
          onClick={onOpenDpia}
          className="shrink-0"
        >
          <FileSignature className="size-3 mr-1" aria-hidden="true" />
          DPIA
        </Button>
      )}
    </li>
  );
}
