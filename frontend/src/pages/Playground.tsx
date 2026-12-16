import { useEffect, useState } from "react";
import {
  Copy,
  Check,
  Download,
  Loader2,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import { Card, CardContent } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { TextHighlighter } from "@/components/preview/TextHighlighter";
import { analysisApi, downloadAuthenticatedBlob } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { AnalysisDetail, RedactionMethod } from "@/types";
import { cn } from "@/utils/cn";

const PLAYGROUND_SAMPLE = `My name is Arun Kumar and I live at
25 Gandhi Street, Chennai.

My date of birth is 15 June 2001.
My email is arun@example.com.
My employee ID is EMP1024.
My sample PAN number is ABCDE1234F.`;

const METHODS: Array<{ id: RedactionMethod; label: string }> = [
  { id: "redact", label: "Redact" },
  { id: "mask", label: "Mask" },
  { id: "replace", label: "Replace" },
  { id: "pseudonymize", label: "Pseudonymize" },
];

export function Playground() {
  const { categories, defaultDetectionMode, defaultAiThreshold, maskingConfig } = useAppStore();

  const [inputText, setInputText] = useState(PLAYGROUND_SAMPLE);
  const [method, setMethod] = useState<RedactionMethod>("redact");
  const [visibleStart, setVisibleStart] = useState(maskingConfig.visible_start);
  const [visibleEnd, setVisibleEnd] = useState(maskingConfig.visible_end);
  const [maskChar, setMaskChar] = useState(maskingConfig.mask_char);

  const [analysis, setAnalysis] = useState<AnalysisDetail | null>(null);
  const [redactedText, setRedactedText] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runDetection = async () => {
    if (!inputText.trim()) return;
    setError(null);
    setAnalyzing(true);
    try {
      const created = await analysisApi.analyzeText(inputText, "Playground Session", {
        detection_mode: defaultDetectionMode,
        ai_threshold: defaultAiThreshold,
        enabled_categories: null,
        default_redaction_method: method,
        masking_config: { visible_start: visibleStart, visible_end: visibleEnd, mask_char: maskChar },
        preset: "general",
      });

      let current = created;
      while (current.status !== "ready" && current.status !== "failed") {
        await new Promise((r) => setTimeout(r, 350));
        current = await analysisApi.getAnalysis(created.analysis_id);
      }
      if (current.status === "failed") {
        throw new Error(current.error || "Detection failed.");
      }
      setAnalysis(current);
    } catch (err: unknown) {
      setError((err as Error)?.message || "Playground detection failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  // Immediately update processed preview when method or masking config changes (no AI re-inference)
  useEffect(() => {
    if (!analysis || analysis.status !== "ready") return;
    const timer = setTimeout(async () => {
      try {
        const preview = await analysisApi.previewRedaction(analysis.analysis_id, {
          default_method: method,
          category_overrides: {},
          masking_config: { visible_start: visibleStart, visible_end: visibleEnd, mask_char: maskChar },
        });
        setRedactedText(preview.redacted_text);
      } catch {
        // ignore
      }
    }, 100);
    return () => clearTimeout(timer);
  }, [analysis, method, visibleStart, visibleEnd, maskChar]);

  const handleCopy = async () => {
    if (!redactedText) return;
    await navigator.clipboard.writeText(redactedText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownload = async (fmt: "pdf" | "docx" | "txt") => {
    if (!analysis) return;
    const res = await analysisApi.applyRedaction(analysis.analysis_id, {
      default_method: method,
      category_overrides: {},
      masking_config: { visible_start: visibleStart, visible_end: visibleEnd, mask_char: maskChar },
      target_formats: [fmt],
    });
    if (res.verification.passed) {
      await downloadAuthenticatedBlob(
        analysisApi.downloadUrl(analysis.analysis_id, fmt),
        `playground_sanitized.${fmt}`
      );
    } else {
      setError("Verification failed: unexpected sensitive value retained.");
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Interactive Redaction Playground</h1>
          <p className="text-sm text-muted-foreground">
            Experiment with real local detection and compare all four privacy transformations instantly.
          </p>
        </div>

        {/* Segmented Control */}
        <div className="inline-flex rounded-xl border border-border bg-card p-1 shadow-sm">
          {METHODS.map((m) => (
            <button
              key={m.id}
              onClick={() => setMethod(m.id)}
              className={cn(
                "rounded-lg px-4 py-1.5 text-sm font-medium transition-all",
                method === m.id
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {/* Controls Bar */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={runDetection} disabled={analyzing}>
              {analyzing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              Analyze Text
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setInputText(PLAYGROUND_SAMPLE);
                setAnalysis(null);
                setRedactedText("");
              }}
            >
              Load Sample
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setInputText("");
                setAnalysis(null);
                setRedactedText("");
              }}
            >
              <RotateCcw className="h-4 w-4" /> Reset
            </Button>
          </div>

          {method === "mask" && (
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <label className="flex items-center gap-1.5">
                Start chars:
                <input
                  type="number"
                  min={0}
                  max={6}
                  value={visibleStart}
                  onChange={(e) => setVisibleStart(Number(e.target.value))}
                  className="w-12 rounded border border-border bg-background px-1.5 py-1"
                />
              </label>
              <label className="flex items-center gap-1.5">
                End chars:
                <input
                  type="number"
                  min={0}
                  max={6}
                  value={visibleEnd}
                  onChange={(e) => setVisibleEnd(Number(e.target.value))}
                  className="w-12 rounded border border-border bg-background px-1.5 py-1"
                />
              </label>
              <label className="flex items-center gap-1.5">
                Char:
                <input
                  type="text"
                  maxLength={1}
                  value={maskChar}
                  onChange={(e) => setMaskChar(e.target.value || "X")}
                  className="w-10 rounded border border-border bg-background px-1.5 py-1 text-center font-mono"
                />
              </label>
            </div>
          )}

          {analysis && (
            <div className="flex items-center gap-2">
              <Button size="sm" variant="outline" onClick={handleCopy} disabled={!redactedText}>
                {copied ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied" : "Copy"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleDownload("txt")}>
                <Download className="h-3.5 w-3.5" /> TXT
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleDownload("pdf")}>
                <Download className="h-3.5 w-3.5" /> PDF
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleDownload("docx")}>
                <Download className="h-3.5 w-3.5" /> DOCX
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-500">
          {error}
        </div>
      )}

      {/* Dual Panels */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="flex flex-col">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Original Input
            </span>
            {analysis && <Badge variant="secondary">{analysis.entities.length} entities detected</Badge>}
          </div>
          <CardContent className="p-4 flex-1 space-y-4">
            <textarea
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              rows={9}
              className="w-full rounded-lg border border-border bg-background p-3 font-mono text-sm focus:outline-none focus:ring-2 focus:ring-primary/40"
              placeholder="Enter text to test PII detection and transformation..."
            />
            {analysis && (
              <div className="rounded-lg border border-border bg-muted/20 p-3">
                <div className="mb-2 text-[11px] font-semibold uppercase text-muted-foreground">
                  Highlighted Detections
                </div>
                <TextHighlighter
                  text={analysis.text}
                  entities={analysis.entities}
                  categories={categories}
                  activeEntityId={null}
                  onSelectEntity={() => {}}
                />
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Processed Output ({method})
            </span>
            <Badge variant="ai">Live Preview</Badge>
          </div>
          <CardContent className="p-4 flex-1">
            {redactedText ? (
              <pre className="h-full min-h-[280px] whitespace-pre-wrap break-words rounded-lg border border-border bg-muted/20 p-3.5 font-mono text-sm leading-relaxed">
                {redactedText}
              </pre>
            ) : (
              <div className="flex h-64 items-center justify-center text-sm text-muted-foreground">
                Click "Analyze Text" to run detection and preview transformed output.
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
