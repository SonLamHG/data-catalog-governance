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
          ? "Đã duyệt readiness assessment"
          : "Đã từ chối readiness assessment",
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
        Review readiness
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Review Readiness Assessment</DialogTitle>
          <DialogDescription>
            Trạng thái hiện tại:{" "}
            <span className="font-medium">{currentStatus}</span>. Review KHÔNG tính lại điểm — chỉ cập nhật trạng thái.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label>Quyết định</Label>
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
                <SelectItem value="approved">Duyệt</SelectItem>
                <SelectItem value="rejected">Từ chối</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="read-comment">Ghi chú (tuỳ chọn)</Label>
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
