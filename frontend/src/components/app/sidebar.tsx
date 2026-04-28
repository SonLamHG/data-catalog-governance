"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Database,
  LayoutDashboard,
  ShieldAlert,
  Sparkles,
  Upload,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

type NavItem = {
  href: string;
  label: string;
  icon: typeof Database;
  roles?: string[];
};

const NAV: NavItem[] = [
  {
    href: "/dashboard",
    label: "Dashboard",
    icon: LayoutDashboard,
  },
  {
    href: "/catalog",
    label: "Catalog",
    icon: Database,
  },
  {
    href: "/import",
    label: "Import",
    icon: Upload,
    roles: ["admin", "data_steward"],
  },
  {
    href: "/violations",
    label: "Vi phạm",
    icon: ShieldAlert,
  },
];

export function Sidebar() {
  const pathname = usePathname();
  const userRoles = useAuth((s) => s.user?.roles ?? []);

  return (
    <aside className="w-56 border-r border-slate-200 bg-white flex flex-col shrink-0">
      <div className="px-5 py-5 border-b border-slate-200 flex items-center gap-2">
        <div className="size-8 rounded-md bg-primary text-primary-foreground flex items-center justify-center">
          <Sparkles className="size-4" />
        </div>
        <div className="leading-tight">
          <div className="font-semibold text-sm">AI20K Catalog</div>
          <div className="text-[10px] text-slate-500 uppercase tracking-wider">
            Governance
          </div>
        </div>
      </div>

      <nav className="flex-1 p-3 space-y-1">
        {NAV.map((item) => {
          if (item.roles && !item.roles.some((r) => userRoles.includes(r))) {
            return null;
          }
          const Icon = item.icon;
          const active =
            pathname === item.href || pathname.startsWith(item.href + "/");
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 px-3 py-2 rounded-md text-sm transition",
                active
                  ? "bg-primary text-primary-foreground"
                  : "text-slate-700 hover:bg-accent hover:text-accent-foreground",
              )}
            >
              <Icon className="size-4" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="p-3 border-t border-slate-200 text-[11px] text-slate-500">
        AI20K-153 · v0.1
      </div>
    </aside>
  );
}
