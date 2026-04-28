"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";

export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { token } = useAuth();
  const t = useTranslations();
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => { setHydrated(true); }, []);

  useEffect(() => {
    if (hydrated && !token) {
      router.replace("/login");
    }
  }, [hydrated, token, router]);

  if (!hydrated) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-sm text-muted-foreground">{t("auth.loading")}</div>
      </div>
    );
  }

  if (!token) return null;

  return <>{children}</>;
}
