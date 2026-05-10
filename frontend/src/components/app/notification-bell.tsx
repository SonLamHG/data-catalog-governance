"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Bell, CheckCircle, Clock, XCircle } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import { endpoints, type AccessRequestResponse } from "@/lib/endpoints";

const LAST_SEEN_KEY = "notif_last_seen";

function timeAgo(dateStr: string, t: ReturnType<typeof useTranslations>): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const minutes = Math.floor(diff / 60_000);
  if (minutes < 60) return t("notif.timeAgo.minutes").replace("{n}", String(Math.max(1, minutes)));
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return t("notif.timeAgo.hours").replace("{n}", String(hours));
  return t("notif.timeAgo.days").replace("{n}", String(Math.floor(hours / 24)));
}

export function NotificationBell() {
  const t = useTranslations();
  const router = useRouter();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const token = useAuth((s) => s.token);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  const isAdminOrSteward = userRoles.some((r) => ["admin", "data_steward"].includes(r));
  const isViewer = userRoles.includes("viewer");

  const { data: pendingRequests } = useQuery({
    queryKey: ["notif-pending-requests"],
    queryFn: () => endpoints.accessRequests.listAll({ status: "pending", page: 1, page_size: 10 }),
    enabled: !!token && isAdminOrSteward,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });

  const { data: myRequests } = useQuery({
    queryKey: ["notif-my-requests"],
    queryFn: () => endpoints.accessRequests.my(),
    enabled: !!token && isViewer,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });

  const resolvedRequests = (myRequests ?? []).filter(
    (r) => r.status !== "pending" && r.resolved_at != null,
  );

  const lastSeen = typeof window !== "undefined"
    ? Number(localStorage.getItem(LAST_SEEN_KEY) ?? 0)
    : 0;

  const unreadResolved = resolvedRequests.filter(
    (r) => new Date(r.resolved_at!).getTime() > lastSeen,
  );

  const badgeCount = isAdminOrSteward
    ? (pendingRequests?.total ?? 0)
    : unreadResolved.length;

  function handleOpen() {
    setOpen((v) => !v);
    if (!open && isViewer) {
      localStorage.setItem(LAST_SEEN_KEY, String(Date.now()));
    }
  }

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  if (!isAdminOrSteward && !isViewer) return null;

  const adminItems = pendingRequests?.items ?? [];
  const viewerItems = resolvedRequests.slice(0, 10);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={handleOpen}
        aria-label="Notifications"
        className="relative flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        <Bell className="h-4 w-4" />
        {badgeCount > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[9px] font-bold text-white">
            {badgeCount > 99 ? "99+" : badgeCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-10 z-50 w-80 rounded-xl border border-border bg-popover shadow-lg">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <span className="text-sm font-semibold">{t("notif.title")}</span>
            {isAdminOrSteward && (
              <button
                onClick={() => { setOpen(false); router.push("/requests"); }}
                className="text-xs text-primary hover:underline"
              >
                {t("notif.viewAll")}
              </button>
            )}
          </div>

          {/* Items */}
          <div className="max-h-80 overflow-y-auto divide-y divide-border">
            {isAdminOrSteward && adminItems.length === 0 && (
              <p className="px-4 py-6 text-center text-sm text-muted-foreground">{t("notif.empty")}</p>
            )}
            {isAdminOrSteward && adminItems.map((req: AccessRequestResponse) => (
              <button
                key={req.id}
                className="w-full text-left px-4 py-3 hover:bg-muted/50 transition-colors"
                onClick={() => { setOpen(false); router.push("/requests"); }}
              >
                <div className="flex items-start gap-2">
                  <Clock className="h-3.5 w-3.5 mt-0.5 text-amber-500 shrink-0" />
                  <div className="min-w-0">
                    <p className="text-xs font-medium truncate">
                      {req.requester_name ?? req.requester_email}
                    </p>
                    <p className="text-xs text-muted-foreground truncate">
                      {t("notif.requestedAccess").replace("{dataset}", req.dataset_name ?? `#${req.dataset_id}`)}
                    </p>
                    <p className="text-[10px] text-muted-foreground/70 mt-0.5">
                      {timeAgo(req.created_at, t)}
                    </p>
                  </div>
                </div>
              </button>
            ))}

            {isViewer && viewerItems.length === 0 && (
              <p className="px-4 py-6 text-center text-sm text-muted-foreground">{t("notif.empty")}</p>
            )}
            {isViewer && viewerItems.map((req: AccessRequestResponse) => (
              <button
                key={req.id}
                className="w-full text-left px-4 py-3 hover:bg-muted/50 transition-colors"
                onClick={() => { setOpen(false); router.push(`/catalog/${req.dataset_id}`); }}
              >
                <div className="flex items-start gap-2">
                  {req.status === "approved" ? (
                    <CheckCircle className="h-3.5 w-3.5 mt-0.5 text-emerald-500 shrink-0" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5 mt-0.5 text-red-500 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <p className="text-xs font-medium truncate">
                      {req.dataset_name ?? `Dataset #${req.dataset_id}`}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {req.status === "approved" ? t("notif.approved") : t("notif.rejected")}
                    </p>
                    {req.status === "rejected" && req.note && (
                      <p className="text-[10px] text-muted-foreground/70 truncate italic mt-0.5">
                        {req.note}
                      </p>
                    )}
                    {req.resolved_at && (
                      <p className="text-[10px] text-muted-foreground/70 mt-0.5">
                        {timeAgo(req.resolved_at, t)}
                      </p>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
