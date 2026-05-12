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
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { endpoints, type DatasetDetail } from "@/lib/endpoints";
import { useTranslations } from "@/lib/i18n";

export function DatasetEditDialog({
  dataset,
  trigger,
  onSaved,
}: {
  dataset: DatasetDetail;
  trigger: ReactElement;
  onSaved?: () => void;
}) {
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [description, setDescription] = useState(dataset.description ?? "");
  const [status, setStatus] = useState<string>(dataset.status ?? "active");
  const [tags, setTags] = useState(dataset.tags.join(", "));
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit() {
    setSubmitting(true);
    try {
      const tagList = tags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);

      await endpoints.datasets.update(dataset.id, {
        description: description || null,
        status,
        tags: tagList,
      });
      toast.success(t("edit.toast.success"));
      setOpen(false);
      onSaved?.();
    } catch (err) {
      toast.error(t("edit.toast.error"), {
        description: err instanceof Error ? err.message : t("edit.toast.error.unknown"),
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={trigger} />
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("edit.title", { name: dataset.name })}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label htmlFor="desc">{t("edit.desc_label")}</Label>
            <Textarea
              id="desc"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="status">{t("edit.status_label")}</Label>
            <Select
              value={status}
              onValueChange={(v) => setStatus(v ?? "active")}
            >
              <SelectTrigger id="status">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="draft">{t("status.draft")}</SelectItem>
                <SelectItem value="active">{t("status.active")}</SelectItem>
                <SelectItem value="archived">{t("status.archived")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="tags">{t("edit.tags_label")}</Label>
            <Input
              id="tags"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              placeholder="orders, sales, revenue"
            />
          </div>
        </div>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setOpen(false)}
            disabled={submitting}
          >
            {t("edit.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
            {t("edit.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
