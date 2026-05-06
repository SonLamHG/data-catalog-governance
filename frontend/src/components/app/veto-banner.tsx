"use client";

import { useMemo } from "react";
import { AlertOctagon, FileSignature, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
    <Card className="border-destructive/30 bg-destructive/5 ring-destructive/20">
      <CardContent className="space-y-3">
        <div className="flex items-start gap-2.5">
          <AlertOctagon
            className="size-5 text-destructive shrink-0 mt-0.5"
            aria-hidden="true"
          />
          <div className="text-sm flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span
                className="inline-flex items-center justify-center min-w-5 h-5 px-1.5 rounded-md bg-destructive text-destructive-foreground text-[11px] font-semibold tabular-nums"
                aria-label={`${vetoCodes.length} veto`}
              >
                {vetoCodes.length}
              </span>
              <span className="font-semibold text-destructive">
                Hard-veto đang chặn
              </span>
            </div>
            <div className="text-xs text-muted-foreground mt-1.5">
              Tier bị ép về 0 dù score có cao. Cần xử lý từng measure dưới đây
              để lift veto.
            </div>
          </div>
        </div>
        <ul className="space-y-2 pl-7">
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
      </CardContent>
    </Card>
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
    <li className="flex items-start gap-3">
      <XCircle
        className="size-4 text-destructive shrink-0 mt-0.5"
        aria-hidden="true"
      />
      <div className="flex-1 min-w-0 space-y-1">
        <MeasureLabel code={code} withCode />
        {reason && (
          <div className="text-xs text-muted-foreground italic pl-2.5 border-l-2 border-destructive/25">
            {reason}
          </div>
        )}
      </div>
      {canWrite && cta === "dpia" && (
        <Button size="sm" onClick={onOpenDpia} className="shrink-0">
          <FileSignature className="size-3.5 mr-1.5" aria-hidden="true" />
          DPIA
        </Button>
      )}
    </li>
  );
}
