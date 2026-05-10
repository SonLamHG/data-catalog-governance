"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, Copy, KeyRound, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { useTranslations, useI18n } from "@/lib/i18n";
import { endpoints } from "@/lib/endpoints";
import { API_BASE_URL, API_PREFIX } from "@/lib/config";
import { GenerateApiKeyDialog } from "@/components/app/generate-api-key-dialog";
import { relativeTime } from "@/lib/format";
import { cn } from "@/lib/utils";

type AuthMode = "token" | "apikey";
type Lang = "curl" | "python" | "js";

function CopyIconButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  async function handleCopy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }
  return (
    <button
      type="button"
      onClick={handleCopy}
      className="shrink-0 p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted/80 transition-colors"
      title="Copy"
    >
      {copied ? (
        <Check className="size-3.5 text-green-500" />
      ) : (
        <Copy className="size-3.5" />
      )}
    </button>
  );
}

function buildSnippet(lang: Lang, url: string, authMode: AuthMode, authValue: string): string {
  const headerKey = authMode === "token" ? "Authorization" : "X-API-Key";
  const headerVal = authMode === "token" ? `Bearer ${authValue}` : authValue;

  if (lang === "curl") {
    return `curl -X GET "${url}" \\
  -H "${headerKey}: ${headerVal}" \\
  -H "Accept: application/json"`;
  }
  if (lang === "python") {
    return `import requests

url = "${url}"
headers = {
    "${headerKey}": "${headerVal}",
    "Accept": "application/json",
}
response = requests.get(url, headers=headers)
data = response.json()`;
  }
  // js
  return `const response = await fetch("${url}", {
  headers: {
    "${headerKey}": "${headerVal}",
    "Accept": "application/json",
  },
});
const data = await response.json();`;
}

export function ApiAccessTab({ datasetId }: { datasetId: number }) {
  const t = useTranslations();
  const locale = useI18n((s) => s.locale);
  const token = useAuth((s) => s.token);
  const [authMode, setAuthMode] = useState<AuthMode>("token");
  const [lang, setLang] = useState<Lang>("curl");
  const [freshKey, setFreshKey] = useState<string | null>(null);

  const { data: keys, refetch: refetchKeys } = useQuery({
    queryKey: ["api-keys"],
    queryFn: () => endpoints.apiKeys.list(),
    enabled: authMode === "apikey",
  });

  const endpointUrl = `${API_BASE_URL}${API_PREFIX}/datasets/${datasetId}`;

  const authValue =
    authMode === "token"
      ? (token ?? "<your-token>")
      : (freshKey ?? "<your-api-key>");

  const snippet = buildSnippet(lang, endpointUrl, authMode, authValue);
  const activeKeys = keys?.filter((k) => k.is_active) ?? [];

  function handleKeyGenerated(key: string) {
    setFreshKey(key);
    refetchKeys();
  }

  const LANGS: { id: Lang; label: string }[] = [
    { id: "curl", label: t("apiInfo.curl") },
    { id: "python", label: t("apiInfo.python") },
    { id: "js", label: t("apiInfo.js") },
  ];

  return (
    <div className="space-y-6 max-w-3xl">
      {/* Auth mode toggle */}
      <div className="flex items-center gap-3">
        <span className="text-sm text-muted-foreground">{t("apiInfo.authMode")}:</span>
        <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5 gap-0.5">
          {(["token", "apikey"] as AuthMode[]).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => setAuthMode(mode)}
              className={cn(
                "px-3 py-1 rounded-md text-sm font-medium transition-colors",
                authMode === mode
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {mode === "token"
                ? t("apiInfo.authMode.token")
                : t("apiInfo.authMode.apiKey")}
            </button>
          ))}
        </div>
      </div>

      {/* Endpoint URL */}
      <div className="space-y-1.5">
        <div className="text-sm font-medium text-foreground">{t("apiInfo.endpoint")}</div>
        <div className="flex items-center gap-1.5 rounded-lg border border-border bg-muted/50 px-3 py-2">
          <span className="text-xs font-mono font-semibold text-primary mr-1">GET</span>
          <code className="flex-1 text-xs font-mono text-muted-foreground break-all">
            {endpointUrl}
          </code>
          <CopyIconButton text={endpointUrl} />
        </div>
      </div>

      {/* Code snippet */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          {/* Language tabs */}
          <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5 gap-0.5">
            {LANGS.map(({ id, label }) => (
              <button
                key={id}
                type="button"
                onClick={() => setLang(id)}
                className={cn(
                  "px-3 py-1 rounded-md text-xs font-medium transition-colors",
                  lang === id
                    ? "bg-background text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {label}
              </button>
            ))}
          </div>
          <CopyIconButton text={snippet} />
        </div>
        <pre className="rounded-lg border border-border bg-muted/50 px-4 py-3.5 text-xs font-mono text-foreground/80 overflow-x-auto whitespace-pre leading-relaxed">
          {snippet}
        </pre>
      </div>

      {/* Auth credentials section */}
      <div className="space-y-3 border-t border-border pt-5">
        <div className="text-sm font-medium text-foreground">
          {authMode === "token" ? t("apiInfo.tokenLabel") : t("apiInfo.apiKeyLabel")}
        </div>

        {authMode === "token" ? (
          <>
            <div className="flex items-center gap-1.5 rounded-lg border border-border bg-muted/50 px-3 py-2">
              <code className="flex-1 text-xs font-mono text-muted-foreground break-all">
                {token ?? "<your-token>"}
              </code>
              <CopyIconButton text={token ?? ""} />
            </div>
            <p className="text-xs text-muted-foreground">{t("apiInfo.tokenHint")}</p>
          </>
        ) : (
          <div className="space-y-3">
            {/* Existing active keys list */}
            {activeKeys.length > 0 && (
              <div className="rounded-lg border border-border divide-y divide-border overflow-hidden">
                {activeKeys.map((k) => (
                  <div
                    key={k.id}
                    className="flex items-center gap-3 px-3 py-2.5 bg-card"
                  >
                    <KeyRound className="size-3.5 text-muted-foreground shrink-0" />
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-medium truncate">{k.name}</div>
                      <div className="text-xs text-muted-foreground font-mono">
                        ak_{k.prefix}…
                      </div>
                    </div>
                    <div className="text-xs text-muted-foreground shrink-0">
                      {k.last_used_at
                        ? relativeTime(k.last_used_at, locale)
                        : t("apiKey.neverUsed")}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Fresh key — shown once right after generation */}
            {freshKey && (
              <div className="space-y-1.5">
                <div className="flex items-start gap-2 rounded-md border border-amber-500/30 bg-amber-50 dark:bg-amber-950/20 px-3 py-2 text-xs text-amber-700 dark:text-amber-400">
                  <TriangleAlert className="size-3.5 mt-0.5 shrink-0" />
                  <span>{t("apiInfo.freshKeyHint")}</span>
                </div>
                <div className="flex items-center gap-1.5 rounded-lg border border-border bg-muted/50 px-3 py-2">
                  <code className="flex-1 text-xs font-mono break-all">{freshKey}</code>
                  <CopyIconButton text={freshKey} />
                </div>
              </div>
            )}

            {/* Generate new key */}
            <GenerateApiKeyDialog
              trigger={
                <Button variant="outline" size="sm" className="gap-1.5 w-full justify-center">
                  <KeyRound className="size-3.5" />
                  {t("apiKey.generate")}
                </Button>
              }
              onCreated={handleKeyGenerated}
            />
          </div>
        )}
      </div>
    </div>
  );
}
