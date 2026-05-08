"use client";

import { CheckCircle2, Clock, ShieldOff, XCircle, HelpCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useTranslations } from "@/lib/i18n";
import type { HealthStatus } from "@/lib/endpoints";
import { cn } from "@/lib/utils";

const STYLES: Record<HealthStatus, { cls: string; Icon: typeof CheckCircle2 }> = {
  ok: {
    cls: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Icon: CheckCircle2,
  },
  failed: {
    cls: "border-red-200 bg-red-50 text-red-700",
    Icon: XCircle,
  },
  unauthorized: {
    cls: "border-amber-200 bg-amber-50 text-amber-700",
    Icon: ShieldOff,
  },
  timeout: {
    cls: "border-amber-200 bg-amber-50 text-amber-700",
    Icon: Clock,
  },
};

export function ConnectionHealthBadge({
  status,
  className,
}: {
  status: HealthStatus | null;
  className?: string;
}) {
  const t = useTranslations();

  if (status === null) {
    return (
      <Badge
        variant="outline"
        className={cn(
          "border-border bg-muted/50 text-muted-foreground font-medium",
          className,
        )}
      >
        <HelpCircle className="size-3.5 mr-1" />
        {t("connections.health.never")}
      </Badge>
    );
  }

  const { cls, Icon } = STYLES[status];
  const labelKey = `connections.health.${status}` as const;
  return (
    <Badge variant="outline" className={cn("font-medium", cls, className)}>
      <Icon className="size-3.5 mr-1" />
      {t(labelKey)}
    </Badge>
  );
}
