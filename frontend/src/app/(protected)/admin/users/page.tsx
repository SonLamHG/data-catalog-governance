"use client";

import { useState, useMemo } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { UserRoleEditDialog } from "@/components/app/user-role-edit-dialog";
import { AdminUserItem, endpoints } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import type { TranslationKey } from "@/lib/i18n/locales/vi";

const ROLE_COLORS: Record<string, string> = {
  admin: "border-indigo-300 bg-indigo-50 text-indigo-700 dark:border-indigo-700 dark:bg-indigo-950 dark:text-indigo-300",
  data_steward: "border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-700 dark:bg-blue-950 dark:text-blue-300",
  dqo: "border-green-300 bg-green-50 text-green-700 dark:border-green-700 dark:bg-green-950 dark:text-green-300",
  auditor: "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-300",
  viewer: "border-border bg-muted text-muted-foreground",
};

type TFn = (key: TranslationKey, params?: Record<string, string | number>) => string;

function formatLastLogin(iso: string | undefined, t: TFn): string {
  if (!iso) return t("admin.users.last_login.never");
  const date = new Date(iso);
  const diff = Date.now() - date.getTime();
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return t("admin.users.last_login.just_now");
  if (minutes < 60) return t("admin.users.last_login.minutes", { count: minutes });
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return t("admin.users.last_login.hours", { count: hours });
  const days = Math.floor(hours / 24);
  if (days < 30) return t("admin.users.last_login.days", { count: days });
  return date.toLocaleDateString();
}

function UserAvatar({ user }: { user: AdminUserItem }) {
  const initials = user.full_name
    .split(" ")
    .map((n) => n[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  if (user.avatar_url) {
    return (
      <img
        src={user.avatar_url}
        alt={user.full_name}
        className="size-8 rounded-full object-cover shrink-0"
      />
    );
  }
  return (
    <div className="size-8 rounded-full bg-primary/10 flex items-center justify-center text-xs font-semibold text-primary shrink-0">
      {initials}
    </div>
  );
}

const PAGE_SIZE = 20;

export default function AdminUsersPage() {
  const queryClient = useQueryClient();
  const t = useTranslations();

  const [page, setPage] = useState(1);
  const [roleFilter, setRoleFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");

  const queryParams = useMemo(
    () => ({
      q: search || undefined,
      role: roleFilter !== "all" ? roleFilter : undefined,
      is_active:
        statusFilter === "active" ? true : statusFilter === "inactive" ? false : undefined,
      page,
      page_size: PAGE_SIZE,
    }),
    [search, roleFilter, statusFilter, page],
  );

  const { data, isLoading } = useQuery({
    queryKey: ["admin-users", queryParams],
    queryFn: () => endpoints.admin.listUsers(queryParams),
  });

  function handleFilterChange(setter: (v: string) => void) {
    return (value: string | null) => {
      if (value !== null) setter(value);
      setPage(1);
    };
  }

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    setSearch(searchInput);
    setPage(1);
  }

  function handleUserUpdated(_updated: AdminUserItem) {
    queryClient.invalidateQueries({ queryKey: ["admin-users"] });
  }

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = data?.total_pages ?? 1;
  const start = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const end = Math.min(page * PAGE_SIZE, total);

  return (
    <div className="flex flex-col gap-5 p-6 max-w-6xl mx-auto w-full">
      {/* Header */}
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">{t("admin.users.title")}</h1>
          <p className="text-sm text-muted-foreground">
            {t("admin.users.subtitle")}
          </p>
        </div>
        <form onSubmit={handleSearch} className="flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 size-3.5 text-muted-foreground pointer-events-none" />
            <Input
              placeholder={t("admin.users.search.placeholder")}
              className="pl-8 h-8 w-60 text-sm"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </div>
          <Button type="submit" size="sm" variant="outline">
            {t("admin.users.search.button")}
          </Button>
        </form>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3">
        <div>
          <h3>{t("admin.users.filter.role")}</h3>
          <Select
            value={roleFilter}
            onValueChange={handleFilterChange(setRoleFilter)}
          >
            <SelectTrigger size="sm" className="w-40">
              <SelectValue placeholder={t("admin.users.filter.role.all")} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("admin.users.filter.role.all")}</SelectItem>
              <SelectItem value="admin">{t("role.admin")}</SelectItem>
              <SelectItem value="data_steward">{t("role.data_steward")}</SelectItem>
              <SelectItem value="dqo">{t("role.dqo")}</SelectItem>
              <SelectItem value="auditor">{t("role.auditor")}</SelectItem>
              <SelectItem value="viewer">{t("role.viewer")}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div>
          <h3>{t("admin.users.filter.status")}</h3>
          <Select
            value={statusFilter}
            onValueChange={handleFilterChange(setStatusFilter)}
          >
            <SelectTrigger size="sm" className="w-36">
              <SelectValue placeholder={t("admin.users.filter.status.all")} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("admin.users.filter.status.all")}</SelectItem>
              <SelectItem value="active">{t("admin.users.filter.status.active")}</SelectItem>
              <SelectItem value="inactive">{t("admin.users.filter.status.inactive")}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {(roleFilter !== "all" || statusFilter !== "all" || search) && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setRoleFilter("all");
              setStatusFilter("all");
              setSearch("");
              setSearchInput("");
              setPage(1);
            }}
          >
            {t("admin.users.filter.clear")}
          </Button>
        )}

        <span className="ml-auto text-xs text-muted-foreground">
          {t("admin.users.count", { count: total })}
        </span>
      </div>

      {/* Table */}
      <div className="border border-border rounded-lg overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("admin.users.table.user")}</TableHead>
              <TableHead>{t("admin.users.table.role")}</TableHead>
              <TableHead>{t("admin.users.table.provider")}</TableHead>
              <TableHead>{t("admin.users.table.status")}</TableHead>
              <TableHead>{t("admin.users.table.last_login")}</TableHead>
              <TableHead className="w-16" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: 6 }).map((_, j) => (
                    <TableCell key={j}>
                      <div className="h-4 bg-muted rounded animate-pulse" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : items.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="text-center py-12 text-muted-foreground text-sm"
                >
                  {t("admin.users.empty")}
                </TableCell>
              </TableRow>
            ) : (
              items.map((user) => (
                <TableRow key={user.id}>
                  {/* User */}
                  <TableCell>
                    <div className="flex items-center gap-2.5 min-w-0">
                      <UserAvatar user={user} />
                      <div className="min-w-0">
                        <div className="text-sm font-medium truncate">
                          {user.full_name}
                        </div>
                        <div className="text-xs text-muted-foreground truncate">
                          {user.email}
                        </div>
                      </div>
                    </div>
                  </TableCell>

                  {/* Role */}
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={`text-[10px] font-medium ${ROLE_COLORS[user.role] ?? ""}`}
                    >
                      {t(`role.${user.role}` as TranslationKey)}
                    </Badge>
                  </TableCell>

                  {/* Provider */}
                  <TableCell>
                    <div className="flex gap-1 flex-wrap">
                      {user.auth_providers.map((p) => (
                        <Badge
                          key={p}
                          variant="secondary"
                          className="text-[10px]"
                        >
                          {t(`provider.${p}` as TranslationKey)}
                        </Badge>
                      ))}
                    </div>
                  </TableCell>

                  {/* Status */}
                  <TableCell>
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`size-2 rounded-full shrink-0 ${
                          user.is_active
                            ? "bg-green-500"
                            : "bg-muted-foreground/40"
                        }`}
                      />
                      <span className="text-xs text-muted-foreground">
                        {user.is_active
                          ? t("admin.users.status.active")
                          : t("admin.users.status.inactive")}
                      </span>
                    </div>
                  </TableCell>

                  {/* Last Login */}
                  <TableCell className="text-xs text-muted-foreground">
                    {formatLastLogin(user.last_login, t)}
                  </TableCell>

                  {/* Actions */}
                  <TableCell>
                    <UserRoleEditDialog
                      user={user}
                      onSaved={handleUserUpdated}
                    />
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination */}
      {total > 0 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            {t("admin.users.pagination.showing", { start, end, total })}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              <ChevronLeft className="size-3.5" />
              {t("admin.users.pagination.prev")}
            </Button>
            <span className="px-2">
              {t("admin.users.pagination.page", { page, totalPages })}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              {t("admin.users.pagination.next")}
              <ChevronRight className="size-3.5" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
