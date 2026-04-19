"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Search, X, SlidersHorizontal } from "lucide-react";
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
import { cn } from "@/lib/utils";

const PAGE_SIZE = 20;

type FilterState = {
  source_system: string[];
  sensitivity: string[];
  readiness: string[];
  tag: string[];
};

const EMPTY_FILTERS: FilterState = {
  source_system: [],
  sensitivity: [],
  readiness: [],
  tag: [],
};

export default function CatalogPage() {
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const [activeSearch, setActiveSearch] = useState<string | null>(null);
  const [filters, setFilters] = useState<FilterState>(EMPTY_FILTERS);

  const params: DatasetListParams = {
    page,
    page_size: PAGE_SIZE,
    source_system: filters.source_system.length ? filters.source_system : null,
    sensitivity: filters.sensitivity.length ? filters.sensitivity : null,
    readiness: filters.readiness.length ? filters.readiness : null,
    tag: filters.tag.length ? filters.tag : null,
    q: activeSearch,
  };

  const filtersQuery = useQuery({
    queryKey: ["filters"],
    queryFn: () => endpoints.search.filters(),
    staleTime: 5 * 60_000,
  });

  const dashboardQuery = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => endpoints.dashboard.get(),
    staleTime: 60_000,
  });

  const datasetsQuery = useQuery({
    queryKey: ["datasets", params],
    queryFn: () => endpoints.datasets.list(params),
    placeholderData: (prev) => prev,
  });

  const total = datasetsQuery.data?.total ?? 0;
  const items = datasetsQuery.data?.items ?? [];
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const hasFilters =
    filters.source_system.length > 0 ||
    filters.sensitivity.length > 0 ||
    filters.readiness.length > 0 ||
    filters.tag.length > 0 ||
    !!activeSearch;

  const totalActiveFilters =
    filters.source_system.length +
    filters.sensitivity.length +
    filters.readiness.length +
    filters.tag.length;

  function toggleFilter(key: keyof FilterState, value: string) {
    setPage(1);
    setFilters((prev) => {
      const current = prev[key];
      return {
        ...prev,
        [key]: current.includes(value)
          ? current.filter((v) => v !== value)
          : [...current, value],
      };
    });
  }

  function submitSearch(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setActiveSearch(searchInput || null);
  }

  function clearAll() {
    setFilters(EMPTY_FILTERS);
    setActiveSearch(null);
    setSearchInput("");
    setPage(1);
  }

  const counts = {
    by_source: dashboardQuery.data?.datasets_by_source ?? {},
    by_sensitivity: dashboardQuery.data?.datasets_by_sensitivity ?? {},
    by_readiness: dashboardQuery.data?.datasets_by_readiness_level ?? {},
  };

  return (
    <div className="flex h-full min-h-0">
      <FilterSidebar
        filterOptions={filtersQuery.data}
        active={filters}
        counts={counts}
        onToggle={toggleFilter}
        totalActive={totalActiveFilters}
      />

      <div className="flex-1 min-w-0 p-6 space-y-4">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h1 className="text-xl font-semibold">Catalog</h1>
            <p className="text-sm text-slate-500">
              {datasetsQuery.isLoading
                ? "Đang tải…"
                : `${total} dataset${hasFilters ? " (đã lọc)" : ""}`}
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <form onSubmit={submitSearch} className="flex gap-2">
              <div className="relative">
                <Search className="size-4 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <Input
                  placeholder="Tìm dataset…"
                  className="pl-8 w-60"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                />
              </div>
              <Button type="submit" variant="secondary">
                Tìm
              </Button>
            </form>
            {hasFilters && (
              <Button type="button" variant="ghost" onClick={clearAll} size="sm">
                <X className="size-4 mr-1" />
                Xoá lọc
                {totalActiveFilters > 0 && (
                  <span className="ml-1 bg-primary/10 text-primary text-[10px] font-semibold px-1.5 py-0.5 rounded-full">
                    {totalActiveFilters}
                  </span>
                )}
              </Button>
            )}
          </div>
        </div>

        {/* Active filter chips */}
        {totalActiveFilters > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {filters.source_system.map((v) => (
              <FilterChip key={`src-${v}`} label={v} onRemove={() => toggleFilter("source_system", v)} />
            ))}
            {filters.sensitivity.map((v) => (
              <FilterChip key={`sen-${v}`} label={SENSITIVITY_LABEL_VI[v] ?? v} onRemove={() => toggleFilter("sensitivity", v)} />
            ))}
            {filters.readiness.map((v) => (
              <FilterChip key={`rd-${v}`} label={READINESS_LABEL_VI[v] ?? v} onRemove={() => toggleFilter("readiness", v)} />
            ))}
            {filters.tag.map((v) => (
              <FilterChip key={`tag-${v}`} label={`#${v}`} onRemove={() => toggleFilter("tag", v)} />
            ))}
          </div>
        )}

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
              Trang {page} / {totalPages} &middot; {total} datasets
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Trước
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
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

function FilterChip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-primary/10 text-primary text-xs font-medium border border-primary/20">
      {label}
      <button type="button" onClick={onRemove} className="hover:text-primary/70">
        <X className="size-3" />
      </button>
    </span>
  );
}

function FilterSidebar({
  filterOptions,
  active,
  counts,
  onToggle,
  totalActive,
}: {
  filterOptions:
    | {
        source_systems: string[];
        sensitivity_levels: string[];
        readiness_levels: string[];
        tags: string[];
      }
    | undefined;
  active: FilterState;
  counts: {
    by_source: Record<string, number>;
    by_sensitivity: Record<string, number>;
    by_readiness: Record<string, number>;
  };
  onToggle: (key: keyof FilterState, value: string) => void;
  totalActive: number;
}) {
  return (
    <aside className="w-60 border-r border-slate-200 bg-white p-5 space-y-6 shrink-0 overflow-y-auto">
      <div className="flex items-center gap-2 text-sm font-semibold text-slate-700">
        <SlidersHorizontal className="size-4" />
        Bộ lọc
        {totalActive > 0 && (
          <span className="ml-auto bg-primary text-primary-foreground text-[10px] font-bold px-1.5 py-0.5 rounded-full">
            {totalActive}
          </span>
        )}
      </div>

      <FilterGroup
        title="Nguồn hệ thống"
        options={filterOptions?.source_systems ?? []}
        selected={active.source_system}
        counts={counts.by_source}
        onToggle={(v) => onToggle("source_system", v)}
      />
      <FilterGroup
        title="Sensitivity"
        options={filterOptions?.sensitivity_levels ?? []}
        selected={active.sensitivity}
        counts={counts.by_sensitivity}
        labelMap={SENSITIVITY_LABEL_VI}
        onToggle={(v) => onToggle("sensitivity", v)}
      />
      <FilterGroup
        title="Readiness"
        options={filterOptions?.readiness_levels ?? []}
        selected={active.readiness}
        counts={counts.by_readiness}
        labelMap={READINESS_LABEL_VI}
        onToggle={(v) => onToggle("readiness", v)}
      />
      {filterOptions && filterOptions.tags.length > 0 && (
        <FilterGroup
          title="Tags"
          options={filterOptions.tags.slice(0, 15)}
          selected={active.tag}
          counts={{}}
          onToggle={(v) => onToggle("tag", v)}
        />
      )}
    </aside>
  );
}

function FilterGroup({
  title,
  options,
  selected,
  counts,
  labelMap,
  onToggle,
}: {
  title: string;
  options: string[];
  selected: string[];
  counts: Record<string, number>;
  labelMap?: Record<string, string>;
  onToggle: (v: string) => void;
}) {
  if (options.length === 0) return null;

  return (
    <div>
      <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
        {title}
      </div>
      <div className="space-y-0.5">
        {options.map((opt) => {
          const isActive = selected.includes(opt);
          const count = counts[opt];
          return (
            <button
              key={opt}
              type="button"
              onClick={() => onToggle(opt)}
              className={cn(
                "w-full text-left flex items-center gap-2 px-2 py-1.5 rounded text-sm transition group",
                isActive
                  ? "bg-primary/10 text-primary"
                  : "text-slate-700 hover:bg-slate-50",
              )}
            >
              {/* Checkbox visual */}
              <span
                className={cn(
                  "size-4 rounded border flex items-center justify-center shrink-0 transition",
                  isActive
                    ? "bg-primary border-primary"
                    : "border-slate-300 group-hover:border-slate-400",
                )}
              >
                {isActive && (
                  <svg viewBox="0 0 10 8" className="size-2.5 text-white fill-none stroke-current stroke-2">
                    <polyline points="1,4 4,7 9,1" />
                  </svg>
                )}
              </span>
              <span className="flex-1 truncate">{labelMap?.[opt] ?? opt}</span>
              {count !== undefined && (
                <span className={cn(
                  "text-[10px] tabular-nums font-medium shrink-0",
                  isActive ? "text-primary/70" : "text-slate-400",
                )}>
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
