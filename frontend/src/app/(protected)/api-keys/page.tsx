"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { AlertTriangle, KeyRound, MoreHorizontal, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { endpoints, type ApiKeyItem } from "@/lib/endpoints";
import { GenerateApiKeyDialog } from "@/components/app/generate-api-key-dialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useTranslations } from "@/lib/i18n";

function ExpiryCell({ expiresAt, t }: { expiresAt: string | null; t: ReturnType<typeof useTranslations> }) {
  if (!expiresAt) {
    return <span className="text-sm text-muted-foreground">{t("apiKey.expires.never.label")}</span>;
  }
  const now = new Date();
  const exp = new Date(expiresAt);
  const daysLeft = Math.ceil((exp.getTime() - now.getTime()) / 86_400_000);

  if (daysLeft <= 0) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-red-600 dark:text-red-400">
        <AlertTriangle className="size-3" />
        {t("apiKey.expires.expired")}
      </span>
    );
  }
  if (daysLeft <= 7) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-600 dark:text-amber-400">
        <AlertTriangle className="size-3" />
        {t("apiKey.expires.soon").replace("{n}", String(daysLeft))}
      </span>
    );
  }
  return (
    <span className="text-sm text-muted-foreground">
      {formatDistanceToNow(exp, { addSuffix: true })}
    </span>
  );
}

function KeyRow({
  apiKey,
  onAction,
}: {
  apiKey: ApiKeyItem;
  onAction: (id: number) => void;
}) {
  const t = useTranslations();

  const lastUsed = apiKey.last_used_at
    ? formatDistanceToNow(new Date(apiKey.last_used_at), { addSuffix: true })
    : t("apiKey.neverUsed");

  return (
    <TableRow className={!apiKey.is_active ? "opacity-50" : undefined}>
      <TableCell className="font-medium">
        <div className="flex items-center gap-2">
          <KeyRound className="size-3.5 text-muted-foreground shrink-0" />
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              {apiKey.name}
              {!apiKey.is_active && (
                <Badge variant="secondary" className="text-[10px]">revoked</Badge>
              )}
            </div>
            {apiKey.description && (
              <p className="text-xs text-muted-foreground truncate max-w-[200px]">{apiKey.description}</p>
            )}
          </div>
        </div>
      </TableCell>
      <TableCell className="font-mono text-xs text-muted-foreground">
        ak_{apiKey.prefix}…
      </TableCell>
      <TableCell className="text-sm text-muted-foreground">
        {formatDistanceToNow(new Date(apiKey.created_at), { addSuffix: true })}
      </TableCell>
      <TableCell>
        <ExpiryCell expiresAt={apiKey.expires_at} t={t} />
      </TableCell>
      <TableCell className="text-sm text-muted-foreground">{lastUsed}</TableCell>
      <TableCell>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button variant="ghost" size="icon" className="size-7">
                <MoreHorizontal className="size-3.5" />
              </Button>
            }
          />
          <DropdownMenuContent align="end">
            <DropdownMenuItem
              variant="destructive"
              onClick={() => onAction(apiKey.id)}
            >
              <Trash2 className="size-3.5 mr-2" />
              {apiKey.is_active ? t("apiKey.revoke") : t("apiKey.deleteKey")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </TableCell>
    </TableRow>
  );
}

export default function ApiKeysPage() {
  const t = useTranslations();
  const queryClient = useQueryClient();
  const [showRevoked, setShowRevoked] = useState(false);

  const { data: keys = [], isLoading } = useQuery({
    queryKey: ["api-keys"],
    queryFn: endpoints.apiKeys.list,
  });

  const actionMutation = useMutation({
    mutationFn: (id: number) => endpoints.apiKeys.revoke(id),
    onSuccess: (_, id) => {
      const key = keys.find((k) => k.id === id);
      toast.success(key?.is_active ? t("apiKey.revoked") : t("apiKey.revoked"));
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
  });

  const activeKeys = keys.filter((k) => k.is_active);
  const revokedKeys = keys.filter((k) => !k.is_active);
  const displayed = showRevoked ? keys : activeKeys;

  return (
    <div className="max-w-4xl mx-auto px-6 py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">{t("apiKey.pageTitle")}</h1>
        </div>
        <div className="flex items-center gap-2">
          {revokedKeys.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              className="text-muted-foreground text-xs"
              onClick={() => setShowRevoked((v) => !v)}
            >
              {showRevoked
                ? t("apiKey.hideRevoked")
                : t("apiKey.showRevoked").replace("{n}", String(revokedKeys.length))}
            </Button>
          )}
          <GenerateApiKeyDialog
            trigger={
              <Button className="gap-2">
                <KeyRound className="size-4" />
                {t("apiKey.generate")}
              </Button>
            }
            onCreated={() => {
              queryClient.invalidateQueries({ queryKey: ["api-keys"] });
              toast.success(t("apiKey.created"));
            }}
          />
        </div>
      </div>

      {isLoading ? (
        <div className="text-sm text-muted-foreground">Loading…</div>
      ) : displayed.length === 0 ? (
        <div className="rounded-lg border border-dashed p-12 text-center text-muted-foreground text-sm">
          {t("apiKey.noKeys")}
        </div>
      ) : (
        <div className="rounded-lg border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Prefix</TableHead>
                <TableHead>Created</TableHead>
                <TableHead>{t("apiKey.expires")}</TableHead>
                <TableHead>{t("apiKey.lastUsed")}</TableHead>
                <TableHead className="w-10" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {displayed.map((key) => (
                <KeyRow
                  key={key.id}
                  apiKey={key}
                  onAction={(id) => actionMutation.mutate(id)}
                />
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
