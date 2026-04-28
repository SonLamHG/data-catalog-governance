"use client";

import { useEffect, useState } from "react";
import { Languages, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { useI18n, useTranslations, type Locale } from "@/lib/i18n";

const LOCALES: { value: Locale; flag: string }[] = [
  { value: "vi", flag: "🇻🇳" },
  { value: "en", flag: "🇬🇧" },
];

export function LanguageToggle() {
  const { locale, setLocale } = useI18n();
  const t = useTranslations();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const current = mounted ? locale : "vi";

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={t("lang.aria")}
            title={t("lang.aria")}
          />
        }
      >
        <Languages className="size-4" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-44">
        <DropdownMenuGroup>
          <DropdownMenuLabel>{t("lang.label")}</DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        {LOCALES.map((opt) => {
          const active = current === opt.value;
          return (
            <DropdownMenuItem
              key={opt.value}
              onClick={() => setLocale(opt.value)}
              className={cn(active && "text-primary")}
            >
              <span className="mr-2 text-base">{opt.flag}</span>
              <span className="flex-1">{t(`lang.${opt.value}`)}</span>
              {active && <Check className="size-3.5" />}
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
