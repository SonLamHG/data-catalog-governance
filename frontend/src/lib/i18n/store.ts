"use client";

import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { vi } from "./locales/vi";
import { en } from "./locales/en";
import type { TranslationKey } from "./locales/vi";

export type Locale = "vi" | "en";

const LOCALES = { vi, en } as const;

type I18nState = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
};

export const useI18n = create<I18nState>()(
  persist(
    (set) => ({
      locale: "vi" as Locale,
      setLocale: (locale) => set({ locale }),
    }),
    {
      name: "ai20k.locale",
      storage: createJSONStorage(() => localStorage),
    },
  ),
);

export function useTranslations() {
  const locale = useI18n((s) => s.locale);
  const dict = LOCALES[locale];

  return function t(
    key: TranslationKey,
    params?: Record<string, string | number>,
  ): string {
    let str = dict[key] as string;
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        str = str.replace(new RegExp(`\\{${k}\\}`, "g"), String(v));
      }
    }
    return str;
  };
}
