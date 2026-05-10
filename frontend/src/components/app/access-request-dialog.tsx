"use client";

import { useState, type ReactElement } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { endpoints, type AccessRequestUrgency } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";

export function AccessRequestDialog({
  datasetId,
  datasetName,
  trigger,
  onSubmitted,
}: {
  datasetId: number;
  datasetName: string;
  trigger: ReactElement;
  onSubmitted?: () => void;
}) {
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [intendedUse, setIntendedUse] = useState("");
  const [urgency, setUrgency] = useState<AccessRequestUrgency>("medium");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit() {
    if (!reason.trim() || !intendedUse.trim()) return;
    setSubmitting(true);
    try {
      await endpoints.accessRequests.create(datasetId, {
        reason: reason.trim(),
        intended_use: intendedUse.trim(),
        urgency,
      });
      toast.success(t("accessRequest.success"));
      setOpen(false);
      setReason("");
      setIntendedUse("");
      setUrgency("medium");
      onSubmitted?.();
    } catch (err: unknown) {
      const status = err instanceof Error && "status" in err ? (err as { status: number }).status : 0;
      if (status === 409) {
        toast.error(t("accessRequest.duplicate"));
      } else {
        toast.error(String(err instanceof Error ? err.message : err));
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={trigger} />
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {t("accessRequest.title").replace("{name}", datasetName)}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-1.5">
            <Label htmlFor="ar-reason">{t("accessRequest.reason")}</Label>
            <Textarea
              id="ar-reason"
              rows={3}
              placeholder={t("accessRequest.reason.placeholder")}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="ar-intended">{t("accessRequest.intendedUse")}</Label>
            <Textarea
              id="ar-intended"
              rows={3}
              placeholder={t("accessRequest.intendedUse.placeholder")}
              value={intendedUse}
              onChange={(e) => setIntendedUse(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="ar-urgency">{t("accessRequest.urgency")}</Label>
            <Select
              value={urgency}
              onValueChange={(v) => setUrgency(v as AccessRequestUrgency)}
            >
              <SelectTrigger id="ar-urgency">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="low">{t("accessRequest.urgency.low")}</SelectItem>
                <SelectItem value="medium">{t("accessRequest.urgency.medium")}</SelectItem>
                <SelectItem value="high">{t("accessRequest.urgency.high")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            {t("accessRequest.cancel")}
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={submitting || !reason.trim() || !intendedUse.trim()}
          >
            {submitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            {submitting ? t("accessRequest.submitting") : t("accessRequest.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
