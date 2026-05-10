import type { ReactNode } from "react";
import { Sidebar } from "@/components/app/sidebar";
import { UserMenu } from "@/components/app/user-menu";
import { ThemeToggle } from "@/components/app/theme-toggle";
import { LanguageToggle } from "@/components/app/language-toggle";
import { AuthGuard } from "@/components/app/auth-guard";
import { NotificationBell } from "@/components/app/notification-bell";

export default function ProtectedLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <div className="flex flex-1 min-h-screen bg-app-bg">
        <Sidebar />
        <div className="flex-1 flex flex-col min-w-0">
          <header className="h-14 border-b border-border bg-card/60 backdrop-blur supports-[backdrop-filter]:bg-card/50 flex items-center justify-between px-6 shrink-0 sticky top-0 z-30">
            <div className="text-sm text-muted-foreground">
              Data Catalog &amp; Governance
            </div>
            <div className="flex items-center gap-2">
              <LanguageToggle />
              <ThemeToggle />
              <NotificationBell />
              <UserMenu />
            </div>
          </header>
          <main className="flex-1 min-w-0">{children}</main>
        </div>
      </div>
    </AuthGuard>
  );
}
