"use client";

import { ChevronDown, KeyRound, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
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
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";

export function UserMenu() {
  const { user, clear } = useAuth();
  const router = useRouter();
  const t = useTranslations();

  if (!user) return null;

  const initials = (user.full_name || user.email)
    .split(" ")
    .map((s) => s[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button variant="outline" className="gap-2 font-normal" size="sm" />
        }
      >
        <span className="size-6 rounded-full bg-gradient-to-br from-primary to-[oklch(0.4_0.22_280)] text-primary-foreground flex items-center justify-center text-[10px] font-semibold shadow-sm ring-1 ring-inset ring-white/10">
          {initials}
        </span>
        <span className="hidden sm:inline">{user.full_name}</span>
        <ChevronDown className="size-3 text-muted-foreground transition-transform group-aria-expanded/button:rotate-180" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuGroup>
          <DropdownMenuLabel>
            <div className="font-medium truncate">{user.full_name}</div>
            <div className="text-xs text-muted-foreground truncate">
              {user.email}
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {user.roles.map((r) => (
                <Badge key={r} variant="secondary" className="text-[10px]">
                  {r}
                </Badge>
              ))}
            </div>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => router.push("/api-keys")}>
          <KeyRound className="size-4 mr-2" />
          {t("user.apiKeys")}
        </DropdownMenuItem>
        <DropdownMenuItem
          variant="destructive"
          onClick={() => {
            clear();
            router.push("/login");
          }}
        >
          <LogOut className="size-4 mr-2" />
          {t("user.logout")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
