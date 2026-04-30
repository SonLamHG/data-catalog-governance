"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { FileSignature, Loader2 } from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type DPIACreateBody,
  type DPIAItem,
  type DPIALegalBasis,
} from "@/lib/endpoints";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

const LEGAL_BASIS_OPTIONS: Array<{ value: DPIALegalBasis; label: string }> = [
  { value: "consent", label: "Consent — Đã có sự đồng ý của data subject" },
  { value: "contract", label: "Contract — Cần thiết để thực thi hợp đồng" },
  {
    value: "legal_obligation",
    label: "Legal obligation — Bắt buộc theo luật",
  },
  { value: "vital_interest", label: "Vital interest — Bảo vệ tính mạng" },
  { value: "public_task", label: "Public task — Nhiệm vụ công" },
  {
    value: "legitimate_interest",
    label: "Legitimate interest — Lợi ích chính đáng",
  },
];

export function DPIADialog({
  datasetId,
  open,
  onOpenChange,
  detectedPiiTypes = [],
}: {
  datasetId: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  detectedPiiTypes?: string[];
}) {
  const qc = useQueryClient();
  const [body, setBody] = useState<DPIACreateBody>(() => ({
    purpose: "",
    legal_basis: "legitimate_interest",
    data_subjects: ["registered_customers"],
    data_categories: detectedPiiTypes,
    risks: "",
    mitigations: "",
    retention_days: 365,
    submit: true,
  }));

  const createMutation = useMutation({
    mutationFn: () => endpoints.dpia.create(datasetId, body),
    onSuccess: () => {
      toast.success("Đã gửi DPIA — chờ DQO duyệt");
      qc.invalidateQueries({ queryKey: ["dpia", datasetId] });
      qc.invalidateQueries({ queryKey: ["readiness-v2"] });
      onOpenChange(false);
    },
    onError: (err: unknown) => {
      const msg = err instanceof ApiError ? String(err.message) : String(err);
      toast.error("Tạo DPIA thất bại", { description: msg });
    },
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileSignature className="size-5 text-primary" />
            Đánh giá tác động bảo vệ dữ liệu (DPIA)
          </DialogTitle>
          <DialogDescription>
            Theo Vietnam PDPD Art.20 / GDPR Art.35. Khi DQO duyệt → veto
            privacy được lift.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 py-2 max-h-[60vh] overflow-auto pr-2">
          {detectedPiiTypes.length > 0 && (
            <div className="rounded-md border border-amber-200 bg-amber-50 dark:border-amber-500/30 dark:bg-amber-500/10 p-2.5 text-xs">
              <div className="font-medium text-amber-900 dark:text-amber-200">
                PII đã phát hiện trên dataset:
              </div>
              <div className="mt-1 font-mono">{detectedPiiTypes.join(", ")}</div>
            </div>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="dpia-purpose">Mục đích xử lý dữ liệu *</Label>
            <Textarea
              id="dpia-purpose"
              rows={3}
              value={body.purpose}
              onChange={(e) => setBody({ ...body, purpose: e.target.value })}
              placeholder="VD: Train model recommendation cho user dựa trên lịch sử mua hàng…"
            />
          </div>

          <div className="space-y-1.5">
            <Label>Cơ sở pháp lý *</Label>
            <Select
              value={body.legal_basis}
              onValueChange={(v) =>
                setBody({ ...body, legal_basis: v as DPIALegalBasis })
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {LEGAL_BASIS_OPTIONS.map((o) => (
                  <SelectItem key={o.value} value={o.value}>
                    {o.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="dpia-subjects">Data subjects (cách nhau dấu phẩy)</Label>
            <Input
              id="dpia-subjects"
              value={(body.data_subjects ?? []).join(", ")}
              onChange={(e) =>
                setBody({
                  ...body,
                  data_subjects: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
              placeholder="registered_customers, employees"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="dpia-risks">Rủi ro</Label>
              <Textarea
                id="dpia-risks"
                rows={3}
                value={body.risks ?? ""}
                onChange={(e) => setBody({ ...body, risks: e.target.value })}
                placeholder="Nguy cơ rò rỉ thông tin liên lạc khi train…"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="dpia-mit">Biện pháp giảm thiểu</Label>
              <Textarea
                id="dpia-mit"
                rows={3}
                value={body.mitigations ?? ""}
                onChange={(e) =>
                  setBody({ ...body, mitigations: e.target.value })
                }
                placeholder="Hash email/phone, retention 6 tháng…"
              />
            </div>
          </div>

          <div className="space-y-1.5 max-w-xs">
            <Label htmlFor="dpia-ret">Thời gian lưu trữ (ngày)</Label>
            <Input
              id="dpia-ret"
              type="number"
              min={1}
              max={3650}
              value={body.retention_days ?? 365}
              onChange={(e) =>
                setBody({
                  ...body,
                  retention_days: parseInt(e.target.value, 10) || null,
                })
              }
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Huỷ
          </Button>
          <Button
            onClick={() => createMutation.mutate()}
            disabled={createMutation.isPending || body.purpose.trim().length < 10}
          >
            {createMutation.isPending && (
              <Loader2 className="size-4 mr-2 animate-spin" />
            )}
            Gửi DPIA
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DPIAListWidget({ items }: { items: DPIAItem[] }) {
  if (items.length === 0) {
    return (
      <div className="text-xs text-muted-foreground">Chưa có DPIA nào.</div>
    );
  }
  return (
    <ul className="space-y-1.5">
      {items.map((d) => (
        <li
          key={d.id}
          className="rounded-md border border-border p-2 bg-muted/20 text-xs"
        >
          <div className="flex items-center gap-2">
            <span
              className={
                "px-1.5 py-0.5 rounded text-[10px] font-medium " +
                (d.status === "approved"
                  ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
                  : d.status === "rejected"
                    ? "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300"
                    : d.status === "submitted"
                      ? "bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300"
                      : "bg-muted text-muted-foreground")
              }
            >
              {d.status}
            </span>
            <span className="font-mono text-[11px] text-muted-foreground">
              #{d.id}
            </span>
            <span className="ml-auto text-[10px] text-muted-foreground">
              {new Date(d.created_at).toLocaleDateString("vi-VN")}
            </span>
          </div>
          <div className="mt-1 text-foreground/90 line-clamp-2">{d.purpose}</div>
          {d.expires_at && (
            <div className="mt-1 text-[10px] text-muted-foreground">
              expires {new Date(d.expires_at).toLocaleDateString("vi-VN")}
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
