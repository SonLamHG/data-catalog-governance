"use client";

import { LogOut, User as UserIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/lib/auth";

export function UserMenu() {
  const { user, clear } = useAuth();
  const router = useRouter();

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
          <Button
            variant="outline"
            className="gap-2 font-normal"
            size="sm"
          />
        }
      >
        <span className="size-6 rounded-full bg-slate-900 text-white flex items-center justify-center text-[10px] font-semibold">
          {initials}
        </span>
        <span className="hidden sm:inline">{user.full_name}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel>
          <div className="font-medium truncate">{user.full_name}</div>
          <div className="text-xs text-slate-500 truncate">{user.email}</div>
          <div className="mt-2 flex flex-wrap gap-1">
            {user.roles.map((r) => (
              <Badge key={r} variant="secondary" className="text-[10px]">
                {r}
              </Badge>
            ))}
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled>
          <UserIcon className="size-4 mr-2" />
          Hồ sơ
        </DropdownMenuItem>
        <DropdownMenuItem
          onClick={() => {
            clear();
            router.push("/login");
          }}
        >
          <LogOut className="size-4 mr-2" />
          Đăng xuất
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
