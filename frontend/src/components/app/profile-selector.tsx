"use client";

import { ChevronsUpDown, Check } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ReadinessV2Profile } from "@/lib/endpoints";

type ProfileSelectorProps = {
  profiles: ReadinessV2Profile[];
  value: string;
  onChange: (code: string) => void;
  disabled?: boolean;
};

export function ProfileSelector({
  profiles,
  value,
  onChange,
  disabled,
}: ProfileSelectorProps) {
  const current = profiles.find((p) => p.code === value);
  const label = current?.name ?? value;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="outline"
            size="sm"
            disabled={disabled}
            className="gap-2 min-w-44 justify-between font-normal"
          />
        }
      >
        <div className="flex flex-col items-start min-w-0">
          <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
            Profile
          </span>
          <span className="text-sm truncate">{label}</span>
        </div>
        <ChevronsUpDown className="size-3.5 text-muted-foreground shrink-0" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-72">
        <DropdownMenuGroup>
          <DropdownMenuLabel>Use-case profile</DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        {profiles.map((p) => {
          const active = p.code === value;
          return (
            <DropdownMenuItem
              key={p.code}
              onClick={() => onChange(p.code)}
              className={cn("flex-col items-start gap-0.5 py-2", active && "bg-primary/5")}
            >
              <div className="flex items-center gap-2 w-full">
                <span className={cn("font-medium text-sm", active && "text-primary")}>
                  {p.name}
                </span>
                {p.is_default && (
                  <span className="text-[9px] uppercase tracking-wider text-muted-foreground">
                    default
                  </span>
                )}
                {active && <Check className="size-3.5 ml-auto text-primary" />}
              </div>
              {p.description && (
                <p className="text-[11px] text-muted-foreground leading-tight">
                  {p.description}
                </p>
              )}
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
