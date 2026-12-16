import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  Eye,
  FileCheck2,
  Loader2,
  Maximize2,
  Minimize2,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { TextHighlighter } from "@/components/preview/TextHighlighter";
import { analysisApi, downloadAuthenticatedBlob } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { AnalysisDetail, RedactionMethod, VerificationReport } from "@/types";
import { cn, formatDuration } from "@/utils/cn";

export function ExportPreview() {
  const { analysisId } = useParams<{ analysisId: string }>();
  const navigate = useNavigate();
  const { categories, maskingConfig } = useAppStore();

  const [analysis, setAnalysis] = useState<AnalysisDetail | null>(null);
  const [defaultMethod, setDefaultMethod] = useState<RedactionMethod>("redact");
  const [redactedText, setRedactedText] = useState("");
  const [viewMode, setViewMode] = useState<"side" | "original" | "redacted">("side");
  const [showOverlays, setShowOverlays] = useState(true);
  const [fullscreen, setFullscreen] = useState(false);

  const [generating, setGenerating] = useState(false);
  const [verification, setVerification] = useState<VerificationReport | null>(null);
  const [genTimeMs, setGenTimeMs] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!analysisId) return;
    analysisApi
      .getAnalysis(analysisId)
      .then((data) => {
        setAnalysis(data);
        setDefaultMethod(data.config.default_redaction_method);
        setVerification(data.verification);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load analysis."));
  }, [analysisId]);

  // Live draft preview when method changes
  useEffect(() => {
    if (!analysis || analysis.status !== "ready") return;
    analysisApi
      .previewRedaction(analysis.analysis_id, {
        default_method: defaultMethod,
        category_overrides: {},
        masking_config: maskingConfig,
      })
      .then((res) => setRedactedText(res.redacted_text))
      .catch(() => {});
  }, [analysis, defaultMethod, maskingConfig]);

  const handleGenerateAndVerify = async () => {
    if (!analysis) return;
    setError(null);
    setGenerating(true);
    try {
      const res = await analysisApi.applyRedaction(analysis.analysis_id, {
        default_method: defaultMethod,
        category_overrides: {},
        masking_config: maskingConfig,
        target_formats: ["pdf", "docx", "txt"],
        run_second_pass_scan: true,
      });
      setRedactedText(res.redacted_text);
      setVerification(res.verification);
      setGenTimeMs(res.generation_time_ms);
      const updated = await analysisApi.getAnalysis(analysis.analysis_id);
      setAnalysis(updated);
    } catch (err: unknown) {
      setError((err as Error)?.message || "Failed to generate sanitized outputs.");
    } finally {
      setGenerating(false);
    }
  };

  if (!analysis) {
    return <div className="p-8 text-sm text-muted-foreground">{error || "Loading export preview..."}</div>;
  }

  const verifiedOk = verification?.passed === true;

  return (
    <div className={cn("mx-auto max-w-7xl space-y-5", fullscreen && "fixed inset-0 z-50 max-w-none bg-background p-6 overflow-y-auto")}>
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button size="sm" variant="outline" onClick={() => navigate(`/review/${analysis.analysis_id}`)}>
            <ArrowLeft className="h-4 w-4" /> Back to Review
          </Button>
          <div>
            <h1 className="text-xl font-bold tracking-tight">Redaction Preview & Secure Export</h1>
            <p className="text-xs text-muted-foreground">{analysis.title}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={defaultMethod}
            onChange={(e) => {
              setDefaultMethod(e.target.value as RedactionMethod);
              setVerification(null); // Draft changed -> invalidate previous verification display
            }}
            className="rounded-lg border border-border bg-card px-3 py-1.5 text-sm"
          >
            <option value="redact">Permanent Redaction (████)</option>
            <option value="mask">Masking (A*** K****)</option>
            <option value="replace">Entity Replacement ([TYPE])</option>
            <option value="pseudonymize">Pseudonymize (PERSON_001)</option>
          </select>

          <Button onClick={handleGenerateAndVerify} disabled={generating}>
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileCheck2 className="h-4 w-4" />}
            Generate & Verify Outputs
          </Button>
        </div>
      </div>

      {/* View Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-2.5">
        <div className="flex items-center gap-1.5">
          {[
            { id: "side", label: "Side-by-Side" },
            { id: "original", label: "Original Only" },
            { id: "redacted", label: "Redacted Only" },
          ].map((v) => (
            <button
              key={v.id}
              onClick={() => setViewMode(v.id as "side" | "original" | "redacted")}
              className={cn(
                "rounded-md px-3 py-1 text-xs font-medium",
                viewMode === v.id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted"
              )}
            >
              {v.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-3">
          <Badge variant={verification ? (verifiedOk ? "success" : "danger") : "warning"}>
            {verification
              ? verifiedOk
                ? "Verified Output Ready"
                : "Verification Failed"
              : "Draft Preview (Not Yet Verified)"}
          </Badge>
          <label className="flex items-center gap-1.5 text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={showOverlays}
              onChange={(e) => setShowOverlays(e.target.checked)}
              className="rounded accent-primary"
            />
            <Eye className="h-3.5 w-3.5" /> Entity highlights
          </label>
          <Button size="sm" variant="ghost" onClick={() => setFullscreen(!fullscreen)}>
            {fullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </Button>
        </div>
      </div>

      {/* Comparison Panels */}
      <div className={cn("grid gap-4", viewMode === "side" ? "grid-cols-1 lg:grid-cols-2" : "grid-cols-1")}>
        {(viewMode === "side" || viewMode === "original") && (
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-xs uppercase tracking-wider text-muted-foreground">
                Original Document
              </CardTitle>
            </CardHeader>
            <CardContent className="max-h-[420px] overflow-y-auto">
              {showOverlays ? (
                <TextHighlighter
                  text={analysis.text}
                  entities={analysis.entities}
                  categories={categories}
                  activeEntityId={null}
                  onSelectEntity={() => {}}
                />
              ) : (
                <pre className="whitespace-pre-wrap break-words font-mono text-sm leading-relaxed">
                  {analysis.text}
                </pre>
              )}
            </CardContent>
          </Card>
        )}

        {(viewMode === "side" || viewMode === "redacted") && (
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-xs uppercase tracking-wider text-muted-foreground">
                Sanitized Document ({defaultMethod})
              </CardTitle>
            </CardHeader>
            <CardContent className="max-h-[420px] overflow-y-auto">
              <pre className="whitespace-pre-wrap break-words font-mono text-sm leading-relaxed">
                {redactedText}
              </pre>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Verification & Export Section */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              {verifiedOk ? (
                <ShieldCheck className="h-5 w-5 text-emerald-500" />
              ) : (
                <ShieldAlert className="h-5 w-5 text-amber-500" />
              )}
              Post-Redaction Verification Summary
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {!verification ? (
              <p className="text-muted-foreground">
                Click <strong>Generate & Verify Outputs</strong> above to build the sanitized PDF, DOCX, and TXT files and run automated leakage verification.
              </p>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg border border-border p-3">
                    <div className="text-xs text-muted-foreground">Outcome</div>
                    <div className={cn("mt-1 font-bold", verifiedOk ? "text-emerald-600" : "text-rose-600")}>
                      {verifiedOk ? "PASSED" : "BLOCKED"}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <div className="text-xs text-muted-foreground">Entities Processed</div>
                    <div className="mt-1 font-bold">{verification.selected_entities_processed}</div>
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <div className="text-xs text-muted-foreground">Retained Leaks</div>
                    <div className="mt-1 font-bold">{verification.unexpected_retained_count}</div>
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <div className="text-xs text-muted-foreground">Generation Time</div>
                    <div className="mt-1 font-bold">{formatDuration(genTimeMs)}</div>
                  </div>
                </div>

                {verification.retained_findings.length > 0 && (
                  <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-600 dark:text-rose-300 space-y-1">
                    <div className="font-semibold">Download blocked due to retained values:</div>
                    {verification.retained_findings.map((f, i) => (
                      <div key={i}>• {f}</div>
                    ))}
                  </div>
                )}

                {verification.unsupported_warnings.length > 0 && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-700 dark:text-amber-300 space-y-1">
                    <div className="font-semibold">Unsupported content warnings:</div>
                    {verification.unsupported_warnings.map((w, i) => (
                      <div key={i}>• {w}</div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                  {Object.entries(verification.output_modes).map(([fmt, mode]) => (
                    <Badge key={fmt} variant="outline">
                      {fmt.toUpperCase()}: {mode.replace("_", " ")}
                    </Badge>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Download Sanitized Files</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            <Button
              className="w-full justify-start"
              variant="outline"
              disabled={!verifiedOk}
              onClick={() =>
                downloadAuthenticatedBlob(
                  analysisApi.downloadUrl(analysis.analysis_id, "pdf"),
                  `${analysis.title}_sanitized.pdf`
                )
              }
            >
              <Download className="h-4 w-4" /> Download Sanitized PDF
            </Button>
            <Button
              className="w-full justify-start"
              variant="outline"
              disabled={!verifiedOk}
              onClick={() =>
                downloadAuthenticatedBlob(
                  analysisApi.downloadUrl(analysis.analysis_id, "docx"),
                  `${analysis.title}_sanitized.docx`
                )
              }
            >
              <Download className="h-4 w-4" /> Download Sanitized DOCX
            </Button>
            <Button
              className="w-full justify-start"
              variant="outline"
              disabled={!verifiedOk}
              onClick={() =>
                downloadAuthenticatedBlob(
                  analysisApi.downloadUrl(analysis.analysis_id, "txt"),
                  `${analysis.title}_sanitized.txt`
                )
              }
            >
              <Download className="h-4 w-4" /> Download Sanitized TXT
            </Button>
            <div className="border-t border-border pt-2 space-y-2">
              <Button
                className="w-full justify-start"
                variant="secondary"
                onClick={() =>
                  downloadAuthenticatedBlob(
                    analysisApi.reportUrl(analysis.analysis_id, "pdf"),
                    `${analysis.title}_audit_report.pdf`
                  )
                }
              >
                <CheckCircle2 className="h-4 w-4" /> Privacy Audit Report (PDF)
              </Button>
              <Button
                className="w-full justify-start"
                variant="ghost"
                onClick={() =>
                  downloadAuthenticatedBlob(
                    analysisApi.reportUrl(analysis.analysis_id, "json"),
                    `${analysis.title}_audit_report.json`
                  )
                }
              >
                <Download className="h-4 w-4" /> Privacy Audit Report (JSON)
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
