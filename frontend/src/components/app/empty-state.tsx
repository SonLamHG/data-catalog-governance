import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

type EmptyStateProps = {
  icon?: LucideIcon;
  title: string;
  description?: string;
  action?: React.ReactNode;
  size?: "sm" | "default";
  className?: string;
};

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  size = "default",
  className,
}: EmptyStateProps) {
  const compact = size === "sm";
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center text-center",
        compact ? "py-8 px-4 gap-2" : "py-14 px-6 gap-3",
        className,
      )}
    >
      {Icon && (
        <div
          aria-hidden
          className={cn(
            "relative grid place-items-center rounded-full",
            "bg-gradient-to-br from-muted to-muted/40 text-muted-foreground",
            "ring-1 ring-foreground/5",
            compact ? "size-10 mb-1" : "size-14 mb-2",
            "before:absolute before:inset-0 before:rounded-full before:bg-[radial-gradient(120%_80%_at_30%_0%,oklch(var(--primary)/0.18),transparent_60%)]",
          )}
        >
          <Icon className={cn("relative", compact ? "size-5" : "size-6")} />
        </div>
      )}
      <div
        className={cn(
          "font-medium text-foreground",
          compact ? "text-sm" : "text-base",
        )}
      >
        {title}
      </div>
      {description && (
        <div
          className={cn(
            "text-muted-foreground max-w-sm leading-relaxed",
            compact ? "text-xs" : "text-sm",
          )}
        >
          {description}
        </div>
      )}
      {action && <div className={compact ? "mt-1" : "mt-2"}>{action}</div>}
    </div>
  );
}
