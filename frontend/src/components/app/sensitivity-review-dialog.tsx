"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { endpoints } from "@/lib/endpoints";
import { getSensitivityLabel } from "@/lib/format";
import { useTranslations } from "@/lib/i18n";

type SensitivityLabel = "public" | "internal" | "confidential" | "restricted";
const LABELS: SensitivityLabel[] = [
  "public",
  "internal",
  "confidential",
  "restricted",
];

function confidenceTone(c: number) {
  if (c >= 0.8) return "text-emerald-600 dark:text-emerald-400";
  if (c >= 0.7) return "text-amber-600 dark:text-amber-400";
  return "text-red-600 dark:text-red-400";
}

export function SensitivityReviewDialog({
  datasetId,
  classificationId,
  currentLabel,
  confidence,
  explanation,
  evidence,
  modelVersion,
  promptVersion,
  onDone,
}: {
  datasetId: number;
  classificationId: number;
  currentLabel: string;
  confidence?: number;
  explanation?: string;
  evidence?: string[];
  modelVersion?: string;
  promptVersion?: string;
  onDone?: () => void;
}) {
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [decision, setDecision] = useState<"approved" | "rejected">("approved");
  const [override, setOverride] = useState<SensitivityLabel | "keep">("keep");
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Reject can't carry an override label — rejection just discards the AI
  // call and leaves the dataset for re-classification. Force-clear it when
  // the user flips to Reject so we don't quietly send stale state.
  function onDecisionChange(next: "approved" | "rejected") {
    setDecision(next);
    if (next === "rejected") setOverride("keep");
  }

  async function handleSubmit() {
    setSubmitting(true);
    try {
      await endpoints.sensitivity.review(datasetId, {
        classification_id: classificationId,
        review_status: decision,
        override_label:
          decision === "approved" && override !== "keep" ? override : undefined,
        comment: comment || undefined,
      });
      const toastKey =
        decision === "rejected"
          ? "sensitivity_review.toast.rejected"
          : override === "keep"
            ? "sensitivity_review.toast.approved"
            : null;
      toast.success(
        toastKey
          ? t(toastKey)
          : t("sensitivity_review.toast.override", { label: getSensitivityLabel(override, t) }),
        {
          description: t("sensitivity_review.toast.reassess"),
        },
      );
      setOpen(false);
      onDone?.();
    } catch (err) {
      toast.error(t("sensitivity_review.toast.error"), {
        description: err instanceof Error ? err.message : t("sensitivity_review.toast.error.unknown"),
      });
    } finally {
      setSubmitting(false);
    }
  }

  const hasEvidence = (evidence?.length ?? 0) > 0;
  const hasAiContext = explanation || hasEvidence || typeof confidence === "number";

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" size="sm" />}>
        {t("sensitivity_review.trigger")}
      </DialogTrigger>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("sensitivity_review.title")}</DialogTitle>
          <DialogDescription>
            {t("sensitivity_review.desc", { label: getSensitivityLabel(currentLabel, t) })}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {hasAiContext && (
            <div className="rounded-md border bg-muted/40 p-3 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  {t("sensitivity_review.ai_assessment")}
                </span>
                {typeof confidence === "number" && (
                  <span
                    className={`font-mono text-xs font-medium ${confidenceTone(confidence)}`}
                    title={t("sensitivity_review.confidence_label")}
                  >
                    {t("sensitivity_review.confidence_label")}:{" "}
                    {(confidence * 100).toFixed(0)}%
                  </span>
                )}
              </div>

              {explanation && (
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mb-1">
                    {t("sensitivity_review.explanation_label")}
                  </div>
                  <p className="text-sm leading-relaxed">{explanation}</p>
                </div>
              )}

              {hasEvidence && (
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mb-1">
                    {t("sensitivity_review.evidence_label")}
                  </div>
                  <ul className="text-sm space-y-1">
                    {evidence!.map((e, i) => (
                      <li key={i} className="flex gap-2">
                        <span className="text-muted-foreground/70 shrink-0">•</span>
                        <span>{e}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {(modelVersion || promptVersion) && (
                <div className="text-[11px] text-muted-foreground/80 font-mono pt-1 border-t border-border/50">
                  {modelVersion && <span>model: {modelVersion}</span>}
                  {modelVersion && promptVersion && <span> · </span>}
                  {promptVersion && <span>prompt: {promptVersion}</span>}
                </div>
              )}
            </div>
          )}

          <div className="space-y-2">
            <Label>{t("sensitivity_review.decision")}</Label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => onDecisionChange("approved")}
                className={`flex-1 px-3 py-2 rounded-md border text-sm font-medium transition-colors ${
                  decision === "approved"
                    ? "border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-900/20 dark:text-emerald-400"
                    : "border-border bg-background hover:bg-muted"
                }`}
              >
                {t("sensitivity_review.approve")}
              </button>
              <button
                type="button"
                onClick={() => onDecisionChange("rejected")}
                className={`flex-1 px-3 py-2 rounded-md border text-sm font-medium transition-colors ${
                  decision === "rejected"
                    ? "border-red-500 bg-red-50 text-red-700 dark:bg-red-900/20 dark:text-red-400"
                    : "border-border bg-background hover:bg-muted"
                }`}
              >
                {t("sensitivity_review.reject")}
              </button>
            </div>
          </div>

          {decision === "approved" && (
            <div className="space-y-2">
              <Label>{t("sensitivity_review.override")}</Label>
              <Select
                value={override}
                onValueChange={(v) => setOverride(v as SensitivityLabel | "keep")}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="keep">{t("sensitivity_review.keep")}</SelectItem>
                  {LABELS.filter((l) => l !== currentLabel).map((l) => (
                    <SelectItem key={l} value={l}>
                      {getSensitivityLabel(l, t)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          <div className="space-y-2">
            <Label htmlFor="comment">{t("sensitivity_review.comment")}</Label>
            <Textarea
              id="comment"
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder={t("sensitivity_review.comment.placeholder")}
            />
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setOpen(false)}
            disabled={submitting}
          >
            {t("sensitivity_review.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
            {t("sensitivity_review.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
