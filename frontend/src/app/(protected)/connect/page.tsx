"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Lock,
  Sparkles,
} from "lucide-react";
import { AutoScoreProgress } from "@/components/app/auto-score-progress";
import {
  CONNECTOR_TYPES,
  endpoints,
  type ConnectionTestResponse,
  type ConnectorType,
  type ListTablesResponse,
  type RegisterFromConnectionResponse,
} from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import { ApiError } from "@/lib/api";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

function csvSplit(s: string): string[] {
  return s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
}

export default function ConnectPage() {
  const t = useTranslations();
  const userRoles = useAuth((s) => s.user?.roles ?? []);
  const canUse = userRoles.some((r) => ["admin", "data_steward"].includes(r));

  // ---- Step 1 — connection fields ---------------------------------------
  const [connectorType, setConnectorType] = useState<ConnectorType>("postgres");
  const [dsn, setDsn] = useState("");
  const [sourceTable, setSourceTable] = useState("");

  // Two probes feed step 1:
  //   1. tablesResult — from POST /connections/list-tables (after user clicks "Connect")
  //   2. testResult   — from POST /connections/test once user picks a table
  // The dropdown of tables drives sourceTable selection so the user never has to
  // memorise schema/table names.
  const [tablesResult, setTablesResult] = useState<ListTablesResponse | null>(
    null,
  );
  const [testResult, setTestResult] = useState<ConnectionTestResponse | null>(
    null,
  );

  const listTablesMutation = useMutation({
    mutationFn: () =>
      endpoints.connections.listTables({
        connector_type: connectorType,
        dsn,
      }),
    onSuccess: (resp) => {
      setTablesResult(resp);
      // Reset downstream state so a re-connect doesn't carry stale schema
      setTestResult(null);
      setSourceTable("");
      if (!resp.ok) {
        toast.error(t("connect.toast.connect_fail"), {
          description: resp.error ?? undefined,
        });
      } else if (resp.tables.length === 0) {
        toast.warning(t("connect.tables.empty"));
      }
    },
    onError: (err: Error) => {
      toast.error(t("connect.toast.connect_fail"), { description: err.message });
    },
  });

  const testMutation = useMutation({
    mutationFn: (table: string) =>
      endpoints.connections.test({
        connector_type: connectorType,
        dsn,
        source_table: table,
      }),
    onSuccess: (resp) => {
      setTestResult(resp);
      if (resp.ok) {
        toast.success(
          t("connect.test.ok", {
            count: resp.columns.length,
            rows: resp.total_rows ?? 0,
          }),
        );
      } else {
        toast.error(t("connect.toast.test_fail"), {
          description: resp.error ?? undefined,
        });
      }
    },
    onError: (err: Error) => {
      toast.error(t("connect.toast.test_fail"), { description: err.message });
    },
  });

  function onPickTable(table: string) {
    setSourceTable(table);
    if (table) testMutation.mutate(table);
  }

  // ---- Step 2 — business metadata ---------------------------------------
  const [datasetName, setDatasetName] = useState("");
  const [sourceSystem, setSourceSystem] = useState("");
  const [description, setDescription] = useState("");
  const [businessDescription, setBusinessDescription] = useState("");
  const [ownerTeam, setOwnerTeam] = useState("");
  const [tags, setTags] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [pkColumns, setPkColumns] = useState("");
  const [mandatoryColumns, setMandatoryColumns] = useState("");
  const [freshnessColumn, setFreshnessColumn] = useState("");
  const [freshnessSlaDays, setFreshnessSlaDays] = useState<string>("");

  const [registerResult, setRegisterResult] =
    useState<RegisterFromConnectionResponse | null>(null);

  // AI-suggest fires against /api/v1/ai/suggest-metadata, then pre-fills the
  // step-2 form. We keep this mutation local to the connect page (not
  // shared) because it only makes sense in this wizard context.
  const suggestMutation = useMutation({
    mutationFn: () =>
      endpoints.ai.suggestMetadata({
        source_table: sourceTable,
        source_system: sourceSystem || undefined,
        columns: (testResult?.columns ?? []).map((c) => ({
          name: c.name,
          data_type: c.data_type,
          nullable: c.nullable,
          description: c.comment,
        })),
      }),
    onSuccess: (resp) => {
      // Don't clobber fields the user has already filled — only fill blanks.
      if (!datasetName.trim()) setDatasetName(resp.dataset_name);
      if (!description.trim()) setDescription(resp.description);
      if (!businessDescription.trim())
        setBusinessDescription(resp.business_description);
      if (!ownerTeam.trim()) setOwnerTeam(resp.suggested_owner_team);
      if (!tags.trim()) setTags(resp.tags.join(", "));
      toast.success(
        resp.source === "llm"
          ? t("connect.toast.suggest_ai_ok")
          : t("connect.toast.suggest_fallback_ok"),
      );
    },
    onError: (err: Error) => {
      toast.error(t("connect.toast.suggest_fail"), { description: err.message });
    },
  });

  const registerMutation = useMutation({
    mutationFn: () =>
      endpoints.connections.register({
        connector_type: connectorType,
        dsn,
        source_table: sourceTable,
        dataset_name: datasetName,
        description: description || null,
        business_description: businessDescription || null,
        source_system: sourceSystem,
        owner_team: ownerTeam || null,
        tags: csvSplit(tags),
        primary_key_columns: pkColumns ? csvSplit(pkColumns) : null,
        mandatory_columns: mandatoryColumns ? csvSplit(mandatoryColumns) : null,
        freshness_column: freshnessColumn || null,
        freshness_sla_days: freshnessSlaDays
          ? Number(freshnessSlaDays)
          : null,
      }),
    onSuccess: (resp) => {
      setRegisterResult(resp);
      toast.success(t("connect.toast.register_ok", { name: resp.dataset_name }));
    },
    onError: (err: ApiError | Error) => {
      const detail =
        err instanceof ApiError && typeof err.detail === "object" && err.detail
          ? String((err.detail as { detail?: unknown }).detail ?? err.message)
          : err.message;
      toast.error(t("connect.toast.register_fail"), { description: detail });
    },
  });

  const canConnect = !!dsn.trim() && !listTablesMutation.isPending;
  const tablesAvailable = tablesResult?.ok && tablesResult.tables.length > 0;
  const step2Open = !!testResult?.ok;
  const canRegister =
    step2Open &&
    !!datasetName.trim() &&
    !!sourceSystem.trim() &&
    !registerMutation.isPending;

  // Suggest a dataset_name from source_table once test succeeds
  const suggestedName = useMemo(() => {
    if (!testResult?.ok) return "";
    const t = sourceTable.includes(".")
      ? sourceTable.split(".").slice(-1)[0]
      : sourceTable;
    return t;
  }, [testResult, sourceTable]);

  function reset() {
    setTestResult(null);
    setRegisterResult(null);
    setDsn("");
    setSourceTable("");
    setDatasetName("");
    setSourceSystem("");
    setDescription("");
    setBusinessDescription("");
    setOwnerTeam("");
    setTags("");
    setPkColumns("");
    setMandatoryColumns("");
    setFreshnessColumn("");
    setFreshnessSlaDays("");
    setShowAdvanced(false);
  }

  if (!canUse) {
    return (
      <div className="p-6 max-w-2xl mx-auto w-full">
        <Card>
          <CardContent className="p-6 text-sm text-foreground/80">
            {t("connect.no_permission")}
          </CardContent>
        </Card>
      </div>
    );
  }

  // ---- Step 3 — result --------------------------------------------------
  if (registerResult) {
    return (
      <div className="p-6 space-y-6 max-w-3xl mx-auto w-full">
        <h1 className="font-heading text-xl font-semibold tracking-tight">
          {t("connect.title")}
        </h1>
        <Card>
          <CardHeader className="flex-row items-center justify-between gap-3 space-y-0">
            <CardTitle className="text-base">
              {t("connect.result.title")}
            </CardTitle>
            <Badge
              variant="outline"
              className="border-emerald-200 bg-emerald-50 text-emerald-700 font-medium"
            >
              <CheckCircle2 className="size-3.5 mr-1" />
              {registerResult.dataset_name}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <KV
                label={t("connect.result.columns_created")}
                value={String(registerResult.columns_created)}
              />
              <KV
                label={t("connect.result.columns_updated")}
                value={String(registerResult.columns_updated)}
              />
            </div>
            <AutoScoreProgress
              assessJobId={registerResult.assess_job_id}
              classifyJobId={registerResult.classify_job_id}
            />
            <div className="flex gap-2 pt-2">
              <Link
                href={`/catalog/${registerResult.dataset_id}`}
                className={buttonVariants({ size: "sm" })}
              >
                {t("connect.result.view")}
              </Link>
              <Button variant="outline" size="sm" onClick={reset}>
                {t("connect.result.another")}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  const step1Complete = !!testResult?.ok;

  return (
    <div className="p-6 space-y-6 max-w-3xl mx-auto w-full">
      <h1 className="font-heading text-xl font-semibold tracking-tight">
        {t("connect.title")}
      </h1>

      <div className="space-y-6">
          {/* ---- Step 1 — Connection ----------------------------------------- */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2.5">
                <StepBadge n={1} state={step1Complete ? "done" : "active"} />
                {t("connect.step.connection")}
              </CardTitle>
            </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="connector_type">
                {t("connect.field.connector_type")}
              </Label>
              <Select
                value={connectorType}
                onValueChange={(v) => {
                  setConnectorType((v as ConnectorType) ?? "postgres");
                  // Reset probes since connector_type changed
                  setTablesResult(null);
                  setTestResult(null);
                  setSourceTable("");
                }}
              >
                <SelectTrigger id="connector_type" className="w-full h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {CONNECTOR_TYPES.map((c) => (
                    <SelectItem key={c} value={c}>
                      {c}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="dsn">{t("connect.field.dsn")}</Label>
              <Input
                id="dsn"
                type="text"
                autoComplete="off"
                spellCheck={false}
                placeholder="postgresql+psycopg://user:pass@host:5432/db"
                value={dsn}
                onChange={(e) => {
                  setDsn(e.target.value);
                  // Stale dropdown: invalidate when DSN changes
                  setTablesResult(null);
                  setTestResult(null);
                  setSourceTable("");
                }}
                className="font-mono text-xs"
              />
            </div>
          </div>

          <div className="flex gap-2 items-center pt-1">
            <Button
              onClick={() => listTablesMutation.mutate()}
              disabled={!canConnect}
              size="sm"
            >
              {listTablesMutation.isPending
                ? t("connect.connecting")
                : t("connect.connect")}
            </Button>
            {tablesResult && !tablesResult.ok && (
              <ConnectErrorBadge error={tablesResult.error} t={t} />
            )}
            {tablesResult?.ok && (
              <Badge
                variant="outline"
                className="border-emerald-200 bg-emerald-50 text-emerald-700 font-medium"
              >
                <CheckCircle2 className="size-3.5 mr-1" />
                {t("connect.tables.found", { count: tablesResult.tables.length })}
              </Badge>
            )}
          </div>

          {tablesAvailable && (
            <div className="space-y-1.5 pt-2 border-t">
              <Label htmlFor="source_table">
                {t("connect.field.source_table")}
              </Label>
              <Select
                value={sourceTable}
                onValueChange={(v) => onPickTable(v ?? "")}
              >
                <SelectTrigger id="source_table" className="w-full font-mono text-xs">
                  <SelectValue placeholder={t("connect.tables.placeholder")} />
                </SelectTrigger>
                <SelectContent>
                  {tablesResult!.tables.map((tbl) => (
                    <SelectItem key={tbl} value={tbl} className="font-mono text-xs">
                      {tbl}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {testMutation.isPending && (
                <p className="text-xs text-muted-foreground">
                  {t("connect.testing")}
                </p>
              )}
              {testResult && !testResult.ok && (
                <p className="text-xs text-red-600">
                  {testResult.error}
                </p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* ---- Schema preview --------------------------------------------- */}
      {testResult?.ok && (
        <Card>
          <CardHeader className="flex-row items-baseline justify-between gap-3 space-y-0">
            <CardTitle className="text-base">
              {t("connect.preview.title")}
            </CardTitle>
            <span className="text-xs text-muted-foreground tabular-nums">
              {testResult.total_rows !== null
                ? `${testResult.total_rows.toLocaleString()} rows · ${testResult.columns.length} cols`
                : `${testResult.columns.length} cols`}
            </span>
          </CardHeader>
          <CardContent>
            {testResult.columns.length === 0 ? (
              <div className="text-sm text-muted-foreground">
                {t("connect.preview.empty")}
              </div>
            ) : (
              <div className="rounded-md border max-h-72 overflow-auto">
                <Table density="compact">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-12">#</TableHead>
                      <TableHead>{t("connect.preview.col.name")}</TableHead>
                      <TableHead className="w-32">
                        {t("connect.preview.col.type")}
                      </TableHead>
                      <TableHead className="w-20">
                        {t("connect.preview.col.nullable")}
                      </TableHead>
                      <TableHead>{t("connect.preview.col.comment")}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {testResult.columns.map((c) => (
                      <TableRow key={c.ordinal_position}>
                        <TableCell className="text-muted-foreground tabular-nums">
                          {c.ordinal_position}
                        </TableCell>
                        <TableCell className="font-medium">{c.name}</TableCell>
                        <TableCell className="font-mono text-xs">
                          {c.data_type}
                        </TableCell>
                        <TableCell>
                          {c.nullable ? (
                            <span className="text-muted-foreground text-xs">
                              YES
                            </span>
                          ) : (
                            <span className="text-foreground text-xs">NO</span>
                          )}
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {c.comment ?? "—"}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* ---- Step 2 — Business metadata --------------------------------- */}
      <Card className={cn(!step2Open && "opacity-60 pointer-events-none")}>
        <CardHeader className="flex-row items-center justify-between gap-3 space-y-0">
          <CardTitle className="text-base flex items-center gap-2.5">
            <StepBadge n={2} state={step2Open ? "active" : "locked"} />
            {t("connect.step.preview")}
          </CardTitle>
          {step2Open && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => suggestMutation.mutate()}
              disabled={suggestMutation.isPending}
              title={t("connect.suggest_ai.hint")}
              className="text-muted-foreground hover:text-foreground"
            >
              <Sparkles className="size-3.5 mr-1.5" />
              {suggestMutation.isPending
                ? t("connect.suggest_ai.generating")
                : t("connect.suggest_ai.label")}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="dataset_name">
                {t("connect.field.dataset_name")}
              </Label>
              <Input
                id="dataset_name"
                placeholder={suggestedName || "ecom_orders"}
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="source_system">
                {t("connect.field.source_system")}
              </Label>
              <Input
                id="source_system"
                placeholder="OMS, CRM, PIM..."
                value={sourceSystem}
                onChange={(e) => setSourceSystem(e.target.value)}
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="business_description">
              {t("connect.field.business_description")}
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
              <Label htmlFor="description">
                {t("connect.field.description")}
              </Label>
              <Input
                id="description"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="owner_team">
                {t("connect.field.owner_team")}
              </Label>
              <Input
                id="owner_team"
                placeholder="commerce-ops"
                value={ownerTeam}
                onChange={(e) => setOwnerTeam(e.target.value)}
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tags">{t("connect.field.tags")}</Label>
            <Input
              id="tags"
              placeholder="orders, sales, customer"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
            />
          </div>

          {/* Advanced collapsible */}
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
            {t("connect.advanced.title")}
          </button>
          {showAdvanced && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 rounded-md border p-4">
              <div className="space-y-1.5">
                <Label htmlFor="pk_columns">
                  {t("connect.field.pk_columns")}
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
                  {t("connect.field.mandatory_columns")}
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
                  {t("connect.field.freshness_column")}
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
                  {t("connect.field.freshness_sla_days")}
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
            <Button
              onClick={() => registerMutation.mutate()}
              disabled={!canRegister}
            >
              {registerMutation.isPending
                ? t("connect.registering")
                : t("connect.register")}
            </Button>
            <Button
              variant="outline"
              onClick={reset}
              disabled={registerMutation.isPending}
            >
              {t("import.reset")}
            </Button>
          </div>
        </CardContent>
      </Card>
      </div>
    </div>
  );
}

function StepBadge({
  n,
  state,
}: {
  n: number;
  state: "active" | "done" | "locked";
}) {
  return (
    <span
      aria-hidden
      className={cn(
        "size-6 rounded-full flex items-center justify-center text-[11px] font-semibold ring-1 shrink-0 transition-colors",
        state === "done"
          ? "bg-emerald-500/15 text-emerald-600 ring-emerald-500/30 dark:text-emerald-400"
          : state === "active"
            ? "bg-primary/15 text-primary ring-primary/30"
            : "bg-muted text-muted-foreground ring-border",
      )}
    >
      {state === "done" ? (
        <Check className="size-3.5" />
      ) : state === "locked" ? (
        <Lock className="size-3" />
      ) : (
        n
      )}
    </span>
  );
}

function ConnectErrorBadge({
  error,
  t,
}: {
  error: string | null;
  t: ReturnType<typeof useTranslations>;
}) {
  return (
    <div className="flex items-center gap-2 min-w-0">
      <Badge
        variant="outline"
        className="border-red-200 bg-red-50 text-red-700 font-medium shrink-0"
      >
        <AlertCircle className="size-3.5 mr-1" />
        {t("connect.test.fail")}
      </Badge>
      {error && (
        <span
          className="text-xs text-muted-foreground truncate min-w-0"
          title={error}
        >
          {error}
        </span>
      )}
    </div>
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

