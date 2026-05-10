"use client";

import { useState, useEffect } from "react";
import { endpoints } from "@/lib/endpoints";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { CheckCircle, Loader, Trash2, Plus, AlertCircle } from "lucide-react";
import { useTranslations } from "@/lib/i18n";

export default function PolicyRulesPage() {
  const t = useTranslations();
  const [rules, setRules] = useState<any[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [llmLoading, setLlmLoading] = useState<{ [key: number]: boolean }>({});
  const [llmResults, setLlmResults] = useState<{ [key: number]: string }>({});
  const [selectedWindow, setSelectedWindow] = useState<{ [key: number]: string }>({});
  const [newRuleName, setNewRuleName] = useState("");
  const [newRuleLabel, setNewRuleLabel] = useState("");
  const [newRuleSeverity, setNewRuleSeverity] = useState("medium");
  const [creatingRule, setCreatingRule] = useState(false);
  const [deletingRule, setDeletingRule] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);

    const [rulesResp, datasetsResp] = await Promise.allSettled([
      endpoints.admin.policyRules.list(),
      endpoints.datasets.list({ page_size: 100 }),
    ]);
    if (rulesResp.status === "fulfilled") {
      setRules(rulesResp.value || []);
    } else {
      setError(rulesResp.reason?.message || "Failed to load policy rules");
    }

    if (datasetsResp.status === "fulfilled") {
      setDatasets(datasetsResp.value?.items || []);
    } else {
      setDatasets([]);
      setError(
        (current) => current ?? datasetsResp.reason?.message ?? "Failed to load datasets",
      );
    }
    setLoading(false);
  }

  useEffect(() => {
    load();
  }, []);

  async function toggle(name: string, enabled: boolean) {
    await endpoints.admin.policyRules.update(name, { enabled });
    await load();
  }

  async function setSeverity(name: string, severity: string) {
    await endpoints.admin.policyRules.update(name, { severity });
    await load();
  }

  async function runLLMEvaluation(datasetId: number, datasetName: string) {
    setLlmLoading({ ...llmLoading, [datasetId]: true });
    setLlmResults({ ...llmResults, [datasetId]: t("policy_rules.llm.running") });
    try {
      const window = selectedWindow[datasetId] || "1d";
      const result = await endpoints.violations.evaluateLLM(datasetId, window);
      setLlmResults({
        ...llmResults,
        [datasetId]: `✓ ${t("policy_rules.llm.result.success", { count: result?.length || 0 })}`,
      });
      // update dataset last evaluated timestamp if provided
      if (result && (result as any).last_evaluated_at) {
        setDatasets((prev) => prev.map((d) => (d.id === datasetId ? { ...d, last_llm_evaluated_at: (result as any).last_evaluated_at } : d)));
      }
    } catch (err: any) {
      setLlmResults({
        ...llmResults,
        [datasetId]: `✗ ${t("policy_rules.llm.result.error", { message: err?.message || "LLM evaluation failed" })}`,
      });
    } finally {
      setLlmLoading({ ...llmLoading, [datasetId]: false });
    }
  }

  async function createNewRule() {
    if (!newRuleName.trim()) {
      setError(t("policy_rules.error.rule_name_required"));
      return;
    }
    setCreatingRule(true);
    setError(null);
    try {
      await endpoints.admin.policyRules.create({
        name: newRuleName.trim(),
        label: newRuleLabel.trim() || newRuleName.trim(),
        severity: newRuleSeverity,
        enabled: true,
      });
      setNewRuleName("");
      setNewRuleLabel("");
      setNewRuleSeverity("medium");
      await load();
    } catch (err: any) {
      setError(err?.message || t("policy_rules.error.create_failed"));
    } finally {
      setCreatingRule(false);
    }
  }

  async function deleteRule(name: string) {
    if (!confirm(t("policy_rules.button.delete_confirm", { name }))) return;
    setDeletingRule(name);
    setError(null);
    try {
      await endpoints.admin.policyRules.delete(name);
      await load();
    } catch (err: any) {
      setError(err?.message || t("policy_rules.error.delete_failed"));
    } finally {
      setDeletingRule(null);
    }
  }

  if (loading) return <div className="p-6">{t("policy_rules.loading")}</div>;

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-8">
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold">{t("policy_rules.title")}</h1>
                {error && (
                  <div className="bg-destructive/10 border border-destructive/30 rounded-lg p-3 text-sm text-destructive">
                    {error}
                  </div>
                )}
        <div className="space-y-3 bg-card p-4 rounded-lg border">
          <p className="text-sm text-muted-foreground font-medium">{t("policy_rules.section.configured")}</p>
          {rules.map((r) => (
            <div key={r.name} className="flex items-center gap-3 pb-3 border-b last:border-b-0">
              <div className="flex-1">
                <div className="font-medium">{r.label || r.name}</div>
                <div className="text-sm text-muted-foreground">{r.name}</div>
              </div>
              <div className="flex items-center gap-2">
                <Input
                  value={r.severity || ""}
                  onChange={(e: any) => setSeverity(r.name, e.target.value)}
                  placeholder={t("policy_rules.placeholder.severity")}
                  className="w-28"
                />
                <Button
                  size="sm"
                  variant={r.enabled ? "destructive" : "default"}
                  onClick={() => toggle(r.name, !r.enabled)}
                >
                  {r.enabled ? t("policy_rules.button.disable") : t("policy_rules.button.enable")}
                </Button>
                              <Button
                                size="sm"
                                variant="destructive"
                                onClick={() => deleteRule(r.name)}
                                disabled={deletingRule === r.name}
                              >
                                <Trash2 className="w-4 h-4" />
                              </Button>
              </div>
            </div>
          ))}
                  <div className="pt-3 border-t mt-3">
                    <div className="space-y-3">
                      <p className="text-sm font-medium">Add New Rule</p>
                      <div className="flex flex-col gap-2">
                        <Input
                          placeholder={t("policy_rules.placeholder.rule_name")}
                          value={newRuleName}
                          onChange={(e) => setNewRuleName(e.target.value)}
                          className="text-sm"
                        />
                        <Input
                          placeholder={t("policy_rules.placeholder.display_label")}
                          value={newRuleLabel}
                          onChange={(e) => setNewRuleLabel(e.target.value)}
                          className="text-sm"
                        />
                        <select
                          value={newRuleSeverity}
                          onChange={(e) => setNewRuleSeverity(e.target.value)}
                          className="border rounded px-2 py-1 text-sm bg-background"
                        >
                          <option value="low">{t("policy_rules.severity.low")}</option>
                          <option value="medium">{t("policy_rules.severity.medium")}</option>
                          <option value="high">{t("policy_rules.severity.high")}</option>
                          <option value="critical">{t("policy_rules.severity.critical")}</option>
                        </select>
                        <Button
                          onClick={createNewRule}
                          disabled={creatingRule || !newRuleName.trim()}
                          className="w-full"
                        >
                          <Plus className="w-4 h-4 mr-2" />
                          {creatingRule ? t("policy_rules.button.adding_rule") : t("policy_rules.button.add_rule")}
                        </Button>
                      </div>
                    </div>
                  </div>
        </div>
      </div>

      <div className="space-y-4">
        <h2 className="text-xl font-semibold">{t("policy_rules.section.llm")}</h2>
        <p className="text-sm text-muted-foreground">
          {t("policy_rules.llm.description")}
        </p>
        <div className="space-y-2 bg-card p-4 rounded-lg border">
          {datasets.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("policy_rules.no_datasets")}</p>
          ) : (
            datasets.map((dataset) => (
              <div
                key={dataset.id}
                className="flex items-center justify-between p-3 border rounded hover:bg-accent/50"
              >
                <div className="flex-1">
                  <div className="font-medium text-sm">{dataset.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {t("policy_rules.dataset_id", { id: dataset.id })}
                    {dataset.last_llm_evaluated_at && (
                      <span className="ml-2">• {new Date(dataset.last_llm_evaluated_at).toLocaleString()}</span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <select
                    value={selectedWindow[dataset.id] || "1d"}
                    onChange={(e) => setSelectedWindow({ ...selectedWindow, [dataset.id]: e.target.value })}
                    className="border rounded px-2 py-1 text-sm bg-background"
                  >
                    <option value="1h">1 giờ</option>
                    <option value="1d">1 ngày</option>
                    <option value="7d">7 ngày</option>
                  </select>
                  {llmResults[dataset.id] && (
                    <div className="text-xs flex items-center gap-1">
                      {llmResults[dataset.id].startsWith("✓") ? (
                        <CheckCircle className="w-4 h-4 text-green-600" />
                      ) : llmResults[dataset.id].startsWith("✗") ? (
                        <AlertCircle className="w-4 h-4 text-red-600" />
                      ) : (
                        <Loader className="w-4 h-4 animate-spin text-blue-600" />
                      )}
                      <span>{llmResults[dataset.id]}</span>
                    </div>
                  )}
                  <Button
                    size="sm"
                    onClick={() => runLLMEvaluation(dataset.id, dataset.name)}
                    disabled={llmLoading[dataset.id]}
                  >
                    {llmLoading[dataset.id] ? t("policy_rules.llm.running") : t("policy_rules.button.evaluate")}
                  </Button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
