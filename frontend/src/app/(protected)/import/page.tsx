"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { endpoints, type ImportJobResult } from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const MAX_SIZE = 10 * 1024 * 1024;
const ACCEPT = ".csv,text/csv";

export default function ImportPage() {
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canImport = userRoles.some((r) =>
    ["admin", "data_steward"].includes(r),
  );

  const [datasetsFile, setDatasetsFile] = useState<File | null>(null);
  const [columnsFile, setColumnsFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportJobResult | null>(null);

  const mutation = useMutation({
    mutationFn: ({ d, c }: { d: File; c: File }) =>
      endpoints.imports.create(d, c),
    onSuccess: (job) => {
      setResult(job);
      const errCount = job.errors?.length ?? 0;
      if (job.status === "completed" && errCount === 0) {
        toast.success(
          `Import thành công ${job.processed_rows}/${job.total_rows} dataset`,
        );
      } else if (job.status === "completed") {
        toast.warning(`Import xong với ${errCount} lỗi`, {
          description: "Xem chi tiết bên dưới",
        });
      } else {
        toast.error("Import thất bại", {
          description: "Xem chi tiết lỗi bên dưới",
        });
      }
    },
    onError: (err: Error) => {
      toast.error("Không thể gửi file", {
        description: err.message,
      });
    },
  });

  function handleSubmit() {
    if (!datasetsFile || !columnsFile) {
      toast.error("Vui lòng chọn cả 2 file CSV");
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
      <div className="p-6 max-w-2xl">
        <Card>
          <CardContent className="p-6 text-sm text-foreground/80">
            Bạn không có quyền truy cập trang Import. Chức năng này dành cho
            admin và data steward.
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-5 max-w-3xl">
      <div>
        <h1 className="text-xl font-semibold">Import Dataset</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Upload metadata datasets và columns dưới dạng CSV. File phải UTF-8,
          tối đa 10MB mỗi file.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Upload CSV</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <Dropzone
            label="Datasets CSV"
            description="Headers: dataset_name, source_system, description, owner_team, tags, refresh_frequency, row_count_estimate, last_updated"
            file={datasetsFile}
            onChange={setDatasetsFile}
            disabled={mutation.isPending}
          />
          <Dropzone
            label="Columns CSV"
            description="Headers: dataset_name, column_name, data_type, nullable, description"
            file={columnsFile}
            onChange={setColumnsFile}
            disabled={mutation.isPending}
          />
          <div className="flex gap-2 pt-2">
            <Button
              onClick={handleSubmit}
              disabled={
                !datasetsFile || !columnsFile || mutation.isPending
              }
            >
              {mutation.isPending ? "Đang import..." : "Import"}
            </Button>
            {(datasetsFile || columnsFile) && !mutation.isPending && (
              <Button variant="outline" onClick={reset}>
                Xoá form
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {result && <StatusCard result={result} onReset={reset} />}
    </div>
  );
}

type DropzoneProps = {
  label: string;
  description: string;
  file: File | null;
  onChange: (file: File | null) => void;
  disabled?: boolean;
};

function Dropzone({
  label,
  description,
  file,
  onChange,
  disabled,
}: DropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);

  function validate(f: File): string | null {
    if (!/\.csv$/i.test(f.name)) return "Chỉ chấp nhận file .csv";
    if (f.size > MAX_SIZE) return "File vượt quá 10MB";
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
      <div className="text-sm font-medium mb-2">{label}</div>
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
              Kéo thả file vào đây hoặc{" "}
              <span className="text-primary font-medium">click để chọn</span>
            </div>
            <div className="text-xs text-muted-foreground mt-1">{description}</div>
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
}: {
  result: ImportJobResult;
  onReset: () => void;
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
        <CardTitle className="text-base">Kết quả import</CardTitle>
        <Badge variant="outline" className={cn("font-medium", badgeCls)}>
          <Icon className="size-3.5 mr-1" />
          {result.status}
        </Badge>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="grid grid-cols-3 gap-3">
          <KV label="File" value={result.filename} />
          <KV
            label="Rows xử lý"
            value={`${result.processed_rows}/${result.total_rows}`}
          />
          <KV label="Lỗi" value={String(errCount)} />
        </div>

        {hasErrors && (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
            <div className="text-xs font-semibold text-amber-800 mb-1.5">
              Errors:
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
            Xem trong Catalog
          </Link>
          <Button variant="outline" size="sm" onClick={onReset}>
            Import file khác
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
