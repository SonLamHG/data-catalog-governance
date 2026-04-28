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
type ReviewStatus = "approved" | "rejected";

const LABELS: SensitivityLabel[] = [
  "public",
  "internal",
  "confidential",
  "restricted",
];

export function SensitivityReviewDialog({
  datasetId,
  classificationId,
  currentLabel,
  onDone,
}: {
  datasetId: number;
  classificationId: number;
  currentLabel: string;
  onDone?: () => void;
}) {
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [decision, setDecision] = useState<ReviewStatus>("approved");
  const [override, setOverride] = useState<SensitivityLabel | "keep">("keep");
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit() {
    setSubmitting(true);
    try {
      await endpoints.sensitivity.review(datasetId, {
        classification_id: classificationId,
        review_status: decision,
        override_label: override === "keep" ? undefined : override,
        comment: comment || undefined,
      });
      toast.success(
        override === "keep"
          ? decision === "approved"
            ? t("sensitivity_review.toast.approved")
            : t("sensitivity_review.toast.rejected")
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

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" size="sm" />}>
        {t("sensitivity_review.trigger")}
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("sensitivity_review.title")}</DialogTitle>
          <DialogDescription>
            {t("sensitivity_review.desc", { label: getSensitivityLabel(currentLabel, t) })}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label>{t("sensitivity_review.decision")}</Label>
            <Select
              value={decision}
              onValueChange={(v) => setDecision(v as ReviewStatus)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="approved">{t("sensitivity_review.approve")}</SelectItem>
                <SelectItem value="rejected">{t("sensitivity_review.reject")}</SelectItem>
              </SelectContent>
            </Select>
          </div>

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
                    {getSensitivityLabel(l, t)} ({l})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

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
