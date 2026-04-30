"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, FileSearch } from "lucide-react";
import { endpoints, type AuditLogEntry, type AuditQuery } from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/app/empty-state";

const PAGE_SIZE = 50;

export default function AuditLogPage() {
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canView = userRoles.some((r) => ["admin", "auditor"].includes(r));

  const [filters, setFilters] = useState<AuditQuery>({
    page: 1,
    page_size: PAGE_SIZE,
  });

  const actionsQuery = useQuery({
    queryKey: ["audit", "actions"],
    queryFn: () => endpoints.audit.actions(),
    enabled: canView,
    staleTime: 5 * 60_000,
  });

  const typesQuery = useQuery({
    queryKey: ["audit", "entity-types"],
    queryFn: () => endpoints.audit.entityTypes(),
    enabled: canView,
    staleTime: 5 * 60_000,
  });

  const logsQuery = useQuery({
    queryKey: ["audit", "logs", filters],
    queryFn: () => endpoints.audit.list(filters),
    enabled: canView,
    placeholderData: (prev) => prev,
  });

  if (!canView) {
    return (
      <div className="p-6 max-w-2xl">
        <Card>
          <CardContent className="p-6 text-sm text-foreground/80">
            Bạn không có quyền truy cập audit log. Chức năng này dành cho admin
            và auditor.
          </CardContent>
        </Card>
      </div>
    );
  }

  const data = logsQuery.data;
  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = data?.total_pages ?? 1;

  function updateFilter(patch: Partial<AuditQuery>) {
    setFilters((prev) => ({ ...prev, ...patch, page: 1 }));
  }

  function clearFilters() {
    setFilters({ page: 1, page_size: PAGE_SIZE });
  }

  const hasActiveFilters =
    !!filters.actor_id ||
    !!filters.action ||
    !!filters.entity_type ||
    !!filters.entity_id ||
    !!filters.since ||
    !!filters.until;

  return (
    <div className="p-6 space-y-5 max-w-7xl">
      <div>
        <h1 className="text-xl font-semibold flex items-center gap-2">
          <Activity className="size-5" /> Audit log
        </h1>
        <p className="text-sm text-muted-foreground">
          Read-only — các sự kiện ghi lại từ user actions (ISO/IEC 5259-3 §5.1).
        </p>
      </div>

      {/* Filter bar */}
      <Card>
        <CardContent className="pt-5 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1">
                Action
              </label>
              <Select
                value={filters.action ?? "_all_"}
                onValueChange={(v) =>
                  updateFilter({ action: !v || v === "_all_" ? undefined : v })
                }
              >
                <SelectTrigger className="h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="_all_">Tất cả</SelectItem>
                  {(actionsQuery.data ?? []).map((a) => (
                    <SelectItem key={a} value={a}>
                      {a}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1">
                Entity type
              </label>
              <Select
                value={filters.entity_type ?? "_all_"}
                onValueChange={(v) =>
                  updateFilter({
                    entity_type: !v || v === "_all_" ? undefined : v,
                  })
                }
              >
                <SelectTrigger className="h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="_all_">Tất cả</SelectItem>
                  {(typesQuery.data ?? []).map((t) => (
                    <SelectItem key={t} value={t}>
                      {t}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1">
                Actor ID
              </label>
              <Input
                type="number"
                value={filters.actor_id ?? ""}
                onChange={(e) =>
                  updateFilter({
                    actor_id: e.target.value
                      ? parseInt(e.target.value, 10)
                      : undefined,
                  })
                }
                className="h-8"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1">
                Entity ID
              </label>
              <Input
                type="number"
                value={filters.entity_id ?? ""}
                onChange={(e) =>
                  updateFilter({
                    entity_id: e.target.value
                      ? parseInt(e.target.value, 10)
                      : undefined,
                  })
                }
                className="h-8"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1">
                Từ ngày
              </label>
              <Input
                type="datetime-local"
                value={filters.since ?? undefined}
                onChange={(e) => updateFilter({ since: e.target.value || undefined })}
                className="h-8"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1">
                Đến ngày
              </label>
              <Input
                type="datetime-local"
                value={filters.until ?? undefined}
                onChange={(e) => updateFilter({ until: e.target.value || undefined })}
                className="h-8"
              />
            </div>
            <div className="md:col-span-2 flex items-end gap-2">
              {hasActiveFilters && (
                <Button size="sm" variant="outline" onClick={clearFilters}>
                  Xoá lọc
                </Button>
              )}
              <span className="text-xs text-muted-foreground ml-auto">
                {logsQuery.isLoading ? "Đang tải…" : `${total} sự kiện`}
              </span>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Table */}
      <Card className="overflow-hidden">
        <div className="max-h-[calc(100vh-22rem)] overflow-auto">
          <Table density="compact" zebra>
            <TableHeader sticky>
              <TableRow>
                <TableHead className="w-44">Khi nào</TableHead>
                <TableHead className="w-48">Actor</TableHead>
                <TableHead className="w-56">Action</TableHead>
                <TableHead className="w-40">Entity</TableHead>
                <TableHead>Payload</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {logsQuery.isLoading && items.length === 0 ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={5}>
                      <Skeleton className="h-4 w-full" />
                    </TableCell>
                  </TableRow>
                ))
              ) : items.length === 0 ? (
                <TableRow className="hover:bg-transparent">
                  <TableCell colSpan={5} className="whitespace-normal">
                    <EmptyState
                      icon={FileSearch}
                      title="Không có sự kiện"
                      description={
                        hasActiveFilters
                          ? "Không có log nào khớp bộ lọc — thử bỏ bớt."
                          : "Chưa có sự kiện nào được ghi lại."
                      }
                      size="sm"
                    />
                  </TableCell>
                </TableRow>
              ) : (
                items.map((entry) => <AuditRow key={entry.id} entry={entry} />)
              )}
            </TableBody>
          </Table>
        </div>
      </Card>

      {/* Pagination */}
      {total > 0 && (
        <div className="flex items-center justify-between text-sm">
          <div className="text-muted-foreground">
            Trang {filters.page ?? 1} / {totalPages}
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={(filters.page ?? 1) <= 1}
              onClick={() =>
                setFilters((p) => ({ ...p, page: (p.page ?? 1) - 1 }))
              }
            >
              Trước
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={(filters.page ?? 1) >= totalPages}
              onClick={() =>
                setFilters((p) => ({ ...p, page: (p.page ?? 1) + 1 }))
              }
            >
              Sau
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function AuditRow({ entry }: { entry: AuditLogEntry }) {
  const [expanded, setExpanded] = useState(false);
  const ts = new Date(entry.created_at).toLocaleString("vi-VN");
  return (
    <TableRow>
      <TableCell className="font-mono text-[11px] whitespace-nowrap">
        {ts}
      </TableCell>
      <TableCell className="text-xs">
        <div className="font-medium truncate">
          {entry.actor_name ?? `#${entry.actor_id}`}
        </div>
        <div className="text-muted-foreground text-[10px] truncate">
          {entry.actor_email}
        </div>
      </TableCell>
      <TableCell>
        <code className="text-[11px] font-mono">{entry.action}</code>
      </TableCell>
      <TableCell className="text-xs">
        <Badge variant="outline" className="text-[10px] mr-1">
          {entry.entity_type}
        </Badge>
        <span className="font-mono text-muted-foreground">
          #{entry.entity_id}
        </span>
      </TableCell>
      <TableCell>
        {entry.payload_json ? (
          <button
            onClick={() => setExpanded((e) => !e)}
            className="text-[11px] text-primary hover:underline"
          >
            {expanded ? "Ẩn" : "Xem"} payload
            {expanded && (
              <pre className="mt-1 text-[10px] font-mono bg-muted/40 border border-border rounded p-2 max-w-md overflow-auto whitespace-pre">
                {JSON.stringify(entry.payload_json, null, 2)}
              </pre>
            )}
          </button>
        ) : (
          <span className="text-[10px] text-muted-foreground">—</span>
        )}
      </TableCell>
    </TableRow>
  );
}
