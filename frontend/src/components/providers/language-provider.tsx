"use client";

import { useEffect, type ReactNode } from "react";
import { useI18n } from "@/lib/i18n";

export function LanguageProvider({ children }: { children: ReactNode }) {
  const locale = useI18n((s) => s.locale);

  useEffect(() => {
    document.documentElement.setAttribute("lang", locale);
  }, [locale]);

  return <>{children}</>;
}
