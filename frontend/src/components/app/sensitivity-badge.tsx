import { cn } from "@/lib/utils";
import { SENSITIVITY_COLOR, SENSITIVITY_LABEL_VI } from "@/lib/format";

export function SensitivityBadge({
  value,
}: {
  value: string | null | undefined;
}) {
  if (!value) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded-md text-xs border bg-muted text-muted-foreground border-border">
        Chưa phân loại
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
      {SENSITIVITY_LABEL_VI[value] ?? value}
    </span>
  );
}
