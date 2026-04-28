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
import { useTranslations } from "@/lib/i18n";

export function ReadinessReviewDialog({
  datasetId,
  assessmentId,
  currentStatus,
  onDone,
}: {
  datasetId: number;
  assessmentId: number;
  currentStatus: string;
  onDone?: () => void;
}) {
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [decision, setDecision] = useState<"approved" | "rejected">("approved");
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit() {
    setSubmitting(true);
    try {
      await endpoints.readiness.review(datasetId, {
        assessment_id: assessmentId,
        review_status: decision,
        comment: comment || undefined,
      });
      toast.success(
        decision === "approved"
          ? t("readiness_review.toast.approved")
          : t("readiness_review.toast.rejected"),
      );
      setOpen(false);
      onDone?.();
    } catch (err) {
      toast.error(t("readiness_review.toast.error"), {
        description: err instanceof Error ? err.message : t("readiness_review.toast.error.unknown"),
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" size="sm" />}>
        {t("readiness_review.trigger")}
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("readiness_review.title")}</DialogTitle>
          <DialogDescription>
            {t("readiness_review.desc", { status: currentStatus })}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label>{t("readiness_review.decision")}</Label>
            <Select
              value={decision}
              onValueChange={(v) =>
                setDecision(v as "approved" | "rejected")
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="approved">{t("readiness_review.approve")}</SelectItem>
                <SelectItem value="rejected">{t("readiness_review.reject")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="read-comment">{t("readiness_review.comment")}</Label>
            <Textarea
              id="read-comment"
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </div>
        </div>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setOpen(false)}
            disabled={submitting}
          >
            {t("readiness_review.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
            {t("readiness_review.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
