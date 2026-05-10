"use client";

import { useState, type ReactElement } from "react";
import { useMutation } from "@tanstack/react-query";
import { Check, Copy, KeyRound, TriangleAlert } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { endpoints } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";

type Props = {
  trigger: ReactElement;
  onCreated?: (key: string) => void;
};

function CopyOnce({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const t = useTranslations();

  async function handleCopy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 3000);
  }

  return (
    <Button variant="outline" size="sm" onClick={handleCopy} className="shrink-0">
      {copied ? (
        <Check className="size-3.5 text-green-500" />
      ) : (
        <Copy className="size-3.5" />
      )}
      <span className="ml-1.5">{copied ? `${t("apiKey.copy")} ✓` : t("apiKey.copy")}</span>
    </Button>
  );
}

export function GenerateApiKeyDialog({ trigger, onCreated }: Props) {
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [expiresInDays, setExpiresInDays] = useState<string>("never");
  const [createdKey, setCreatedKey] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () =>
      endpoints.apiKeys.create({
        name,
        description: description.trim() || null,
        expires_in_days: expiresInDays === "never" ? null : Number(expiresInDays),
      }),
    onSuccess: (data) => {
      setCreatedKey(data.key);
      onCreated?.(data.key);
    },
  });

  function handleOpenChange(val: boolean) {
    setOpen(val);
    if (!val) {
      setName("");
      setDescription("");
      setExpiresInDays("never");
      setCreatedKey(null);
      mutation.reset();
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger render={trigger} />
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <KeyRound className="size-4" />
            {t("apiKey.generate")}
          </DialogTitle>
        </DialogHeader>

        {createdKey ? (
          <div className="space-y-4 py-2">
            <div className="flex items-start gap-2 rounded-md border border-amber-500/30 bg-amber-50 dark:bg-amber-950/20 px-3 py-2.5 text-sm text-amber-700 dark:text-amber-400">
              <TriangleAlert className="size-4 mt-0.5 shrink-0" />
              <span>{t("apiKey.warning")}</span>
            </div>
            <div className="flex items-center gap-2">
              <code className="flex-1 rounded-md bg-muted px-3 py-2 text-xs font-mono break-all">
                {createdKey}
              </code>
              <CopyOnce text={createdKey} />
            </div>
            <div className="flex justify-end">
              <Button onClick={() => setOpen(false)}>{t("apiKey.done")}</Button>
            </div>
          </div>
        ) : (
          <div className="space-y-4 py-2">
            <div className="space-y-1.5">
              <Label htmlFor="ak-name">{t("apiKey.name")}</Label>
              <Input
                id="ak-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t("apiKey.name.placeholder")}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ak-desc">{t("apiKey.description")}</Label>
              <Textarea
                id="ak-desc"
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder={t("apiKey.description.placeholder")}
                className="resize-none text-sm"
              />
            </div>

            <div className="space-y-1.5">
              <Label>{t("apiKey.expires")}</Label>
              <Select value={expiresInDays} onValueChange={(v) => setExpiresInDays(v ?? "never")}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="30">{t("apiKey.expires.30")}</SelectItem>
                  <SelectItem value="90">{t("apiKey.expires.90")}</SelectItem>
                  <SelectItem value="365">{t("apiKey.expires.365")}</SelectItem>
                  <SelectItem value="never">{t("apiKey.expires.never")}</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {mutation.isError && (
              <p className="text-sm text-destructive">
                {(mutation.error as Error).message}
              </p>
            )}

            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button
                onClick={() => mutation.mutate()}
                disabled={!name.trim() || mutation.isPending}
              >
                {mutation.isPending ? "…" : t("apiKey.generate")}
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
