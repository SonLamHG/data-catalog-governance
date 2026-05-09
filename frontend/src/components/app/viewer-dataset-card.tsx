"use client";

import Link from "next/link";
import { CheckCircle, Clock, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SensitivityBadge } from "@/components/app/sensitivity-badge";
import { ReadinessBar } from "@/components/app/readiness-bar";
import { AccessRequestDialog } from "@/components/app/access-request-dialog";
import { useTranslations } from "@/lib/i18n";
import type { DatasetSummary, AccessRequestResponse } from "@/lib/endpoints";

const RESTRICTED_LEVELS = ["confidential", "restricted"];

function AccessStatusChip({ request }: { request: AccessRequestResponse | undefined }) {
  const t = useTranslations();

  if (!request) return null;

  if (request.status === "pending") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
        <Clock className="h-3.5 w-3.5" />
        {t("accessRequest.pending")}
      </span>
    );
  }
  if (request.status === "approved") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400">
        <CheckCircle className="h-3.5 w-3.5" />
        {t("accessRequest.approved")}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400">
      <XCircle className="h-3.5 w-3.5" />
      {t("accessRequest.rejected")}
    </span>
  );
}

export function ViewerDatasetCard({
  dataset,
  existingRequest,
  onRequestSubmitted,
}: {
  dataset: DatasetSummary;
  existingRequest?: AccessRequestResponse;
  onRequestSubmitted?: () => void;
}) {
  const t = useTranslations();
  const needsRequest = RESTRICTED_LEVELS.includes(dataset.sensitivity_level ?? "");

  return (
    <div className="flex flex-col rounded-xl border border-border bg-card p-4 gap-3 hover:shadow-sm transition-shadow">
      {/* Header */}
      <div className="space-y-1 min-w-0">
        <Link
          href={`/catalog/${dataset.id}`}
          className="text-sm font-semibold text-foreground hover:text-primary truncate block leading-tight"
        >
          {dataset.name}
        </Link>
        {dataset.description || dataset.business_description ? (
          <p className="text-xs text-muted-foreground line-clamp-2">
            {dataset.business_description ?? dataset.description}
          </p>
        ) : (
          <p className="text-xs text-muted-foreground/50 italic">No description</p>
        )}
      </div>

      {/* Metadata row */}
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge variant="secondary" className="text-xs">
          {dataset.source_system}
        </Badge>
        <SensitivityBadge value={dataset.sensitivity_level} />
      </div>

      {/* Readiness bar */}
      <ReadinessBar score={dataset.readiness_score} level={dataset.readiness_level} compact />

      {/* Tags */}
      {dataset.tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {dataset.tags.slice(0, 3).map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] bg-muted text-muted-foreground"
            >
              {tag}
            </span>
          ))}
          {dataset.tags.length > 3 && (
            <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] bg-muted text-muted-foreground">
              +{dataset.tags.length - 3}
            </span>
          )}
        </div>
      )}

      {/* Footer actions */}
      <div className="flex items-center justify-between gap-2 pt-1 border-t border-border/60 mt-auto">
        {/* Access status / action */}
        <div className="min-w-0">
          {!needsRequest ? (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400">
              <CheckCircle className="h-3.5 w-3.5" />
              {t("dataset.access.free")}
            </span>
          ) : existingRequest?.status === "rejected" ? (
            <AccessRequestDialog
              datasetId={dataset.id}
              datasetName={dataset.name}
              trigger={
                <Button variant="outline" size="sm" className="h-7 text-xs">
                  {t("accessRequest.requestAgain")}
                </Button>
              }
              onSubmitted={onRequestSubmitted}
            />
          ) : existingRequest ? (
            <AccessStatusChip request={existingRequest} />
          ) : (
            <AccessRequestDialog
              datasetId={dataset.id}
              datasetName={dataset.name}
              trigger={
                <Button variant="outline" size="sm" className="h-7 text-xs">
                  {t("search.card.requestAccess")}
                </Button>
              }
              onSubmitted={onRequestSubmitted}
            />
          )}
        </div>

        <Link href={`/catalog/${dataset.id}`}>
          <Button variant="ghost" size="sm" className="h-7 text-xs shrink-0">
            {t("search.card.viewDetails")}
          </Button>
        </Link>
      </div>
    </div>
  );
}
