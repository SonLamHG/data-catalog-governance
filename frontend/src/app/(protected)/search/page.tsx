"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { endpoints, type DatasetListParams } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";
import { useAuth } from "@/lib/auth";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ViewerDatasetCard } from "@/components/app/viewer-dataset-card";
import { EmptyState } from "@/components/app/empty-state";

const PAGE_SIZE_OPTIONS = [9, 18, 36] as const;
const DEFAULT_PAGE_SIZE = 9;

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

export default function SearchPage() {
  const t = useTranslations();
  const router = useRouter();
  const token = useAuth((s) => s.token);
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(DEFAULT_PAGE_SIZE);

  useEffect(() => {
    if (userRoles.length > 0 && !userRoles.includes("viewer")) {
      router.replace("/catalog");
    }
  }, [userRoles, router]);
  const [searchInput, setSearchInput] = useState("");
  const [activeSearch, setActiveSearch] = useState<string | null>(null);
  const [filters, setFilters] = useState<FilterState>(EMPTY_FILTERS);

  const params: DatasetListParams = {
    page,
    page_size: pageSize,
    q: activeSearch || undefined,
    source_system: filters.source_system.length ? filters.source_system : undefined,
    sensitivity: filters.sensitivity.length ? filters.sensitivity : undefined,
    readiness: filters.readiness.length ? filters.readiness : undefined,
    tag: filters.tag.length ? filters.tag : undefined,
  };

  const { data, isLoading } = useQuery({
    queryKey: ["datasets-search", params],
    queryFn: () => endpoints.datasets.list(params),
  });

  const { data: filterOptions } = useQuery({
    queryKey: ["search-filters"],
    queryFn: () => endpoints.search.filters(),
    staleTime: 5 * 60 * 1000,
  });

  const { data: myRequests, refetch: refetchMyRequests } = useQuery({
    queryKey: ["my-access-requests"],
    queryFn: () => endpoints.accessRequests.my(),
    enabled: !!token,
  });

  function handleSearch() {
    setPage(1);
    setActiveSearch(searchInput.trim() || null);
  }

  function toggleFilter(
    key: keyof FilterState,
    value: string,
  ) {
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

  function clearFilters() {
    setFilters(EMPTY_FILTERS);
    setSearchInput("");
    setActiveSearch(null);
    setPage(1);
  }

  const hasActiveFilters =
    activeSearch ||
    Object.values(filters).some((arr) => arr.length > 0);

  const totalPages = data ? Math.ceil(data.total / pageSize) : 1;
  const isFiltered = hasActiveFilters;

  const requestsByDataset = new Map(
    myRequests?.map((r) => [r.dataset_id, r]) ?? [],
  );

  return (
    <div className="flex flex-col h-full">
      {/* Search bar */}
      <div className="px-6 py-5 border-b border-border bg-card/60">
        <h1 className="text-xl font-semibold mb-4">{t("search.title")}</h1>
        <div className="flex gap-2 max-w-2xl">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-9"
              placeholder={t("search.placeholder")}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            />
          </div>
          <Button onClick={handleSearch}>{t("catalog.search.button")}</Button>
          {hasActiveFilters && (
            <Button variant="ghost" onClick={clearFilters} className="gap-1.5">
              <X className="h-3.5 w-3.5" />
              {t("search.filter.clear")}
            </Button>
          )}
        </div>

        {/* Filter chips */}
        {filterOptions && (
          <div className="flex flex-wrap gap-2 mt-3">
            {/* Source system filter */}
            {filterOptions.source_systems?.length > 0 && (
              <div className="flex flex-wrap gap-1 items-center">
                <span className="text-xs text-muted-foreground mr-1">{t("search.filter.source")}:</span>
                {filterOptions.source_systems.slice(0, 6).map((src: string) => (
                  <button
                    key={src}
                    onClick={() => toggleFilter("source_system", src)}
                    className={`text-xs px-2 py-0.5 rounded-full border transition-colors ${
                      filters.source_system.includes(src)
                        ? "bg-primary text-primary-foreground border-primary"
                        : "bg-muted text-muted-foreground border-border hover:bg-muted/70"
                    }`}
                  >
                    {src}
                  </button>
                ))}
              </div>
            )}

            {/* Sensitivity filter */}
            {filterOptions.sensitivity_levels?.length > 0 && (
              <div className="flex flex-wrap gap-1 items-center">
                <span className="text-xs text-muted-foreground mr-1">{t("search.filter.sensitivity")}:</span>
                {filterOptions.sensitivity_levels.map((lvl: string) => (
                  <button
                    key={lvl}
                    onClick={() => toggleFilter("sensitivity", lvl)}
                    className={`text-xs px-2 py-0.5 rounded-full border transition-colors capitalize ${
                      filters.sensitivity.includes(lvl)
                        ? "bg-primary text-primary-foreground border-primary"
                        : "bg-muted text-muted-foreground border-border hover:bg-muted/70"
                    }`}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            )}

            {/* Readiness filter */}
            {filterOptions.readiness_levels?.length > 0 && (
              <div className="flex flex-wrap gap-1 items-center">
                <span className="text-xs text-muted-foreground mr-1">{t("search.filter.readiness")}:</span>
                {filterOptions.readiness_levels.map((lvl: string) => (
                  <button
                    key={lvl}
                    onClick={() => toggleFilter("readiness", lvl)}
                    className={`text-xs px-2 py-0.5 rounded-full border transition-colors capitalize ${
                      filters.readiness.includes(lvl)
                        ? "bg-primary text-primary-foreground border-primary"
                        : "bg-muted text-muted-foreground border-border hover:bg-muted/70"
                    }`}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            )}

            {/* Tag filter */}
            {filterOptions.tags?.length > 0 && (
              <div className="flex flex-wrap gap-1 items-center">
                <span className="text-xs text-muted-foreground mr-1">{t("search.filter.tags")}:</span>
                {filterOptions.tags.slice(0, 8).map((tag: string) => (
                  <button
                    key={tag}
                    onClick={() => toggleFilter("tag", tag)}
                    className={`text-xs px-2 py-0.5 rounded-full border transition-colors ${
                      filters.tag.includes(tag)
                        ? "bg-primary text-primary-foreground border-primary"
                        : "bg-muted text-muted-foreground border-border hover:bg-muted/70"
                    }`}
                  >
                    {tag}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Active filter chips */}
        {hasActiveFilters && (
          <div className="flex flex-wrap gap-1.5 mt-2">
            {activeSearch && (
              <Badge variant="secondary" className="gap-1">
                &ldquo;{activeSearch}&rdquo;
                <button onClick={() => { setActiveSearch(null); setSearchInput(""); }}>
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            )}
            {Object.entries(filters).flatMap(([key, values]) =>
              values.map((v) => (
                <Badge key={`${key}:${v}`} variant="secondary" className="gap-1">
                  {v}
                  <button onClick={() => toggleFilter(key as keyof FilterState, v)}>
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              )),
            )}
          </div>
        )}
      </div>

      {/* Results */}
      <div className="flex-1 overflow-y-auto px-6 py-5">
        {!isLoading && data && (
          <p className="text-sm text-muted-foreground mb-4">
            {isFiltered
              ? t("search.resultsCount.filtered").replace("{count}", String(data.total))
              : t("search.resultsCount").replace("{count}", String(data.total))}
          </p>
        )}

        {isLoading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
            {Array.from({ length: 9 }).map((_, i) => (
              <Skeleton key={i} className="h-52 rounded-xl" />
            ))}
          </div>
        ) : data?.items.length === 0 ? (
          <EmptyState
            title={t("search.empty.title")}
            description={t("search.empty.desc")}
            action={
              hasActiveFilters ? (
                <Button variant="outline" onClick={clearFilters}>
                  {t("search.filter.clear")}
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
            {data?.items.map((dataset) => (
              <ViewerDatasetCard
                key={dataset.id}
                dataset={dataset}
                existingRequest={requestsByDataset.get(dataset.id)}
                onRequestSubmitted={() => refetchMyRequests()}
              />
            ))}
          </div>
        )}
      </div>

      {/* Pagination — outside scroll so it stays visible */}
      {data && data.total > 0 && (
        <div className="shrink-0 flex items-center justify-between px-6 py-3 border-t border-border bg-card/60">
          <span className="text-sm text-muted-foreground">
            {totalPages > 1
              ? t("search.pagination")
                  .replace("{page}", String(page))
                  .replace("{total}", String(totalPages))
                  .replace("{count}", String(data.total))
              : t("search.resultsCount").replace("{count}", String(data.total))}
          </span>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-1.5 text-sm text-muted-foreground">
              <span>{t("search.perPage")}</span>
              <Select
                value={String(pageSize)}
                onValueChange={(v) => {
                  setPageSize(Number(v));
                  setPage(1);
                }}
              >
                <SelectTrigger className="h-8 w-16 text-sm">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PAGE_SIZE_OPTIONS.map((n) => (
                    <SelectItem key={n} value={String(n)}>
                      {n}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {totalPages > 1 && (
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  {t("search.prev")}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  {t("search.next")}
                </Button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
