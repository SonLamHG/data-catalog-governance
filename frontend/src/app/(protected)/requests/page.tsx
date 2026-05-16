"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle, Clock, Sparkles, XCircle } from "lucide-react";
import { toast } from "sonner";
import {
  endpoints,
  type AccessRecommendation,
  type AccessRequestResponse,
} from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { EmptyState } from "@/components/app/empty-state";

const PAGE_SIZE = 20;

const STATUS_TABS = ["all", "pending", "approved", "rejected"] as const;
type StatusTab = (typeof STATUS_TABS)[number];

function UrgencyBadge({ urgency }: { urgency: string }) {
  const t = useTranslations();
  const colors: Record<string, string> = {
    high: "bg-red-100 text-red-700 border-red-200 dark:bg-red-900/30 dark:text-red-400",
    medium: "bg-amber-100 text-amber-700 border-amber-200 dark:bg-amber-900/30 dark:text-amber-400",
    low: "bg-green-100 text-green-700 border-green-200 dark:bg-green-900/30 dark:text-green-400",
  };
  const labels: Record<string, string> = {
    high: t("requests.urgency.high"),
    medium: t("requests.urgency.medium"),
    low: t("requests.urgency.low"),
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs border font-medium ${colors[urgency] ?? ""}`}>
      {labels[urgency] ?? urgency}
    </span>
  );
}

/** Lazy AI recommendation chip — only fetches when the row is in `pending`
 * tab so we don't fan out N+1 LLM calls on archived requests. Advisory
 * only: never auto-clicks the Approve/Reject buttons; the steward still
 * decides explicitly. */
function AiRecommendationChip({ requestId }: { requestId: number }) {
  const t = useTranslations();
  const { data, isLoading } = useQuery({
    queryKey: ["access-recommendation", requestId],
    queryFn: () => endpoints.accessRequests.aiRecommendation(requestId),
    // Cache 5min — the recommendation rarely flips during a review session
    // and re-fetching on every re-render is wasted LLM cost.
    staleTime: 5 * 60 * 1000,
  });

  if (isLoading) {
    return <Skeleton className="h-6 w-24" />;
  }
  if (!data) return null;

  const rec = data as AccessRecommendation;
  const palette =
    rec.recommendation === "approve"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-900/20 dark:text-emerald-300"
      : rec.recommendation === "reject"
        ? "bg-red-50 text-red-700 border-red-200 dark:bg-red-900/20 dark:text-red-300"
        : "bg-muted text-foreground/80 border-border";
  const pct = Math.round(rec.confidence * 100);
  return (
    <div
      className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-md border text-xs ${palette}`}
      title={`${t("requests.ai.title")} (${rec.source}) — ${rec.reasoning}`}
    >
      <Sparkles className="h-3 w-3 shrink-0" />
      <span className="font-medium">
        {t(`requests.ai.${rec.recommendation}` as `requests.ai.approve`)}
      </span>
      <span className="font-mono text-[10px] opacity-80">{pct}%</span>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const t = useTranslations();
  if (status === "pending") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
        <Clock className="h-3.5 w-3.5" />
        {t("requests.filter.pending")}
      </span>
    );
  }
  if (status === "approved") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400">
        <CheckCircle className="h-3.5 w-3.5" />
        {t("requests.filter.approved")}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400">
      <XCircle className="h-3.5 w-3.5" />
      {t("requests.filter.rejected")}
    </span>
  );
}

export default function RequestsPage() {
  const t = useTranslations();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const qc = useQueryClient();

  const [activeTab, setActiveTab] = useState<StatusTab>("pending");
  const [page, setPage] = useState(1);

  const canManage = userRoles.some((r) => ["admin", "data_steward"].includes(r));

  const { data, isLoading } = useQuery({
    queryKey: ["access-requests-all", activeTab, page],
    queryFn: () =>
      endpoints.accessRequests.listAll({
        status: activeTab === "all" ? undefined : activeTab,
        page,
        page_size: PAGE_SIZE,
      }),
    enabled: canManage,
  });

  const resolveMutation = useMutation({
    mutationFn: ({ id, status, note }: { id: number; status: "approved" | "rejected"; note?: string }) =>
      endpoints.accessRequests.resolve(id, { status, note }),
    onSuccess: (_, { status }) => {
      toast.success(
        status === "approved" ? t("requests.toast.approved") : t("requests.toast.rejected"),
      );
      qc.invalidateQueries({ queryKey: ["access-requests-all"] });
      qc.invalidateQueries({ queryKey: ["access-requests-pending-count"] });
    },
    onError: () => {
      toast.error(t("requests.toast.error"));
    },
  });

  if (!canManage) {
    return (
      <div className="p-6">
        <EmptyState title="Access Denied" description="You do not have permission to view this page." />
      </div>
    );
  }

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1;

  return (
    <div className="flex flex-col h-full">
      <div className="px-6 py-5 border-b border-border bg-card/60">
        <h1 className="text-xl font-semibold">{t("requests.title")}</h1>
        <p className="text-sm text-muted-foreground mt-1">{t("requests.subtitle")}</p>

        {/* Status tabs */}
        <div className="flex gap-1 mt-4">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab}
              onClick={() => { setActiveTab(tab); setPage(1); }}
              className={`px-3 py-1.5 rounded-md text-sm transition-colors ${
                activeTab === tab
                  ? "bg-primary text-primary-foreground font-medium"
                  : "text-muted-foreground hover:bg-muted"
              }`}
            >
              {t(`requests.filter.${tab}` as `requests.filter.${typeof tab}`)}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-auto px-6 py-5">
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-12 rounded-lg" />
            ))}
          </div>
        ) : data?.items.length === 0 ? (
          <EmptyState
            title={t("requests.noRequests")}
            description=""
          />
        ) : (
          <div className="rounded-lg border border-border overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("requests.table.dataset")}</TableHead>
                  <TableHead>{t("requests.table.requester")}</TableHead>
                  <TableHead>{t("requests.table.reason")}</TableHead>
                  <TableHead>{t("requests.table.urgency")}</TableHead>
                  <TableHead>{t("requests.table.status")}</TableHead>
                  {activeTab === "pending" && (
                    <TableHead>{t("requests.table.ai")}</TableHead>
                  )}
                  <TableHead>{t("requests.table.date")}</TableHead>
                  {activeTab === "pending" && (
                    <TableHead className="text-right">{t("requests.table.actions")}</TableHead>
                  )}
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.items.map((req: AccessRequestResponse) => (
                  <TableRow key={req.id}>
                    <TableCell className="font-medium">
                      <a
                        href={`/catalog/${req.dataset_id}`}
                        className="hover:text-primary text-sm"
                      >
                        {req.dataset_name ?? `Dataset #${req.dataset_id}`}
                      </a>
                    </TableCell>
                    <TableCell className="text-sm">
                      <div>{req.requester_name ?? "—"}</div>
                      <div className="text-xs text-muted-foreground">{req.requester_email}</div>
                    </TableCell>
                    <TableCell className="max-w-[200px]">
                      <p className="text-xs text-muted-foreground line-clamp-2">{req.reason}</p>
                    </TableCell>
                    <TableCell>
                      <UrgencyBadge urgency={req.urgency} />
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={req.status} />
                    </TableCell>
                    {activeTab === "pending" && (
                      <TableCell>
                        <AiRecommendationChip requestId={req.id} />
                      </TableCell>
                    )}
                    <TableCell className="text-xs text-muted-foreground">
                      {new Date(req.created_at).toLocaleDateString()}
                    </TableCell>
                    {activeTab === "pending" && (
                      <TableCell className="text-right">
                        <div className="flex gap-1 justify-end">
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-7 text-xs text-emerald-600 border-emerald-200 hover:bg-emerald-50 dark:hover:bg-emerald-900/20"
                            disabled={resolveMutation.isPending}
                            onClick={() =>
                              resolveMutation.mutate({ id: req.id, status: "approved" })
                            }
                          >
                            <CheckCircle className="h-3.5 w-3.5 mr-1" />
                            {t("requests.approve")}
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-7 text-xs text-red-600 border-red-200 hover:bg-red-50 dark:hover:bg-red-900/20"
                            disabled={resolveMutation.isPending}
                            onClick={() =>
                              resolveMutation.mutate({ id: req.id, status: "rejected" })
                            }
                          >
                            <XCircle className="h-3.5 w-3.5 mr-1" />
                            {t("requests.reject")}
                          </Button>
                        </div>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}

        {/* Pagination */}
        {data && totalPages > 1 && (
          <div className="flex items-center justify-between mt-4">
            <span className="text-sm text-muted-foreground">
              {t("requests.pagination.showing")
                .replace("{start}", String((page - 1) * PAGE_SIZE + 1))
                .replace("{end}", String(Math.min(page * PAGE_SIZE, data.total)))
                .replace("{total}", String(data.total))}
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                {t("requests.pagination.prev")}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                {t("requests.pagination.next")}
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
