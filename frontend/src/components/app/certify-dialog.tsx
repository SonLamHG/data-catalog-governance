"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Award, Check, Download, Loader2, Lock, X } from "lucide-react";
import { API_BASE_URL, API_PREFIX } from "@/lib/config";
import { ApiError } from "@/lib/api";
import { endpoints, type ReadinessV2Assessment } from "@/lib/endpoints";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { TierBadge } from "@/components/app/tier-badge";
import { getStoredToken } from "@/lib/auth";

type CertifyDialogProps = {
  datasetId: number;
  assessment: ReadinessV2Assessment;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export function CertifyDialog({
  datasetId,
  assessment,
  open,
  onOpenChange,
}: CertifyDialogProps) {
  const qc = useQueryClient();
  const [targetTier, setTargetTier] = useState(assessment.tier);
  const [notes, setNotes] = useState("");
  const [confirmed, setConfirmed] = useState(false);

  // Reset state when dialog re-opens for a new assessment.
  useEffect(() => {
    if (open) {
      setTargetTier(assessment.tier);
      setNotes("");
      setConfirmed(false);
    }
  }, [open, assessment.tier]);

  const eligibilityQuery = useQuery({
    queryKey: ["cert-eligibility", datasetId, targetTier],
    queryFn: () => endpoints.readinessV2.certEligibility(datasetId, targetTier),
    enabled: open && targetTier > 0,
  });

  const certifyMutation = useMutation({
    mutationFn: () =>
      endpoints.readinessV2.certify(assessment.id, targetTier, notes || undefined),
    onSuccess: () => {
      toast.success(`Đã cấp chứng chỉ Tier ${targetTier}`);
      qc.invalidateQueries({ queryKey: ["readiness-v2"] });
      onOpenChange(false);
    },
    onError: (err: unknown) => {
      const msg = err instanceof ApiError ? String(err.message) : "Lỗi không xác định";
      toast.error("Cấp chứng chỉ thất bại", { description: msg });
    },
  });

  const elig = eligibilityQuery.data;
  const allowed = elig?.allowed ?? false;
  const cantCertifyReason =
    assessment.tier < 1
      ? `Assessment đang ở T0 (score thấp hoặc hard-veto đang active) — không thể cấp chứng chỉ. Hãy xử lý measure failing rồi re-assess.`
      : targetTier < 1
        ? "Chưa chọn target tier"
        : assessment.state !== "reviewing"
          ? `Assessment phải ở trạng thái 'reviewing' trước khi certify (hiện tại: ${assessment.state})`
          : !confirmed
            ? "Phải tích checkbox xác nhận trước khi cấp"
            : !allowed
              ? elig?.reason ?? "Đang kiểm tra quyền…"
              : null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Award className="size-5 text-primary" />
            Cấp chứng chỉ AI-Readiness
          </DialogTitle>
          <DialogDescription>
            Chứng chỉ có hiệu lực theo SLA của sensitivity (public 12mo, internal 6mo,
            confidential 3mo, restricted 1mo). Hết hạn sẽ tự auto-expire.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* Tier picker */}
          <div className="space-y-2">
            <Label>Target tier</Label>
            <div className="flex gap-2">
              {[1, 2, 3, 4, 5].map((t) => (
                <button
                  key={t}
                  type="button"
                  disabled={t > assessment.tier}
                  onClick={() => setTargetTier(t)}
                  className="data-[active=true]:ring-2 data-[active=true]:ring-primary disabled:opacity-30 disabled:cursor-not-allowed rounded-full transition"
                  data-active={targetTier === t}
                  title={
                    t > assessment.tier
                      ? `Tier ${t} vượt computed tier (${assessment.tier})`
                      : `Cấp Tier ${t}`
                  }
                >
                  <TierBadge tier={t} size="md" showLabel={false} />
                </button>
              ))}
            </div>
            <p className="text-[11px] text-muted-foreground">
              Tối đa = computed tier ({assessment.tier}). Không được cấp cao hơn.
            </p>
          </div>

          {/* Eligibility status */}
          <div
            className={
              "rounded-md border p-3 text-sm " +
              (allowed
                ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300"
                : "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300")
            }
          >
            {eligibilityQuery.isLoading ? (
              <span className="flex items-center gap-2">
                <Loader2 className="size-4 animate-spin" /> Đang kiểm tra quyền...
              </span>
            ) : (
              <span className="flex items-start gap-2">
                {allowed ? (
                  <Check className="size-4 mt-0.5 shrink-0" />
                ) : (
                  <Lock className="size-4 mt-0.5 shrink-0" />
                )}
                <span>
                  {elig?.reason ?? "—"}
                  {elig?.required_roles && elig.required_roles.length > 0 && (
                    <div className="text-[11px] mt-1 opacity-90">
                      Yêu cầu role: <span className="font-mono">{elig.required_roles.join(" + ")}</span>
                    </div>
                  )}
                </span>
              </span>
            )}
          </div>

          {/* Notes */}
          <div className="space-y-2">
            <Label htmlFor="cert-notes">Ghi chú (tuỳ chọn)</Label>
            <Textarea
              id="cert-notes"
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Lý do/căn cứ cấp..."
            />
          </div>

          {/* Confirm checklist */}
          <label className="flex items-start gap-2 text-sm cursor-pointer select-none">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              className="mt-0.5 size-4 accent-primary"
            />
            <span>
              Tôi xác nhận đã review tất cả 5 pillars và hiểu rõ trách nhiệm khi cấp
              chứng chỉ này. Hết hạn auto-downgrade và tạo violation.
            </span>
          </label>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={certifyMutation.isPending}
          >
            <X className="size-4 mr-1.5" /> Huỷ
          </Button>
          <Button
            onClick={() => certifyMutation.mutate()}
            disabled={
              !!cantCertifyReason ||
              certifyMutation.isPending ||
              eligibilityQuery.isLoading
            }
            title={cantCertifyReason ?? undefined}
          >
            {certifyMutation.isPending && (
              <Loader2 className="size-4 mr-1.5 animate-spin" />
            )}
            <Award className="size-4 mr-1.5" />
            Cấp chứng chỉ Tier {targetTier}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Helper: build the absolute URL for downloading the cert PDF. */
export function buildCertificateDownloadUrl(assessmentId: number): string {
  return `${API_BASE_URL}${API_PREFIX}/readiness/assessments/${assessmentId}/certificate.pdf`;
}

/** Trigger a download of the cert PDF using fetch + blob (so we can pass auth header). */
export async function downloadCertificate(assessmentId: number, filename: string) {
  const token = getStoredToken();
  if (!token) {
    toast.error("Không có token đăng nhập");
    return;
  }
  try {
    const res = await fetch(buildCertificateDownloadUrl(assessmentId), {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    toast.error("Tải PDF thất bại", {
      description: err instanceof Error ? err.message : String(err),
    });
  }
}

/** Reusable button that downloads the cert PDF. */
export function DownloadCertButton({
  assessmentId,
  filename,
  disabled,
}: {
  assessmentId: number;
  filename: string;
  disabled?: boolean;
}) {
  return (
    <Button
      size="sm"
      variant="outline"
      disabled={disabled}
      onClick={() => downloadCertificate(assessmentId, filename)}
    >
      <Download className="size-3.5 mr-1.5" />
      Tải PDF chứng chỉ
    </Button>
  );
}
