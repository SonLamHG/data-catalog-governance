"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { endpoints, type DatasetListParams } from "@/lib/endpoints";
import {
  READINESS_LABEL_VI,
  SENSITIVITY_LABEL_VI,
} from "@/lib/format";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { SensitivityBadge } from "@/components/app/sensitivity-badge";
import { ReadinessBar } from "@/components/app/readiness-bar";

const PAGE_SIZE = 20;

export default function CatalogPage() {
  const [params, setParams] = useState<DatasetListParams>({
    page: 1,
    page_size: PAGE_SIZE,
  });
  const [searchInput, setSearchInput] = useState("");

  const filtersQuery = useQuery({
    queryKey: ["filters"],
    queryFn: () => endpoints.search.filters(),
    staleTime: 5 * 60_000,
  });

  const datasetsQuery = useQuery({
    queryKey: ["datasets", params],
    queryFn: () => endpoints.datasets.list(params),
    placeholderData: (prev) => prev,
  });

  const total = datasetsQuery.data?.total ?? 0;
  const items = datasetsQuery.data?.items ?? [];
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  function update(patch: Partial<DatasetListParams>) {
    setParams((p) => ({ ...p, ...patch, page: patch.page ?? 1 }));
  }

  function submitSearch(e: React.FormEvent) {
    e.preventDefault();
    update({ q: searchInput || null });
  }

  function clearFilters() {
    setParams({ page: 1, page_size: PAGE_SIZE });
    setSearchInput("");
  }

  const hasFilters =
    !!params.source_system ||
    !!params.sensitivity ||
    !!params.readiness ||
    !!params.tag ||
    !!params.q;

  return (
    <div className="flex h-full min-h-0">
      <FilterSidebar
        filters={filtersQuery.data}
        current={params}
        onChange={update}
      />

      <div className="flex-1 min-w-0 p-6 space-y-4">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">Catalog</h1>
            <p className="text-sm text-slate-500">
              {datasetsQuery.isLoading
                ? "Đang tải…"
                : `${total} dataset${hasFilters ? " (đã lọc)" : ""}`}
            </p>
          </div>
          <form onSubmit={submitSearch} className="flex gap-2">
            <div className="relative">
              <Search className="size-4 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <Input
                placeholder="Tìm dataset…"
                className="pl-8 w-64"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
            </div>
            <Button type="submit" variant="secondary">
              Tìm
            </Button>
            {hasFilters && (
              <Button type="button" variant="ghost" onClick={clearFilters}>
                <X className="size-4 mr-1" />
                Xoá lọc
              </Button>
            )}
          </form>
        </div>

        <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow className="bg-slate-50">
                <TableHead>Tên dataset</TableHead>
                <TableHead>Nguồn</TableHead>
                <TableHead>Owner</TableHead>
                <TableHead>Sensitivity</TableHead>
                <TableHead className="w-56">Readiness</TableHead>
                <TableHead>Tags</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {datasetsQuery.isLoading && items.length === 0 ? (
                Array.from({ length: 6 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={6}>
                      <Skeleton className="h-5 w-full" />
                    </TableCell>
                  </TableRow>
                ))
              ) : items.length === 0 ? (
                <TableRow>
                  <TableCell
                    colSpan={6}
                    className="text-center text-slate-500 py-12"
                  >
                    Không có dataset nào phù hợp với bộ lọc.
                  </TableCell>
                </TableRow>
              ) : (
                items.map((ds) => (
                  <TableRow key={ds.id} className="hover:bg-slate-50">
                    <TableCell>
                      <Link
                        href={`/catalog/${ds.id}`}
                        className="font-medium text-slate-900 hover:underline"
                      >
                        {ds.name}
                      </Link>
                      {ds.business_description ? (
                        <div className="text-xs text-slate-500 line-clamp-1 max-w-md">
                          {ds.business_description}
                        </div>
                      ) : ds.description ? (
                        <div className="text-xs text-slate-400 line-clamp-1 max-w-md">
                          {ds.description}
                        </div>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="font-normal">
                        {ds.source_system}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-sm text-slate-600">
                      {ds.owner?.name ?? "—"}
                    </TableCell>
                    <TableCell>
                      <SensitivityBadge value={ds.sensitivity_level} />
                    </TableCell>
                    <TableCell>
                      <ReadinessBar
                        score={ds.readiness_score}
                        level={ds.readiness_level}
                      />
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1 max-w-[160px]">
                        {ds.tags.slice(0, 3).map((t) => (
                          <Badge
                            key={t}
                            variant="secondary"
                            className="text-[10px] font-normal"
                          >
                            {t}
                          </Badge>
                        ))}
                        {ds.tags.length > 3 && (
                          <span className="text-[10px] text-slate-500">
                            +{ds.tags.length - 3}
                          </span>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>

        {total > 0 && (
          <div className="flex items-center justify-between text-sm">
            <div className="text-slate-500">
              Trang {params.page} / {totalPages}
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={(params.page ?? 1) <= 1}
                onClick={() => update({ page: (params.page ?? 1) - 1 })}
              >
                Trước
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={(params.page ?? 1) >= totalPages}
                onClick={() => update({ page: (params.page ?? 1) + 1 })}
              >
                Sau
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function FilterSidebar({
  filters,
  current,
  onChange,
}: {
  filters:
    | {
        source_systems: string[];
        sensitivity_levels: string[];
        readiness_levels: string[];
        tags: string[];
      }
    | undefined;
  current: DatasetListParams;
  onChange: (p: Partial<DatasetListParams>) => void;
}) {
  return (
    <aside className="w-60 border-r border-slate-200 bg-white p-5 space-y-6 shrink-0 overflow-y-auto">
      <FilterGroup
        title="Nguồn hệ thống"
        options={filters?.source_systems ?? []}
        value={current.source_system ?? null}
        onChange={(v) => onChange({ source_system: v })}
      />
      <FilterGroup
        title="Sensitivity"
        options={filters?.sensitivity_levels ?? []}
        labelMap={SENSITIVITY_LABEL_VI}
        value={current.sensitivity ?? null}
        onChange={(v) => onChange({ sensitivity: v })}
      />
      <FilterGroup
        title="Readiness"
        options={filters?.readiness_levels ?? []}
        labelMap={READINESS_LABEL_VI}
        value={current.readiness ?? null}
        onChange={(v) => onChange({ readiness: v })}
      />
      {filters && filters.tags.length > 0 && (
        <FilterGroup
          title="Tags"
          options={filters.tags.slice(0, 15)}
          value={current.tag ?? null}
          onChange={(v) => onChange({ tag: v })}
        />
      )}
    </aside>
  );
}

function FilterGroup({
  title,
  options,
  labelMap,
  value,
  onChange,
}: {
  title: string;
  options: string[];
  labelMap?: Record<string, string>;
  value: string | null;
  onChange: (v: string | null) => void;
}) {
  return (
    <div>
      <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
        {title}
      </div>
      <div className="space-y-1">
        {options.map((opt) => {
          const active = value === opt;
          return (
            <button
              key={opt}
              type="button"
              onClick={() => onChange(active ? null : opt)}
              className={`w-full text-left px-2 py-1 rounded text-sm transition ${
                active
                  ? "bg-slate-900 text-white"
                  : "text-slate-700 hover:bg-slate-100"
              }`}
            >
              {labelMap?.[opt] ?? opt}
            </button>
          );
        })}
      </div>
    </div>
  );
}
