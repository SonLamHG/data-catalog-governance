import { cn } from "@/lib/utils";
import { SENSITIVITY_COLOR, SENSITIVITY_LABEL_VI } from "@/lib/format";

export function SensitivityBadge({
  value,
}: {
  value: string | null | undefined;
}) {
  if (!value) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs border bg-slate-50 text-slate-500 border-slate-200">
        Chưa phân loại
      </span>
    );
  }
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded text-xs border font-medium",
        SENSITIVITY_COLOR[value] ??
          "bg-slate-100 text-slate-700 border-slate-200",
      )}
    >
      {SENSITIVITY_LABEL_VI[value] ?? value}
    </span>
  );
}
