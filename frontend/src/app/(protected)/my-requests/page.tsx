"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle, Clock, XCircle } from "lucide-react";
import { endpoints, type AccessRequestResponse } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { useAuth } from "@/lib/auth";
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

const STATUS_TABS = ["all", "pending", "approved", "rejected"] as const;
type StatusTab = (typeof STATUS_TABS)[number];

const GOVERNANCE_ROLES = ["admin", "data_steward", "dqo", "auditor"];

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

function UrgencyBadge({ urgency }: { urgency: string }) {
  const colors: Record<string, string> = {
    high: "bg-red-100 text-red-700 border-red-200 dark:bg-red-900/30 dark:text-red-400",
    medium: "bg-amber-100 text-amber-700 border-amber-200 dark:bg-amber-900/30 dark:text-amber-400",
    low: "bg-green-100 text-green-700 border-green-200 dark:bg-green-900/30 dark:text-green-400",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs border font-medium ${colors[urgency] ?? ""}`}>
      {urgency}
    </span>
  );
}

export default function MyRequestsPage() {
  const t = useTranslations();
  const router = useRouter();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const token = useAuth((s) => s.token);
  const [activeTab, setActiveTab] = useState<StatusTab>("all");

  useEffect(() => {
    if (userRoles.length > 0 && userRoles.some((r) => GOVERNANCE_ROLES.includes(r))) {
      router.replace("/requests");
    }
  }, [userRoles, router]);

  const { data: requests = [], isLoading } = useQuery({
    queryKey: ["my-access-requests"],
    queryFn: () => endpoints.accessRequests.my(),
    enabled: !!token,
  });

  const filtered =
    activeTab === "all" ? requests : requests.filter((r) => r.status === activeTab);

  const counts = {
    all: requests.length,
    pending: requests.filter((r) => r.status === "pending").length,
    approved: requests.filter((r) => r.status === "approved").length,
    rejected: requests.filter((r) => r.status === "rejected").length,
  };

  return (
    <div className="flex flex-col h-full">
      <div className="px-6 py-5 border-b border-border bg-card/60">
        <h1 className="text-xl font-semibold">{t("myRequests.title")}</h1>

        {/* Status tabs */}
        <div className="flex gap-1 mt-4">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-3 py-1.5 rounded-md text-sm transition-colors ${
                activeTab === tab
                  ? "bg-primary text-primary-foreground font-medium"
                  : "text-muted-foreground hover:bg-muted"
              }`}
            >
              {tab === "all" ? t("myRequests.tab.all") : t(`requests.filter.${tab}` as `requests.filter.${Exclude<StatusTab, "all">}`)}
              {counts[tab] > 0 && (
                <span className={`ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full ${
                  activeTab === tab ? "bg-primary-foreground/20 text-primary-foreground" : "bg-muted-foreground/20 text-muted-foreground"
                }`}>
                  {counts[tab]}
                </span>
              )}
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
        ) : filtered.length === 0 ? (
          <EmptyState
            title={t("myRequests.empty.title")}
            description={activeTab === "all" ? t("myRequests.empty.desc") : ""}
          />
        ) : (
          <div className="rounded-lg border border-border overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("myRequests.table.dataset")}</TableHead>
                  <TableHead>{t("myRequests.table.status")}</TableHead>
                  <TableHead>{t("myRequests.table.urgency")}</TableHead>
                  <TableHead>{t("myRequests.table.submitted")}</TableHead>
                  <TableHead>{t("myRequests.table.resolved")}</TableHead>
                  <TableHead>{t("myRequests.table.note")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((req: AccessRequestResponse) => (
                  <TableRow key={req.id}>
                    <TableCell className="font-medium">
                      <a
                        href={`/catalog/${req.dataset_id}`}
                        className="hover:text-primary text-sm"
                      >
                        {req.dataset_name ?? `Dataset #${req.dataset_id}`}
                      </a>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={req.status} />
                    </TableCell>
                    <TableCell>
                      <UrgencyBadge urgency={req.urgency} />
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {new Date(req.created_at).toLocaleDateString()}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {req.resolved_at
                        ? new Date(req.resolved_at).toLocaleDateString()
                        : "—"}
                    </TableCell>
                    <TableCell className="max-w-[200px]">
                      {req.note ? (
                        <p className="text-xs text-muted-foreground italic line-clamp-2">
                          {req.note}
                        </p>
                      ) : (
                        <span className="text-muted-foreground/50">—</span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  );
}
