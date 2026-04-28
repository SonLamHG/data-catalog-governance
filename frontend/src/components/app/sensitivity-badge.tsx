"use client";

import { cn } from "@/lib/utils";
import { SENSITIVITY_COLOR, getSensitivityLabel } from "@/lib/format";
import { useTranslations } from "@/lib/i18n";

export function SensitivityBadge({
  value,
}: {
  value: string | null | undefined;
}) {
  const t = useTranslations();

  if (!value) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded-md text-xs border bg-muted text-muted-foreground border-border">
        {t("sensitivity.unclassified")}
      </span>
    );
  }
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded-md text-xs border font-medium",
        SENSITIVITY_COLOR[value] ??
          "bg-muted text-muted-foreground border-border",
      )}
    >
      {getSensitivityLabel(value, t)}
    </span>
  );
}
