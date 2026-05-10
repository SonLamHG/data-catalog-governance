"use client";

import { useState, type ReactElement } from "react";
import { Check, Copy, KeyRound } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import { API_BASE_URL, API_PREFIX } from "@/lib/config";
import { GenerateApiKeyDialog } from "@/components/app/generate-api-key-dialog";

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const t = useTranslations();

  async function handleCopy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <Button variant="outline" size="sm" onClick={handleCopy} className="shrink-0">
      {copied ? (
        <Check className="h-3.5 w-3.5 text-green-500" />
      ) : (
        <Copy className="h-3.5 w-3.5" />
      )}
      <span className="ml-1.5">{copied ? t("apiInfo.copied") : label}</span>
    </Button>
  );
}

export function ApiInfoPanel({
  datasetId,
  trigger,
  apiKey,
  onApiKeyCreated,
}: {
  datasetId: number;
  trigger: ReactElement;
  apiKey?: string | null;
  onApiKeyCreated?: (key: string) => void;
}) {
  const t = useTranslations();
  const token = useAuth((s) => s.token);

  const endpointUrl = `${API_BASE_URL}${API_PREFIX}/datasets/${datasetId}`;

  const authHeader = apiKey
    ? `X-API-Key: ${apiKey}`
    : `Authorization: Bearer ${token ?? "<your-token>"}`;

  const curlSnippet = apiKey
    ? `curl -X GET "${endpointUrl}" \\
  -H "X-API-Key: ${apiKey}" \\
  -H "Accept: application/json"`
    : `curl -X GET "${endpointUrl}" \\
  -H "Authorization: Bearer ${token ?? "<your-token>"}" \\
  -H "Accept: application/json"`;

  const pythonSnippet = apiKey
    ? `import requests

url = "${endpointUrl}"
headers = {
    "X-API-Key": "${apiKey}",
    "Accept": "application/json",
}
response = requests.get(url, headers=headers)
data = response.json()`
    : `import requests

url = "${endpointUrl}"
headers = {
    "Authorization": f"Bearer ${token ?? "<your-token>"}",
    "Accept": "application/json",
}
response = requests.get(url, headers=headers)
data = response.json()`;

  return (
    <Dialog>
      <DialogTrigger render={trigger} />
      <DialogContent className="sm:max-w-2xl max-h-[80vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("apiInfo.title")}</DialogTitle>
        </DialogHeader>

        <div className="space-y-5 py-2">
          {/* API Key banner — only show when no key set */}
          {!apiKey && (
            <div className="flex items-start justify-between gap-3 rounded-md border border-primary/20 bg-primary/5 px-3 py-2.5">
              <div>
                <div className="text-sm font-medium">{t("apiKey.banner.title")}</div>
                <div className="text-xs text-muted-foreground mt-0.5">{t("apiKey.banner.desc")}</div>
              </div>
              <GenerateApiKeyDialog
                trigger={
                  <Button variant="outline" size="sm" className="shrink-0 gap-1.5">
                    <KeyRound className="size-3.5" />
                    {t("apiKey.banner.action")}
                  </Button>
                }
                onCreated={onApiKeyCreated}
              />
            </div>
          )}

          {/* Endpoint URL */}
          <div className="space-y-2">
            <div className="text-sm font-medium">{t("apiInfo.endpoint")}</div>
            <div className="flex items-center gap-2">
              <code className="flex-1 rounded-md bg-muted px-3 py-2 text-xs font-mono text-muted-foreground break-all">
                GET {endpointUrl}
              </code>
              <CopyButton text={endpointUrl} label={t("apiInfo.copyUrl")} />
            </div>
          </div>

          {/* cURL */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-sm font-medium">{t("apiInfo.curl")}</div>
              <CopyButton text={curlSnippet} label={t("apiInfo.copyCurl")} />
            </div>
            <pre className="rounded-md bg-muted px-3 py-3 text-xs font-mono text-muted-foreground overflow-x-auto whitespace-pre-wrap break-all">
              {curlSnippet}
            </pre>
          </div>

          {/* Python */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-sm font-medium">{t("apiInfo.python")}</div>
              <CopyButton text={pythonSnippet} label={t("apiInfo.copyPython")} />
            </div>
            <pre className="rounded-md bg-muted px-3 py-3 text-xs font-mono text-muted-foreground overflow-x-auto whitespace-pre">
              {pythonSnippet}
            </pre>
          </div>

          {/* Auth value */}
          <div className="space-y-2 border-t pt-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-medium">
                  {apiKey ? t("apiInfo.apiKeyLabel") : t("apiInfo.tokenLabel")}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  {apiKey ? t("apiInfo.apiKeyHint") : t("apiInfo.tokenHint")}
                </div>
              </div>
              <CopyButton
                text={apiKey ?? token ?? ""}
                label={apiKey ? t("apiInfo.copyToken") : t("apiInfo.copyToken")}
              />
            </div>
            <code className="block rounded-md bg-muted px-3 py-2 text-xs font-mono text-muted-foreground break-all">
              {authHeader}
            </code>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
