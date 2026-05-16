"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  FileText,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  endpoints,
  type ImportJobResult,
  type UploadCsvResponse,
} from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AutoScoreProgress } from "@/components/app/auto-score-progress";
import { cn } from "@/lib/utils";

const MAX_SIZE = 10 * 1024 * 1024;
const UPLOAD_DATA_MAX_SIZE = 50 * 1024 * 1024; // matches CSV connector cap
const ACCEPT = ".csv,text/csv";

// Sample templates for the legacy datasets+columns CSV format. Generated
// client-side (no backend roundtrip) — small enough to keep inline, and
// guarantees a downloadable file even when offline. BOM-prefixed for the
// same reason the export endpoint does it: Excel-on-Windows UTF-8 default.
const SAMPLE_TEMPLATES: Record<"datasets" | "columns", string> = {
  datasets:
    "\ufeffdataset_name,source_system,description,owner_team,tags,refresh_frequency,row_count_estimate,last_updated\n" +
    "ecom_orders,OMS,Bảng đơn hàng e-commerce,commerce-ops,orders|sales,daily,150000,2026-05-08\n" +
    "customer_profiles,CRM,Hồ sơ khách hàng đã từng mua,crm-team,customer|profile,weekly,52000,2026-05-01\n",
  columns:
    "\ufeffdataset_name,column_name,data_type,nullable,description\n" +
    "ecom_orders,order_id,int8,false,Khóa chính đơn hàng\n" +
    "ecom_orders,customer_id,int8,false,FK đến customer_profiles\n" +
    "ecom_orders,total_amount,numeric,true,Tổng giá trị đơn (VND)\n" +
    "customer_profiles,customer_id,int8,false,Khóa chính khách hàng\n" +
    "customer_profiles,email,text,true,Email — PII\n",
};

function downloadSampleTemplate(kind: "datasets" | "columns") {
  const blob = new Blob([SAMPLE_TEMPLATES[kind]], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${kind}-sample.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ImportPage() {
  const t = useTranslations();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canImport = userRoles.some((r) =>
    ["admin", "data_steward"].includes(r),
  );

  const [datasetsFile, setDatasetsFile] = useState<File | null>(null);
  const [columnsFile, setColumnsFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportJobResult | null>(null);
  const [showLegacy, setShowLegacy] = useState(false);

  const mutation = useMutation({
    mutationFn: ({ d, c }: { d: File; c: File }) =>
      endpoints.imports.create(d, c),
    onSuccess: (job) => {
      setResult(job);
      const errCount = job.errors?.length ?? 0;
      if (job.status === "completed" && errCount === 0) {
        toast.success(
          t("import.toast.success", { processed: job.processed_rows, total: job.total_rows }),
        );
      } else if (job.status === "completed") {
        toast.warning(t("import.toast.warning", { count: errCount }), {
          description: "Xem chi tiết bên dưới",
        });
      } else {
        toast.error(t("import.toast.error"), {
          description: "Xem chi tiết lỗi bên dưới",
        });
      }
    },
    onError: (err: Error) => {
      toast.error(t("import.toast.send_error"), {
        description: err.message,
      });
    },
  });

  function handleSubmit() {
    if (!datasetsFile || !columnsFile) {
      toast.error(t("import.need_both"));
      return;
    }
    mutation.mutate({ d: datasetsFile, c: columnsFile });
  }

  function reset() {
    setDatasetsFile(null);
    setColumnsFile(null);
    setResult(null);
  }

  if (!canImport) {
    return (
      <div className="p-6 max-w-2xl mx-auto w-full">
        <Card>
          <CardContent className="p-6 text-sm text-foreground/80">
            {t("import.no_permission")}
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6 max-w-3xl mx-auto w-full">
      <div className="flex items-center justify-between gap-3">
        <h1 className="font-heading text-xl font-semibold tracking-tight">
          {t("import.title")}
        </h1>
        <button
          type="button"
          onClick={() => setShowLegacy((v) => !v)}
          className="text-xs text-muted-foreground hover:text-foreground underline-offset-4 hover:underline shrink-0"
        >
          {showLegacy ? t("import.legacy.hide") : t("import.legacy.show")}
        </button>
      </div>

      <Tabs defaultValue="upload">
        <TabsList>
          <TabsTrigger value="upload">{t("import.tab.upload")}</TabsTrigger>
          <TabsTrigger value="bulk">{t("import.tab.bulk")}</TabsTrigger>
          {showLegacy && (
            <TabsTrigger value="legacy">{t("import.tab.legacy")}</TabsTrigger>
          )}
        </TabsList>

        <TabsContent value="upload" className="pt-4">
          <UploadAsDatasetPanel t={t} />
        </TabsContent>

        <TabsContent value="bulk" className="pt-4">
          <BulkEditPanel t={t} />
        </TabsContent>

        {showLegacy && (
        <TabsContent value="legacy" className="pt-4 space-y-4">
          <p className="text-xs text-muted-foreground">
            {t("import.legacy.warning")}
          </p>
          <Card>
            <CardHeader className="flex-row items-center justify-between gap-3 space-y-0">
              <CardTitle className="text-base">{t("import.upload.title")}</CardTitle>
              <div className="flex gap-1 shrink-0">
                <button
                  type="button"
                  onClick={() => downloadSampleTemplate("datasets")}
                  className="text-xs text-muted-foreground hover:text-foreground underline-offset-4 hover:underline px-2"
                >
                  datasets.csv
                </button>
                <span className="text-xs text-muted-foreground/50">·</span>
                <button
                  type="button"
                  onClick={() => downloadSampleTemplate("columns")}
                  className="text-xs text-muted-foreground hover:text-foreground underline-offset-4 hover:underline px-2"
                >
                  columns.csv
                </button>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <Dropzone
                label={t("import.datasets_csv")}
                file={datasetsFile}
                onChange={setDatasetsFile}
                disabled={mutation.isPending}
                t={t}
              />
              <Dropzone
                label={t("import.columns_csv")}
                file={columnsFile}
                onChange={setColumnsFile}
                disabled={mutation.isPending}
                t={t}
              />
              <div className="flex gap-2 pt-1">
                <Button
                  onClick={handleSubmit}
                  disabled={
                    !datasetsFile || !columnsFile || mutation.isPending
                  }
                >
                  {mutation.isPending ? t("import.submitting") : t("import.submit")}
                </Button>
                {(datasetsFile || columnsFile) && !mutation.isPending && (
                  <Button variant="outline" onClick={reset}>
                    {t("import.reset")}
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>
          {result && <StatusCard result={result} onReset={reset} t={t} />}
        </TabsContent>
        )}
      </Tabs>
    </div>
  );
}

/**
 * Tab 1: file IS the dataset.
 *
 * Posts to /datasets/upload-csv (Phase 6). The CSV gets stored under
 * CSV_UPLOAD_DIR and registered as a `connector_type='csv'` source — meaning
 * future readiness scans, drift detection, and PII checks all run against
 * this file via the CSVFileConnector.
 */
function UploadAsDatasetPanel({ t }: { t: ReturnType<typeof useTranslations> }) {
  const [file, setFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [sourceSystem, setSourceSystem] = useState("CSV_UPLOAD");
  const [businessDescription, setBusinessDescription] = useState("");
  const [ownerTeam, setOwnerTeam] = useState("");
  const [tags, setTags] = useState("");

  const [showAdvanced, setShowAdvanced] = useState(false);
  const [pkColumns, setPkColumns] = useState("");
  const [mandatoryColumns, setMandatoryColumns] = useState("");
  const [freshnessColumn, setFreshnessColumn] = useState("");
  const [freshnessSlaDays, setFreshnessSlaDays] = useState("");

  const [result, setResult] = useState<UploadCsvResponse | null>(null);

  const mutation = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("No file");
      const fd = new FormData();
      fd.append("file", file);
      fd.append("dataset_name", datasetName);
      fd.append("source_system", sourceSystem || "CSV_UPLOAD");
      if (businessDescription) fd.append("business_description", businessDescription);
      if (ownerTeam) fd.append("owner_team", ownerTeam);
      if (tags) fd.append("tags", tags);
      if (pkColumns) fd.append("primary_key_columns", pkColumns);
      if (mandatoryColumns) fd.append("mandatory_columns", mandatoryColumns);
      if (freshnessColumn) fd.append("freshness_column", freshnessColumn);
      if (freshnessSlaDays) fd.append("freshness_sla_days", freshnessSlaDays);
      return endpoints.connections.uploadCsv(fd);
    },
    onSuccess: (resp) => {
      setResult(resp);
      toast.success(
        t("upload_csv.toast.success", {
          name: resp.dataset_name,
          n: resp.columns_created,
        }),
      );
    },
    onError: (err: ApiError | Error) => {
      const detail =
        err instanceof ApiError
          ? String(
              (err.detail as { detail?: unknown } | null)?.detail ?? err.message,
            )
          : err.message;
      toast.error(t("upload_csv.toast.fail"), { description: detail });
    },
  });

  function reset() {
    setFile(null);
    setDatasetName("");
    setSourceSystem("CSV_UPLOAD");
    setBusinessDescription("");
    setOwnerTeam("");
    setTags("");
    setPkColumns("");
    setMandatoryColumns("");
    setFreshnessColumn("");
    setFreshnessSlaDays("");
    setShowAdvanced(false);
    setResult(null);
  }

  const canSubmit = !!file && !!datasetName.trim() && !mutation.isPending;

  if (result) {
    return (
      <Card>
        <CardHeader className="flex-row items-center justify-between gap-3 space-y-0">
          <CardTitle className="text-base">{result.dataset_name}</CardTitle>
          <Badge
            variant="outline"
            className="border-emerald-200 bg-emerald-50 text-emerald-700 font-medium"
          >
            <CheckCircle2 className="size-3.5 mr-1" />
            {result.columns_created} columns
          </Badge>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="grid grid-cols-3 gap-3">
            <KV
              label="File size"
              value={`${(result.file_size_bytes / 1024).toFixed(1)} KB`}
            />
            <KV label="Connection" value={String(result.connection_id)} />
            <KV label="Dataset" value={String(result.dataset_id)} />
          </div>
          <AutoScoreProgress
            assessJobId={result.assess_job_id}
            classifyJobId={result.classify_job_id}
          />
          <div className="flex gap-2 pt-1">
            <Link
              href={`/catalog/${result.dataset_id}`}
              className={buttonVariants({ size: "sm" })}
            >
              {t("upload_csv.result.view")}
            </Link>
            <Button variant="outline" size="sm" onClick={reset}>
              {t("upload_csv.result.another")}
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("upload_csv.dropzone")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <Dropzone
          file={file}
          onChange={setFile}
          disabled={mutation.isPending}
          maxSize={UPLOAD_DATA_MAX_SIZE}
          t={t}
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="dataset_name">
              {t("upload_csv.field.dataset_name")}
            </Label>
            <Input
              id="dataset_name"
              placeholder={file?.name.replace(/\.csv$/i, "") ?? "ecom_orders"}
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="source_system">
              {t("upload_csv.field.source_system")}
            </Label>
            <Input
              id="source_system"
              value={sourceSystem}
              onChange={(e) => setSourceSystem(e.target.value)}
            />
          </div>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="business_description">
            {t("upload_csv.field.business_description")}
          </Label>
          <Textarea
            id="business_description"
            rows={2}
            value={businessDescription}
            onChange={(e) => setBusinessDescription(e.target.value)}
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="owner_team">{t("upload_csv.field.owner_team")}</Label>
            <Input
              id="owner_team"
              placeholder="commerce-ops"
              value={ownerTeam}
              onChange={(e) => setOwnerTeam(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tags">{t("upload_csv.field.tags")}</Label>
            <Input
              id="tags"
              placeholder="orders, customer"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
            />
          </div>
        </div>

        <button
          type="button"
          onClick={() => setShowAdvanced((s) => !s)}
          className="flex items-center gap-1.5 text-sm font-medium text-foreground/80 hover:text-foreground"
        >
          {showAdvanced ? (
            <ChevronDown className="size-4" />
          ) : (
            <ChevronRight className="size-4" />
          )}
          {t("upload_csv.advanced.title")}
        </button>
        {showAdvanced && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 rounded-md border p-4">
            <div className="space-y-1.5">
              <Label htmlFor="pk_columns">
                {t("upload_csv.field.pk_columns")}
              </Label>
              <Input
                id="pk_columns"
                placeholder="id"
                value={pkColumns}
                onChange={(e) => setPkColumns(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="mandatory_columns">
                {t("upload_csv.field.mandatory_columns")}
              </Label>
              <Input
                id="mandatory_columns"
                placeholder="id, customer_id"
                value={mandatoryColumns}
                onChange={(e) => setMandatoryColumns(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="freshness_column">
                {t("upload_csv.field.freshness_column")}
              </Label>
              <Input
                id="freshness_column"
                placeholder="updated_at"
                value={freshnessColumn}
                onChange={(e) => setFreshnessColumn(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="freshness_sla_days">
                {t("upload_csv.field.freshness_sla_days")}
              </Label>
              <Input
                id="freshness_sla_days"
                type="number"
                min={1}
                placeholder="30"
                value={freshnessSlaDays}
                onChange={(e) => setFreshnessSlaDays(e.target.value)}
              />
            </div>
          </div>
        )}

        <div className="flex gap-2 pt-1">
          <Button onClick={() => mutation.mutate()} disabled={!canSubmit}>
            <Upload className="size-3.5 mr-1.5" />
            {mutation.isPending ? t("upload_csv.submitting") : t("upload_csv.submit")}
          </Button>
          <Button
            variant="outline"
            onClick={reset}
            disabled={mutation.isPending}
          >
            {t("import.reset")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function BulkEditPanel({ t }: { t: ReturnType<typeof useTranslations> }) {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportJobResult | null>(null);
  const [exporting, setExporting] = useState(false);

  const bulkMut = useMutation({
    mutationFn: (f: File) => endpoints.imports.bulkEdit(f),
    onSuccess: (job) => {
      setResult(job);
      const errCount = job.errors?.length ?? 0;
      if (errCount === 0) {
        toast.success(
          t("bulk_edit.toast.ok", {
            processed: job.processed_rows,
            total: job.total_rows,
          }),
        );
      } else {
        toast.warning(
          t("bulk_edit.toast.partial", {
            processed: job.processed_rows,
            total: job.total_rows,
            errors: errCount,
          }),
        );
      }
    },
    onError: (err: Error) => {
      toast.error(t("bulk_edit.toast.fail"), { description: err.message });
    },
  });

  async function handleExport() {
    setExporting(true);
    try {
      const { blobUrl, filename } = await endpoints.imports.exportDownload();
      // Anchor-driven download — gives the user the browser's native save dialog
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      // Free the blob after the click — Chrome holds it until the next macrotask
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
    } catch (err) {
      toast.error(t("bulk_edit.export.fail"), {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-row items-center justify-between gap-3 space-y-0">
          <CardTitle className="text-base">{t("bulk_edit.title")}</CardTitle>
          <Button
            variant="ghost"
            size="sm"
            onClick={handleExport}
            disabled={exporting}
            className="text-muted-foreground hover:text-foreground"
          >
            <Download className="size-3.5 mr-1.5" />
            {exporting ? t("bulk_edit.exporting") : t("bulk_edit.export")}
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <Dropzone
            file={file}
            onChange={setFile}
            disabled={bulkMut.isPending}
            t={t}
          />

          <div className="flex gap-2 pt-1">
            <Button
              onClick={() => file && bulkMut.mutate(file)}
              disabled={!file || bulkMut.isPending}
            >
              {bulkMut.isPending
                ? t("bulk_edit.submitting")
                : t("bulk_edit.submit")}
            </Button>
            {file && !bulkMut.isPending && (
              <Button
                variant="outline"
                onClick={() => {
                  setFile(null);
                  setResult(null);
                }}
              >
                {t("import.reset")}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {result && (
        <StatusCard
          result={result}
          onReset={() => {
            setFile(null);
            setResult(null);
          }}
          t={t}
        />
      )}
    </div>
  );
}

type DropzoneProps = {
  label?: string;
  description?: string;
  file: File | null;
  onChange: (file: File | null) => void;
  disabled?: boolean;
  maxSize?: number;
  t: ReturnType<typeof useTranslations>;
};

function Dropzone({
  label,
  description,
  file,
  onChange,
  disabled,
  maxSize = MAX_SIZE,
  t,
}: DropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);

  function validate(f: File): string | null {
    if (!/\.csv$/i.test(f.name)) return t("import.dropzone.error.type");
    if (f.size > maxSize) return t("import.dropzone.error.size");
    return null;
  }

  function handleFile(f: File) {
    const err = validate(f);
    if (err) {
      toast.error(err);
      return;
    }
    onChange(f);
  }

  return (
    <div>
      {label && <div className="text-sm font-medium mb-2">{label}</div>}
      <div
        onClick={() => {
          if (!file && !disabled) inputRef.current?.click();
        }}
        onDragOver={(e) => {
          if (disabled || file) return;
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          if (disabled || file) return;
          e.preventDefault();
          setDragOver(false);
          const f = e.dataTransfer.files[0];
          if (f) handleFile(f);
        }}
        className={cn(
          "border-2 border-dashed rounded-lg p-5 transition",
          file
            ? "border-emerald-300 bg-emerald-50"
            : dragOver
              ? "border-primary bg-primary/5 cursor-pointer"
              : "border-border hover:border-foreground/30 cursor-pointer",
          disabled && "opacity-60 cursor-not-allowed",
        )}
      >
        {file ? (
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <FileText className="size-5 text-emerald-600 shrink-0" />
              <div className="min-w-0">
                <div className="text-sm font-medium truncate">{file.name}</div>
                <div className="text-xs text-muted-foreground">
                  {(file.size / 1024).toFixed(1)} KB
                </div>
              </div>
            </div>
            <Button
              size="sm"
              variant="ghost"
              type="button"
              disabled={disabled}
              onClick={(e) => {
                e.stopPropagation();
                onChange(null);
              }}
            >
              <X className="size-4" />
            </Button>
          </div>
        ) : (
          <div className="text-center">
            <Upload className="mx-auto size-6 text-muted-foreground mb-2" />
            <div className="text-sm text-foreground/80">
              {t("import.dropzone.hint")}{" "}
              <span className="text-primary font-medium">{t("import.dropzone.click")}</span>
            </div>
            {description && (
              <div className="text-xs text-muted-foreground mt-1">{description}</div>
            )}
          </div>
        )}
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) handleFile(f);
            e.target.value = "";
          }}
        />
      </div>
    </div>
  );
}

function StatusCard({
  result,
  onReset,
  t,
}: {
  result: ImportJobResult;
  onReset: () => void;
  t: ReturnType<typeof useTranslations>;
}) {
  const errCount = result.errors?.length ?? 0;
  const failed = result.status === "failed";
  const hasErrors = errCount > 0;

  const Icon = failed ? XCircle : hasErrors ? AlertTriangle : CheckCircle2;
  const badgeCls = failed
    ? "border-red-200 bg-red-50 text-red-700"
    : hasErrors
      ? "border-amber-200 bg-amber-50 text-amber-700"
      : "border-emerald-200 bg-emerald-50 text-emerald-700";

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between gap-3 space-y-0">
        <CardTitle className="text-base">{t("import.result.title")}</CardTitle>
        <Badge variant="outline" className={cn("font-medium", badgeCls)}>
          <Icon className="size-3.5 mr-1" />
          {result.status}
        </Badge>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="grid grid-cols-3 gap-3">
          <KV label={t("import.result.file")} value={result.filename} />
          <KV
            label={t("import.result.rows")}
            value={`${result.processed_rows}/${result.total_rows}`}
          />
          <KV label={t("import.result.errors")} value={String(errCount)} />
        </div>

        {hasErrors && (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
            <div className="text-xs font-semibold text-amber-800 mb-1.5">
              {t("import.result.errors.label")}
            </div>
            <ul className="text-xs text-amber-900 space-y-1 max-h-48 overflow-auto">
              {result.errors!.map((err, i) => (
                <li key={i}>
                  <span className="font-mono">row {err.row}:</span> {err.message}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex gap-2 pt-2">
          <Link href="/catalog" className={buttonVariants({ size: "sm" })}>
            {t("import.result.view")}
          </Link>
          <Button variant="outline" size="sm" onClick={onReset}>
            {t("import.result.another")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function KV({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-sm font-medium truncate" title={value}>
        {value}
      </div>
    </div>
  );
}
