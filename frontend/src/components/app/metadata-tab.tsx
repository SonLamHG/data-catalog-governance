import { formatDate } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import { useTranslations } from "@/lib/i18n";
import { Sparkles, Download, Wand2, Pencil, Loader2, ChevronDown, ChevronUp, Lock } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import {
  Card,
  CardContent,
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
  canWrite?: boolean;
  accessDenied?: boolean;
}

interface MetadataField {
  key: string;
  value: string | number | boolean | null | undefined;
  isLLMGenerated: boolean;
  section: string;
}

export function MetadataTab({ dataset, onRefetch, canWrite = false, accessDenied = false }: MetadataTabProps) {
  const locale = useI18n((s) => s.locale);
  const t = useTranslations();
  const [enriching, setEnriching] = useState(false);
  const [showEditDialog, setShowEditDialog] = useState(false);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [expandedSections, setExpandedSections] = useState<Set<string>>(
    new Set(["basic", "dublin-core"])
  );

  // Edit form state
  const [editName, setEditName] = useState(dataset.name);
  const [editDescription, setEditDescription] = useState(dataset.description ?? "");
  const [editStatus, setEditStatus] = useState<string>(dataset.status ?? "active");
  const [editTags, setEditTags] = useState(dataset.tags.join(", "));

  // Get LLM-generated fields list
  const llmGeneratedFields = new Set<string>(
    (dataset.enrichment?.full_metadata?.["llm_generated"] as { fields?: string[] } | undefined)?.fields ?? []
  );

  // Check if a field is LLM-generated
  const isFieldLLMGenerated = (fieldPath: string): boolean => {
    return llmGeneratedFields.has(fieldPath);
  };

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

  const [downloadingData, setDownloadingData] = useState(false);
  const handleDownloadData = async () => {
    setDownloadingData(true);
    try {
      const { blobUrl, filename } = await endpoints.datasets.dataDownload(
        dataset.id,
        dataset.slug,
      );
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(blobUrl);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Download failed");
    } finally {
      setDownloadingData(false);
    }
  };

  // Build metadata fields from full bundle
  const buildMetadataFields = (): MetadataField[] => {
    const fields: MetadataField[] = [];

    // Basic metadata
    fields.push(
      { key: "ID", value: dataset.id.toString(), isLLMGenerated: false, section: "basic" },
      { key: "Name", value: dataset.name, isLLMGenerated: false, section: "basic" },
      { key: "Slug", value: dataset.slug, isLLMGenerated: false, section: "basic" },
      { key: "Source System", value: dataset.source_system, isLLMGenerated: false, section: "basic" },
      { key: "Status", value: dataset.status, isLLMGenerated: false, section: "basic" },
      { key: "Owner", value: dataset.owner?.name ?? "—", isLLMGenerated: false, section: "basic" },
      { key: "Tags", value: dataset.tags.length > 0 ? dataset.tags.join(", ") : "—", isLLMGenerated: false, section: "basic" },
      { key: "Technical Description", value: dataset.description ?? "—", isLLMGenerated: false, section: "basic" },
      { key: "Created At", value: formatDate(dataset.created_at, locale), isLLMGenerated: false, section: "basic" },
      { key: "Updated At", value: formatDate(dataset.updated_at, locale), isLLMGenerated: false, section: "basic" },
      { key: "Last Scanned", value: dataset.last_scanned_at ? formatDate(dataset.last_scanned_at, locale) : "—", isLLMGenerated: false, section: "basic" },
      { key: "Last Reviewed", value: dataset.last_reviewed_at ? formatDate(dataset.last_reviewed_at, locale) : "—", isLLMGenerated: false, section: "basic" }
    );

    // Dublin Core metadata
    const dublinCore = dataset.enrichment?.full_metadata?.dublin_core;
    if (dublinCore) {
      Object.entries(dublinCore).forEach(([key, value]) => {
        if (value) {
          const fieldPath = `dublin_core.${key}`;
          fields.push({
            key: key.charAt(0).toUpperCase() + key.slice(1).replace(/_/g, " "),
            value: value,
            isLLMGenerated: isFieldLLMGenerated(fieldPath),
            section: "dublin-core",
          });
        }
      });
    }

    // ISO 11179 metadata
    const iso11179 = dataset.enrichment?.full_metadata?.iso_11179_elements;
    if (iso11179 && Array.isArray(iso11179)) {
      iso11179.forEach((element: Record<string, string | undefined>, idx: number) => {
        const fieldPath = `iso_11179_elements.${idx}`;
        fields.push({
          key: element.name || `Element ${idx + 1}`,
          value: element.definition || "—",
          isLLMGenerated: isFieldLLMGenerated(fieldPath),
          section: "iso-11179",
        });
      });
    }

    // Quality notes
    const qualityNotes = dataset.enrichment?.full_metadata?.quality_notes;
    if (qualityNotes && Array.isArray(qualityNotes)) {
      qualityNotes.forEach((note: string, idx: number) => {
        const fieldPath = `quality_notes.${idx}`;
        fields.push({
          key: `Quality Note ${idx + 1}`,
          value: note,
          isLLMGenerated: isFieldLLMGenerated(fieldPath),
          section: "quality-notes",
        });
      });
    }

    return fields;
  };

  const allFields = buildMetadataFields();
  const sections = new Map<string, MetadataField[]>();

  allFields.forEach((field) => {
    if (!sections.has(field.section)) {
      sections.set(field.section, []);
    }
    sections.get(field.section)!.push(field);
  });

  const toggleSection = (section: string) => {
    const newExpanded = new Set(expandedSections);
    if (newExpanded.has(section)) {
      newExpanded.delete(section);
    } else {
      newExpanded.add(section);
    }
    setExpandedSections(newExpanded);
  };

  const sectionLabels: Record<string, string> = {
    "basic": "Basic Metadata",
    "dublin-core": "Dublin Core",
    "iso-11179": "ISO 11179 Elements",
    "quality-notes": "Quality Notes",
  };

  if (accessDenied) {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-3 text-muted-foreground">
        <Lock className="size-8 opacity-30" />
        <p className="text-sm">{t("detail.locked.metadata")}</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header with Action Buttons */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-lg font-semibold">Metadata</h2>
        <div className="flex gap-2">
          {canWrite && (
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
          )}
          {canWrite && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowEditDialog(true)}
              className="gap-2"
            >
              <Pencil className="size-4" />
              Edit Metadata
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={handleDownloadMetadata}
            className="gap-2"
          >
            <Download className="size-4" />
            Download JSON
          </Button>
          {!dataset.access_denied && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleDownloadData}
              disabled={downloadingData}
              className="gap-2"
            >
              {downloadingData ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Download className="size-4" />
              )}
              Download Data (CSV)
            </Button>
          )}
        </div>
      </div>

      {/* Unified Metadata Display with Sections */}
      <div className="space-y-4">
        {Array.from(sections.entries()).map(([sectionKey, fields]) => (
          <Card key={sectionKey}>
            <div
              className="flex items-center justify-between p-4 cursor-pointer hover:bg-muted/50 transition-colors"
              onClick={() => toggleSection(sectionKey)}
            >
              <h3 className="text-sm font-semibold flex items-center gap-2">
                {sectionLabels[sectionKey] || sectionKey}
                {fields.some((f) => f.isLLMGenerated) && (
                  <Badge variant="secondary" className="text-[10px] font-normal bg-purple-100 text-purple-700 border-purple-200 dark:bg-purple-500/15 dark:text-purple-300 dark:border-purple-500/30">
                    LLM Generated
                  </Badge>
                )}
              </h3>
              <div>
                {expandedSections.has(sectionKey) ? (
                  <ChevronUp className="size-4" />
                ) : (
                  <ChevronDown className="size-4" />
                )}
              </div>
            </div>

            {expandedSections.has(sectionKey) && (
              <CardContent className="pt-0">
                <div className="bg-muted/20 rounded-lg border border-border overflow-hidden">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-1/3">Field</TableHead>
                        <TableHead>Value</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {fields.map((field, idx) => (
                        <TableRow key={`${sectionKey}-${idx}`}>
                          <TableCell className="font-medium text-sm text-foreground/80">
                            <div className="flex items-center gap-2">
                              <span>{field.key}</span>
                              {field.isLLMGenerated && (
                                <Sparkles className="size-3.5 text-purple-500 dark:text-purple-400" />
                              )}
                            </div>
                          </TableCell>
                          <TableCell className="text-sm">
                            {typeof field.value === "string"
                              ? field.value
                              : JSON.stringify(field.value)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </CardContent>
            )}
          </Card>
        ))}
      </div>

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
                  <SelectItem value="draft">{t("status.draft")}</SelectItem>
                  <SelectItem value="active">{t("status.active")}</SelectItem>
                  <SelectItem value="archived">{t("status.archived")}</SelectItem>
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
