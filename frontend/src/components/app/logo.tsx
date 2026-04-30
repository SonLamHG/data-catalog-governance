import { cn } from "@/lib/utils";

type LogoProps = {
  size?: "sm" | "md" | "lg";
  className?: string;
  showWordmark?: boolean;
};

const SIZE_CLASS = {
  sm: "size-7 text-[10px]",
  md: "size-9 text-xs",
  lg: "size-12 text-sm",
};

export function Logo({ size = "md", className, showWordmark = false }: LogoProps) {
  const cls = SIZE_CLASS[size];
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <div
        aria-hidden
        className={cn(
          "relative grid place-items-center rounded-lg font-mono font-bold tracking-tighter",
          "bg-gradient-to-br from-primary to-[oklch(0.4_0.22_280)] text-primary-foreground",
          "ring-1 ring-inset ring-white/15 shadow-sm",
          "before:absolute before:inset-0 before:rounded-lg before:bg-[radial-gradient(120%_80%_at_30%_0%,rgba(255,255,255,0.25),transparent_55%)]",
          cls,
        )}
      >
        <span className="relative leading-none">20K</span>
      </div>
      {showWordmark && (
        <div className="leading-tight">
          <div className="font-semibold text-sm text-foreground">
            AI20K Catalog
          </div>
          <div className="text-[10px] text-muted-foreground uppercase tracking-[0.18em]">
            Governance
          </div>
        </div>
      )}
    </div>
  );
}
