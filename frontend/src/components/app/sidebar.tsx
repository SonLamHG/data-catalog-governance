"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  ClipboardCheck,
  Database,
  Inbox,
  LayoutDashboard,
  Search,
  Plug,
  ShieldAlert,
  ShieldCheck,
  Upload,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { Logo } from "@/components/app/logo";

type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  roles?: string[];
  badge?: number;
};

type NavSection = {
  title: string;
  items: NavItem[];
};

export function Sidebar() {
  const pathname = usePathname();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const t = useTranslations();

  const SECTIONS: NavSection[] = [
    {
      title: t("nav.section.discover"),
      items: [
        {
          href: "/search",
          label: t("nav.search"),
          icon: Search,
          roles: ["viewer"],
        },
        {
          href: "/my-requests",
          label: t("nav.my_requests"),
          icon: Inbox,
          roles: ["viewer"],
        },
        {
          href: "/dashboard",
          label: t("nav.dashboard"),
          icon: LayoutDashboard,
          roles: ["admin", "data_steward", "dqo", "auditor"],
        },
        {
          href: "/catalog",
          label: t("nav.catalog"),
          icon: Database,
          roles: ["admin", "data_steward", "dqo", "auditor"],
        },
      ],
    },
    {
      title: t("nav.section.governance"),
      items: [
        {
          href: "/violations",
          label: t("nav.violations"),
          icon: ShieldAlert,
          roles: ["admin", "data_steward", "dqo", "auditor"],
        },
        {
          href: "/requests",
          label: t("nav.requests"),
          icon: Inbox,
          roles: ["admin", "data_steward"],
        },
        {
          href: "/reviews/sensitivity",
          label: t("nav.reviews_sensitivity"),
          icon: ClipboardCheck,
          roles: ["admin", "data_steward"],
        },
        {
          href: "/connections",
          label: t("nav.connections"),
          icon: Plug,
          roles: ["admin", "data_steward"],
        },
        {
          href: "/import",
          label: t("nav.import"),
          icon: Upload,
          roles: ["admin", "data_steward"],
        },
        {
          href: "/audit",
          label: t("nav.audit"),
          icon: Activity,
          roles: ["admin", "auditor"],
        },
        {
          href: "/admin/users",
          label: t("nav.users"),
          icon: Users,
          roles: ["admin"],
        },
        {
          href: "/admin/policy-rules",
          label: t("nav.policy_rules"),
          icon: ShieldCheck,
          roles: ["admin", "data_steward"],
        },
      ],
    },
  ];

  return (
    <aside className="w-56 border-r border-sidebar-border bg-sidebar text-sidebar-foreground flex flex-col shrink-0">
      <div className="px-5 py-5 border-b border-sidebar-border">
        <Logo size="md" showWordmark />
      </div>

      <nav className="flex-1 p-3 space-y-5 overflow-y-auto">
        {SECTIONS.map((section) => {
          const visibleItems = section.items.filter(
            (item) =>
              !item.roles || item.roles.some((r) => userRoles.includes(r)),
          );
          if (visibleItems.length === 0) return null;
          return (
            <div key={section.title} className="space-y-0.5">
              <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                {section.title}
              </div>
              {visibleItems.map((item) => {
                const Icon = item.icon;
                const active =
                  pathname === item.href ||
                  pathname.startsWith(item.href + "/");
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "group/nav relative flex items-center gap-2.5 pl-3 pr-3 py-2 rounded-md text-sm transition-all",
                      "before:absolute before:left-0 before:top-1.5 before:bottom-1.5 before:w-[3px] before:rounded-r-full before:bg-primary before:transition-all",
                      active
                        ? "bg-gradient-to-r from-primary/12 via-primary/5 to-transparent text-sidebar-accent-foreground font-medium before:opacity-100 before:shadow-[0_0_8px_rgba(99,102,241,0.5)]"
                        : "text-sidebar-foreground/75 before:opacity-0 hover:bg-sidebar-accent/40 hover:text-sidebar-accent-foreground hover:before:opacity-50",
                    )}
                  >
                    <Icon
                      className={cn(
                        "size-4 transition-colors shrink-0",
                        active
                          ? "text-primary"
                          : "text-muted-foreground/80 group-hover/nav:text-foreground/80",
                      )}
                    />
                    <span className="truncate flex-1">{item.label}</span>
                    {item.badge !== undefined && (
                      <span className="ml-auto flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
                        {item.badge > 99 ? "99+" : item.badge}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>

      <div className="p-3 border-t border-sidebar-border text-[10px] text-muted-foreground tracking-wide">
        AI20K-153 · v0.1
      </div>
    </aside>
  );
}
