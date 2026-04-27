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
import { SENSITIVITY_LABEL_VI } from "@/lib/format";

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
          ? `Đã ${decision === "approved" ? "duyệt" : "từ chối"} classification`
          : `Đã override sang ${SENSITIVITY_LABEL_VI[override] ?? override}`,
        {
          description: "Readiness đã được re-assess tự động.",
        },
      );
      setOpen(false);
      onDone?.();
    } catch (err) {
      toast.error("Lỗi khi review", {
        description: err instanceof Error ? err.message : "Không xác định",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" size="sm" />}>
        Review sensitivity
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Review Sensitivity Classification</DialogTitle>
          <DialogDescription>
            Label hiện tại:{" "}
            <span className="font-medium">
              {SENSITIVITY_LABEL_VI[currentLabel] ?? currentLabel}
            </span>
            . Override sẽ kéo theo readiness được chấm lại.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label>Quyết định</Label>
            <Select
              value={decision}
              onValueChange={(v) => setDecision(v as ReviewStatus)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="approved">Duyệt</SelectItem>
                <SelectItem value="rejected">Từ chối</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label>Override label (nếu không đồng ý với AI)</Label>
            <Select
              value={override}
              onValueChange={(v) => setOverride(v as SensitivityLabel | "keep")}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="keep">Giữ nguyên</SelectItem>
                {LABELS.filter((l) => l !== currentLabel).map((l) => (
                  <SelectItem key={l} value={l}>
                    {SENSITIVITY_LABEL_VI[l]} ({l})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="comment">Ghi chú (tuỳ chọn)</Label>
            <Textarea
              id="comment"
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="VD: Theo PDPA, date_of_birth cần bảo vệ cao hơn..."
            />
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setOpen(false)}
            disabled={submitting}
          >
            Huỷ
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
            Gửi review
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
