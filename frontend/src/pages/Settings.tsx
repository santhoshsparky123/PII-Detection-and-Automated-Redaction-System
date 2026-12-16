import { useState } from "react";
import { Trash2, CheckCircle2, Cpu, Shield, Save, RotateCcw, AlertCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { analyticsApi, usersApi } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { DetectionMode, RedactionMethod } from "@/types";

export function Settings() {
  const {
    theme,
    setTheme,
    defaultDetectionMode,
    setDefaultDetectionMode,
    defaultAiThreshold,
    setDefaultAiThreshold,
    defaultRedactionMethod,
    setDefaultRedactionMethod,
    maskingConfig,
    setMaskingConfig,
    categories,
    enabledCategories,
    setEnabledCategories,
    applyServerPreferences,
    modelStatus,
    healthStatus,
    backendConnected,
    fetchBackendStatus,
  } = useAppStore();

  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [saveErr, setSaveErr] = useState<string | null>(null);
  const [retentionDays, setRetentionDays] = useState<number>(30);
  const [clearedMsg, setClearedMsg] = useState<string | null>(null);

  const toggleCategory = (cat: string) => {
    const current = enabledCategories || categories.filter((c) => c.enabled_by_default).map((c) => c.category);
    if (current.includes(cat)) {
      setEnabledCategories(current.filter((c) => c !== cat));
    } else {
      setEnabledCategories([...current, cat]);
    }
    setDirty(true);
  };

  const handleSavePreferences = async () => {
    setSaving(true);
    setSaveErr(null);
    setSaveMsg(null);
    try {
      const updated = await usersApi.updatePreferences({
        theme,
        default_detection_mode: defaultDetectionMode,
        ai_confidence_threshold: defaultAiThreshold,
        default_redaction_method: defaultRedactionMethod,
        enabled_pii_categories: enabledCategories,
        masking_configuration: maskingConfig,
        original_file_retention_days: retentionDays,
        output_file_retention_days: retentionDays,
      });
      applyServerPreferences(updated);
      setDirty(false);
      setSaveMsg("Preferences saved to PostgreSQL.");
      setTimeout(() => setSaveMsg(null), 3000);
    } catch {
      setSaveErr("Failed to save preferences.");
    } finally {
      setSaving(false);
    }
  };

  const handleResetDefaults = async () => {
    setSaving(true);
    setSaveErr(null);
    try {
      const reset = await usersApi.resetPreferences();
      applyServerPreferences(reset);
      setDirty(false);
      setSaveMsg("Preferences reset to defaults.");
      setTimeout(() => setSaveMsg(null), 3000);
    } catch {
      setSaveErr("Failed to reset preferences.");
    } finally {
      setSaving(false);
    }
  };

  const handleClearTempData = async () => {
    await analyticsApi.clearAll();
    await fetchBackendStatus();
    setClearedMsg("All saved documents and analyses in your workspace were cleared.");
    setTimeout(() => setClearedMsg(null), 3000);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Settings & Preferences</h1>
          <p className="text-sm text-muted-foreground">
            Persisted per-user preferences stored in PostgreSQL and applied automatically across sessions.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {dirty && <Badge variant="warning">Unsaved Changes</Badge>}
          <Button variant="outline" size="sm" onClick={handleResetDefaults} disabled={saving}>
            <RotateCcw className="h-4 w-4" /> Reset Defaults
          </Button>
          <Button size="sm" onClick={handleSavePreferences} disabled={saving}>
            <Save className="h-4 w-4" /> Save Changes
          </Button>
        </div>
      </div>

      {saveMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-600 dark:text-emerald-400">
          <CheckCircle2 className="h-4 w-4" /> {saveMsg}
        </div>
      )}
      {saveErr && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-500">
          <AlertCircle className="h-4 w-4" /> {saveErr}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Appearance & Detection Defaults</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div className="flex items-center justify-between">
              <span>Theme</span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant={theme === "light" ? "primary" : "outline"}
                  onClick={() => {
                    setTheme("light");
                    setDirty(true);
                  }}
                >
                  Light
                </Button>
                <Button
                  size="sm"
                  variant={theme === "dark" ? "primary" : "outline"}
                  onClick={() => {
                    setTheme("dark");
                    setDirty(true);
                  }}
                >
                  Dark
                </Button>
              </div>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Default Detection Mode</label>
              <select
                value={defaultDetectionMode}
                onChange={(e) => {
                  setDefaultDetectionMode(e.target.value as DetectionMode);
                  setDirty(true);
                }}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              >
                <option value="hybrid">Hybrid (AI + Regex)</option>
                <option value="ai_only">AI Only</option>
                <option value="regex_only">Regex Only</option>
              </select>
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="font-medium text-muted-foreground">Default AI Threshold</span>
                <span className="font-mono font-semibold">{defaultAiThreshold.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={0.9}
                step={0.05}
                value={defaultAiThreshold}
                onChange={(e) => {
                  setDefaultAiThreshold(parseFloat(e.target.value));
                  setDirty(true);
                }}
                className="w-full accent-primary"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Default Redaction Method</label>
              <select
                value={defaultRedactionMethod}
                onChange={(e) => {
                  setDefaultRedactionMethod(e.target.value as RedactionMethod);
                  setDirty(true);
                }}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              >
                <option value="redact">Permanent Redaction (████)</option>
                <option value="mask">Partial Masking</option>
                <option value="replace">Entity Replacement ([TYPE])</option>
                <option value="pseudonymize">Pseudonymization</option>
              </select>
            </div>

            <div className="grid grid-cols-3 gap-2 pt-1">
              <label className="text-xs">
                Mask Start
                <input
                  type="number"
                  min={0}
                  max={6}
                  value={maskingConfig.visible_start}
                  onChange={(e) => {
                    setMaskingConfig({ ...maskingConfig, visible_start: Number(e.target.value) });
                    setDirty(true);
                  }}
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1"
                />
              </label>
              <label className="text-xs">
                Mask End
                <input
                  type="number"
                  min={0}
                  max={6}
                  value={maskingConfig.visible_end}
                  onChange={(e) => {
                    setMaskingConfig({ ...maskingConfig, visible_end: Number(e.target.value) });
                    setDirty(true);
                  }}
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1"
                />
              </label>
              <label className="text-xs">
                Mask Char
                <input
                  type="text"
                  maxLength={1}
                  value={maskingConfig.mask_char}
                  onChange={(e) => {
                    setMaskingConfig({ ...maskingConfig, mask_char: e.target.value || "X" });
                    setDirty(true);
                  }}
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 font-mono text-center"
                />
              </label>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Saved File Retention (days)</label>
              <input
                type="number"
                min={1}
                max={365}
                value={retentionDays}
                onChange={(e) => {
                  setRetentionDays(Number(e.target.value));
                  setDirty(true);
                }}
                className="w-full rounded-lg border border-border bg-background px-3 py-1.5 text-sm"
              />
              <p className="text-[11px] text-muted-foreground">
                Saved documents remain encrypted in PostgreSQL until you delete them or their configured retention window expires. Temporary processing files expire in 60 minutes.
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-purple-500" />
              Backend, Database & Model Status
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Backend Connection</span>
              <Badge variant={backendConnected ? "success" : "danger"}>
                {backendConnected ? "Connected" : "Offline"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">PostgreSQL Database</span>
              <Badge variant={healthStatus?.database?.connected ? "success" : "danger"}>
                {healthStatus?.database?.connected ? "Connected" : "Unavailable"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">AI Model</span>
              <span className="font-mono text-xs">{modelStatus?.model_name || "knowledgator/gliner-pii-base-v1.0"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Model Status</span>
              <Badge variant={modelStatus?.status === "ready" ? "success" : "warning"}>
                {modelStatus?.status || "unknown"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">LibreOffice Headless</span>
              <Badge variant={healthStatus?.libreoffice_available ? "success" : "secondary"}>
                {healthStatus?.libreoffice_available ? "Available" : "ReportLab Fallback"}
              </Badge>
            </div>

            <div className="border-t border-border pt-3">
              <Button variant="destructive" size="sm" onClick={handleClearTempData}>
                <Trash2 className="h-4 w-4" /> Clear My Saved Workspace Data
              </Button>
              {clearedMsg && (
                <p className="mt-2 flex items-center gap-1 text-xs text-emerald-600">
                  <CheckCircle2 className="h-3.5 w-3.5" /> {clearedMsg}
                </p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Category Configuration */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-primary" />
            Default Enabled PII Categories
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 md:grid-cols-3">
            {categories.map((c) => {
              const checked = (enabledCategories || []).includes(c.category);
              return (
                <label
                  key={c.category}
                  className="flex items-center justify-between rounded-lg border border-border p-2.5 text-xs cursor-pointer hover:bg-muted/30"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleCategory(c.category)}
                      className="rounded accent-primary"
                    />
                    <span className="font-medium truncate">{c.display_name}</span>
                  </div>
                  <Badge variant="outline" className="text-[10px]">
                    {c.support_level === "reliable_pattern"
                      ? "Pattern"
                      : c.support_level === "hybrid"
                      ? "Hybrid"
                      : "Zero-shot"}
                  </Badge>
                </label>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
