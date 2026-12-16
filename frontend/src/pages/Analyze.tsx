import { useEffect, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  FileText,
  FileUp,
  Sparkles,
  UploadCloud,
  X,
  Lock,
  AlertCircle,
  Loader2,
  CheckCircle2,
  SlidersHorizontal,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { analysisApi } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { AnalysisStatus, DetectionMode, RedactionMethod } from "@/types";
import { cn, formatBytes } from "@/utils/cn";
import { PRIVACY_PRESETS, resolvePresetCategories } from "@/utils/presets";

const SAMPLE_TEXT = `Employee Onboarding Record — Confidential

Full Name: Arun Kumar
Date of Birth: 15 June 2001
Email: arun@example.com
Mobile: +91 9876543210
Address: 25 Gandhi Street, Chennai 600001

Employee ID: EMP1024
PAN Number: ABCDE1234F
UPI ID: arun.kumar@okaxis
IFSC Code: SBIN0001234
Product reference: 9876543210`;

const STAGES: Array<{ key: AnalysisStatus; label: string }> = [
  { key: "validating", label: "Validating input" },
  { key: "extracting", label: "Extracting text & coordinates" },
  { key: "detecting_regex", label: "Running regex & checksum detection" },
  { key: "detecting_ai", label: "Running GLiNER AI inference" },
  { key: "resolving", label: "Contextual validation & fusion" },
  { key: "ready", label: "Preparing review workspace" },
];

export function Analyze() {
  const navigate = useNavigate();
  const {
    categories,
    defaultDetectionMode,
    defaultAiThreshold,
    defaultRedactionMethod,
    enabledCategories,
    maskingConfig,
    modelStatus,
  } = useAppStore();

  const [tab, setTab] = useState<"text" | "pdf" | "docx">("text");
  const [text, setText] = useState("");
  const [title, setTitle] = useState("Text Analysis");
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const [mode, setMode] = useState<DetectionMode>(defaultDetectionMode);
  const [threshold, setThreshold] = useState<number>(defaultAiThreshold);
  const [redactionMethod, setRedactionMethod] = useState<RedactionMethod>(defaultRedactionMethod);
  const [preset, setPreset] = useState<string>("general");
  const [selectedCats, setSelectedCats] = useState<string[]>(
    enabledCategories || categories.filter((c) => c.enabled_by_default).map((c) => c.category)
  );
  const [showCatPicker, setShowCatPicker] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [activeStatus, setActiveStatus] = useState<AnalysisStatus | null>(null);
  const [stageLabel, setStageLabel] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (categories.length > 0 && selectedCats.length === 0) {
      setSelectedCats(resolvePresetCategories(preset, categories));
    }
  }, [categories, preset, selectedCats.length]);

  const handlePresetChange = (presetId: string) => {
    setPreset(presetId);
    if (presetId !== "custom") {
      setSelectedCats(resolvePresetCategories(presetId, categories));
    } else {
      setShowCatPicker(true);
    }
  };

  const toggleCategory = (cat: string) => {
    setPreset("custom");
    setSelectedCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const handleFileSelect = (chosen: File | null) => {
    setError(null);
    if (!chosen) {
      setFile(null);
      return;
    }
    const ext = chosen.name.split(".").pop()?.toLowerCase();
    if (tab === "pdf" && ext !== "pdf") {
      setError("Please select a valid .pdf file.");
      return;
    }
    if (tab === "docx" && ext !== "docx") {
      setError("Please select a valid .docx file (legacy .doc is not supported).");
      return;
    }
    if (chosen.size > 20 * 1024 * 1024) {
      setError("File exceeds the 20 MB maximum size limit.");
      return;
    }
    setFile(chosen);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files?.[0] || null;
    handleFileSelect(dropped);
  };

  const pollUntilReady = async (analysisId: string) => {
    while (true) {
      const st = await analysisApi.getStatus(analysisId);
      setActiveStatus(st.status);
      setStageLabel(st.stage_label);
      if (st.status === "ready") {
        navigate(`/review/${analysisId}`);
        return;
      }
      if (st.status === "failed") {
        throw new Error(st.error || "Analysis failed.");
      }
      await new Promise((r) => setTimeout(r, 450));
    }
  };

  const handleSubmit = async () => {
    setError(null);
    setSubmitting(true);
    setActiveStatus("validating");
    setStageLabel("Submitting for local analysis...");

    const config = {
      detection_mode: mode,
      ai_threshold: threshold,
      enabled_categories: selectedCats,
      default_redaction_method: redactionMethod,
      masking_config: maskingConfig,
      preset,
    };

    try {
      let created;
      if (tab === "text") {
        if (!text.trim()) {
          throw new Error("Please enter or paste text to analyze.");
        }
        created = await analysisApi.analyzeText(text, title || "Text Analysis", config);
      } else {
        if (!file) {
          throw new Error(`Please select a ${tab.toUpperCase()} file to analyze.`);
        }
        created = await analysisApi.analyzeDocument(file, config);
      }
      await pollUntilReady(created.analysis_id);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } }; message?: string })?.response?.data
          ?.detail ||
        (err as Error)?.message ||
        "Failed to run analysis.";
      setError(msg);
      setSubmitting(false);
      setActiveStatus(null);
    }
  };

  const charCount = text.length;
  const wordCount = text.trim() ? text.trim().split(/\s+/).length : 0;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">New PII Analysis</h1>
        <p className="text-sm text-muted-foreground">
          Analyze raw text, PDF documents, or Microsoft Word (.docx) files locally using hybrid Regex + GLiNER AI detection.
        </p>
      </div>

      {modelStatus?.status === "failed" && mode !== "regex_only" && (
        <div className="flex items-start gap-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <div className="font-semibold">Local GLiNER AI model failed to load</div>
            <p className="text-xs opacity-90">
              {modelStatus.error || "You can switch Detection Mode to Regex Only to continue with deterministic pattern detection."}
            </p>
          </div>
        </div>
      )}

      {/* Input Tabs */}
      <div className="flex gap-2 border-b border-border pb-2">
        {[
          { id: "text", label: "Enter Text", icon: FileText },
          { id: "pdf", label: "Upload PDF", icon: FileUp },
          { id: "docx", label: "Upload Word (.docx)", icon: FileUp },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => {
                setTab(t.id as "text" | "pdf" | "docx");
                setFile(null);
                setError(null);
              }}
              className={cn(
                "flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground"
              )}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Main Input Card */}
        <Card className="lg:col-span-2">
          <CardContent className="p-5 space-y-4">
            {tab === "text" ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <input
                    type="text"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Analysis title..."
                    className="rounded-md border border-border bg-background px-3 py-1.5 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-primary/40"
                  />
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setText(SAMPLE_TEXT);
                        setTitle("Sample Onboarding Record");
                      }}
                    >
                      Load Synthetic Sample
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setText("")} disabled={!text}>
                      Clear
                    </Button>
                  </div>
                </div>
                <textarea
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  rows={13}
                  placeholder="Paste or type text containing names, emails, phone numbers, Aadhaar, PAN, bank details..."
                  className="w-full rounded-lg border border-border bg-background p-3.5 font-mono text-sm focus:outline-none focus:ring-2 focus:ring-primary/40"
                />
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    {charCount.toLocaleString()} characters · {wordCount.toLocaleString()} words
                  </span>
                  <span className="flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                    <Lock className="h-3 w-3" /> Analyzed locally, never transmitted externally
                  </span>
                </div>
              </>
            ) : (
              <div className="space-y-4">
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragging(true);
                  }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={handleDrop}
                  className={cn(
                    "flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition-colors",
                    dragging ? "border-primary bg-primary/5" : "border-border hover:border-primary/50"
                  )}
                >
                  <UploadCloud className="h-10 w-10 text-primary" />
                  <h3 className="mt-3 text-sm font-semibold">
                    Drag and drop your {tab === "pdf" ? "PDF" : "Word (.docx)"} document here
                  </h3>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Supported: {tab === "pdf" ? "Text-based .pdf" : "Modern .docx"} · Max size: 20 MB
                  </p>
                  <label className="mt-4 cursor-pointer rounded-lg bg-primary px-4 py-2 text-xs font-medium text-primary-foreground hover:opacity-90">
                    Browse File
                    <input
                      type="file"
                      accept={tab === "pdf" ? ".pdf" : ".docx"}
                      className="hidden"
                      onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
                    />
                  </label>
                </div>

                {file && (
                  <div className="flex items-center justify-between rounded-lg border border-border bg-muted/40 p-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <FileText className="h-5 w-5 text-primary shrink-0" />
                      <div className="min-w-0">
                        <div className="truncate text-sm font-medium">{file.name}</div>
                        <div className="text-xs text-muted-foreground">{formatBytes(file.size)} · Ready</div>
                      </div>
                    </div>
                    <button
                      onClick={() => setFile(null)}
                      className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                      aria-label="Remove file"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                )}

                <div className="flex items-center gap-2 rounded-lg bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-300">
                  <Lock className="h-4 w-4 shrink-0" />
                  <span>
                    All document parsing and AI inference run 100% locally on your machine. Temporary files are automatically purged after expiration.
                  </span>
                </div>
              </div>
            )}

            {error && (
              <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-600 dark:text-rose-400">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {submitting && activeStatus && (
              <div className="rounded-lg border border-border bg-muted/40 p-4 space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <Loader2 className="h-4 w-4 animate-spin text-primary" />
                  <span>{stageLabel}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {STAGES.map((st, idx) => {
                    const currentIdx = STAGES.findIndex((s) => s.key === activeStatus);
                    const done = currentIdx > idx || activeStatus === "ready";
                    const current = currentIdx === idx && activeStatus !== "ready";
                    return (
                      <div
                        key={st.key}
                        className={cn(
                          "flex items-center gap-1.5 text-xs",
                          done
                            ? "text-emerald-600 dark:text-emerald-400"
                            : current
                            ? "text-primary font-medium"
                            : "text-muted-foreground"
                        )}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">{st.label}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Detection Settings Panel */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-primary" />
              Detection Settings
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted-foreground">Detection Mode</label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as DetectionMode)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
              >
                <option value="hybrid">Hybrid (AI + Regex) — Recommended</option>
                <option value="ai_only">AI Only (GLiNER-PII Base)</option>
                <option value="regex_only">Regex Only (Deterministic)</option>
              </select>
            </div>

            {mode !== "regex_only" && (
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="font-medium text-muted-foreground">AI Confidence Threshold</span>
                  <span className="font-mono font-semibold">{threshold.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0.1}
                  max={0.9}
                  step={0.05}
                  value={threshold}
                  onChange={(e) => setThreshold(parseFloat(e.target.value))}
                  className="w-full accent-primary"
                />
              </div>
            )}

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted-foreground">Privacy Preset</label>
              <select
                value={preset}
                onChange={(e) => handlePresetChange(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
              >
                {PRIVACY_PRESETS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-muted-foreground">
                {PRIVACY_PRESETS.find((p) => p.id === preset)?.description}
              </p>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-muted-foreground">
                  Enabled Categories ({selectedCats.length})
                </span>
                <button
                  onClick={() => setShowCatPicker(!showCatPicker)}
                  className="text-xs font-medium text-primary hover:underline"
                >
                  {showCatPicker ? "Hide" : "Customize"}
                </button>
              </div>
              {showCatPicker && (
                <div className="max-h-48 overflow-y-auto rounded-lg border border-border p-2 space-y-1">
                  {categories.map((c) => (
                    <label key={c.category} className="flex items-center gap-2 text-xs cursor-pointer py-0.5">
                      <input
                        type="checkbox"
                        checked={selectedCats.includes(c.category)}
                        onChange={() => toggleCategory(c.category)}
                        className="rounded accent-primary"
                      />
                      <span className="truncate">{c.display_name}</span>
                      <Badge variant="outline" className="ml-auto text-[10px]">
                        {c.support_level === "reliable_pattern" ? "Pattern" : c.support_level === "hybrid" ? "Hybrid" : "Zero-shot"}
                      </Badge>
                    </label>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted-foreground">Default Redaction Method</label>
              <select
                value={redactionMethod}
                onChange={(e) => setRedactionMethod(e.target.value as RedactionMethod)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
              >
                <option value="redact">Permanent Redaction (████)</option>
                <option value="mask">Partial Masking (A*** K****)</option>
                <option value="replace">Entity Replacement ([PERSON])</option>
                <option value="pseudonymize">Pseudonymization (PERSON_001)</option>
              </select>
            </div>

            <Button className="w-full" size="lg" onClick={handleSubmit} disabled={submitting}>
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Analyze for PII
                </>
              )}
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
