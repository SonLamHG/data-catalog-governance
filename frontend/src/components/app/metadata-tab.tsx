import { formatDate } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import { useTranslations } from "@/lib/i18n";
import { Sparkles, Download, Wand2, Pencil, Loader2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { endpoints } from "@/lib/endpoints";
import type { DatasetDetail } from "@/lib/endpoints";

interface MetadataTabProps {
  dataset: DatasetDetail;
  onRefetch?: () => Promise<void>;
}

export function MetadataTab({ dataset, onRefetch }: MetadataTabProps) {
  const locale = useI18n((s) => s.locale);
  const t = useTranslations();
  const [enriching, setEnriching] = useState(false);
  const [showEditDialog, setShowEditDialog] = useState(false);
  const [editSubmitting, setEditSubmitting] = useState(false);

  // Edit form state
  const [editName, setEditName] = useState(dataset.name);
  const [editDescription, setEditDescription] = useState(dataset.description ?? "");
  const [editStatus, setEditStatus] = useState<string>(dataset.status ?? "active");
  const [editTags, setEditTags] = useState(dataset.tags.join(", "));

  // Handle enrich metadata
  const handleEnrichMetadata = async () => {
    setEnriching(true);
    try {
      await endpoints.datasets.enrich(dataset.id);
      toast.success(t("metadata.enrich.success"));
      if (onRefetch) {
        await onRefetch();
      }
    } catch (err) {
      toast.error(t("metadata.enrich.error"), {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setEnriching(false);
    }
  };

  // Handle edit metadata submit
  const handleEditMetadata = async () => {
    setEditSubmitting(true);
    try {
      const tagList = editTags
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean);

      await endpoints.datasets.update(dataset.id, {
        name: editName || null,
        description: editDescription || null,
        status: editStatus,
        tags: tagList,
      });
      toast.success(t("edit.toast.success"));
      setShowEditDialog(false);
      if (onRefetch) {
        await onRefetch();
      }
    } catch (err) {
      toast.error(t("edit.toast.error"), {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setEditSubmitting(false);
    }
  };

  // Extracted Metadata
  const extractedMetadata = [
    { key: "ID", value: dataset.id.toString() },
    { key: "Name", value: dataset.name },
    { key: "Slug", value: dataset.slug },
    { key: "Source System", value: dataset.source_system },
    { key: "Status", value: dataset.status },
    { key: "Owner", value: dataset.owner?.name ?? "—" },
    { key: "Tags", value: dataset.tags.length > 0 ? dataset.tags.join(", ") : "—" },
    { key: "Technical Description", value: dataset.description ?? "—" },
    { key: "Created At", value: formatDate(dataset.created_at, locale) },
    { key: "Updated At", value: formatDate(dataset.updated_at, locale) },
    { key: "Last Scanned", value: dataset.last_scanned_at ? formatDate(dataset.last_scanned_at, locale) : "—" },
    { key: "Last Reviewed", value: dataset.last_reviewed_at ? formatDate(dataset.last_reviewed_at, locale) : "—" },
  ];

  // LLM Generated Metadata
  const llmGeneratedMetadata = dataset.enrichment ? [
    {
      key: "Business Description",
      value: dataset.enrichment.business_description ?? "—",
      isLLMGenerated: true,
    },
    {
      key: "Use Case Summary",
      value: dataset.enrichment.use_case_summary ?? "—",
      isLLMGenerated: true,
    },
    {
      key: "Suggested Owner Team",
      value: dataset.enrichment.suggested_owner_team ?? "—",
      isLLMGenerated: true,
    },
    {
      key: "Suggested Tags",
      value: dataset.enrichment.tags && dataset.enrichment.tags.length > 0
        ? dataset.enrichment.tags.join(", ")
        : "—",
      isLLMGenerated: true,
    },
  ] : [];

  // Handle download JSON metadata
  const handleDownloadMetadata = () => {
    const metadataUrl = `/api/datasets/${dataset.id}/metadata.json`;
    const link = document.createElement("a");
    link.href = metadataUrl;
    link.download = `${dataset.slug}-metadata.json`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-6">
      {/* Header with Action Buttons */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-lg font-semibold">Metadata</h2>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleEnrichMetadata}
            disabled={enriching}
            className="gap-2"
          >
            {enriching ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Wand2 className="size-4" />
            )}
            {enriching ? "Enriching..." : "Enrich Metadata"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowEditDialog(true)}
            className="gap-2"
          >
            <Pencil className="size-4" />
            Edit Metadata
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={handleDownloadMetadata}
            className="gap-2"
          >
            <Download className="size-4" />
            Download JSON
          </Button>
        </div>
      </div>

      {/* Extracted Metadata */}
      <div>
        <h3 className="text-sm font-semibold mb-3">Extracted Metadata</h3>
        <div className="bg-card rounded-xl border border-border overflow-hidden shadow-sm">
          <Table zebra>
            <TableHeader sticky>
              <TableRow>
                <TableHead className="w-1/3">Field</TableHead>
                <TableHead>Value</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {extractedMetadata.map((item) => (
                <TableRow key={item.key}>
                  <TableCell className="font-medium text-sm text-foreground/80">
                    {item.key}
                  </TableCell>
                  <TableCell className="text-sm">
                    {item.value}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>

      {/* LLM Generated Metadata */}
      {llmGeneratedMetadata.length > 0 ? (
        <div>
          <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
            <span>AI-Generated Metadata</span>
            <Badge variant="secondary" className="text-[10px] font-normal bg-purple-100 text-purple-700 border-purple-200 dark:bg-purple-500/15 dark:text-purple-300 dark:border-purple-500/30">
              LLM Generated
            </Badge>
          </h3>
          <div className="space-y-3">
            {llmGeneratedMetadata.map((item) => (
              <Card key={item.key}>
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-sm flex items-center gap-2">
                      {item.key}
                      {item.isLLMGenerated && (
                        <Sparkles className="size-3.5 text-purple-500 dark:text-purple-400" />
                      )}
                    </CardTitle>
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="text-sm text-foreground/80 leading-relaxed">
                    {item.value}
                  </p>
                </CardContent>
              </Card>
            ))}
            {dataset.enrichment && (
              <div className="text-xs text-muted-foreground pt-2">
                Generated: {formatDate(dataset.enrichment.enriched_at, locale)} · Model: {dataset.enrichment.model_version}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div>
          <h3 className="text-sm font-semibold mb-3">AI-Generated Metadata</h3>
          <Card>
            <CardContent className="py-6 text-center text-muted-foreground">
              No AI-generated metadata available yet. Run enrichment to generate.
            </CardContent>
          </Card>
        </div>
      )}

      {/* Full Metadata JSON Preview (if enrichment exists) */}
      {dataset.enrichment?.full_metadata && (
        <div>
          <h3 className="text-sm font-semibold mb-3">Complete Enrichment Data</h3>
          <Card>
            <CardContent className="pt-6">
              <pre className="text-xs bg-muted p-4 rounded-lg overflow-auto max-h-64 font-mono">
                {JSON.stringify(dataset.enrichment.full_metadata, null, 2)}
              </pre>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Edit Metadata Dialog */}
      <Dialog open={showEditDialog} onOpenChange={setShowEditDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("edit.title", { name: dataset.name })}</DialogTitle>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label htmlFor="edit-name">Name</Label>
              <Input
                id="edit-name"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="edit-desc">{t("edit.desc_label")}</Label>
              <Textarea
                id="edit-desc"
                rows={3}
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="edit-status">{t("edit.status_label")}</Label>
              <Select
                value={editStatus}
                onValueChange={(v) => setEditStatus(v ?? "active")}
              >
                <SelectTrigger id="edit-status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="draft">draft</SelectItem>
                  <SelectItem value="active">active</SelectItem>
                  <SelectItem value="archived">archived</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="edit-tags">{t("edit.tags_label")}</Label>
              <Input
                id="edit-tags"
                value={editTags}
                onChange={(e) => setEditTags(e.target.value)}
                placeholder="orders, sales, revenue"
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowEditDialog(false)}
              disabled={editSubmitting}
            >
              {t("edit.cancel")}
            </Button>
            <Button onClick={handleEditMetadata} disabled={editSubmitting}>
              {editSubmitting && <Loader2 className="size-4 mr-2 animate-spin" />}
              {t("edit.save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
