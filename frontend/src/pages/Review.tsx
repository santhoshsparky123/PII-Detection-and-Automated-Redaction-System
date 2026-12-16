import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckSquare,
  PlusCircle,
  RotateCcw,
  Search,
  Square,
  Trash2,
  Undo2,
  Redo2,
  FileText,
  Eye,
} from "lucide-react";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { PdfViewer } from "@/components/preview/PdfViewer";
import { TextHighlighter } from "@/components/preview/TextHighlighter";
import { analysisApi } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { AnalysisDetail, DetectedEntity, RedactionMethod } from "@/types";
import { cn, formatDuration } from "@/utils/cn";

export function Review() {
  const { analysisId } = useParams<{ analysisId: string }>();
  const navigate = useNavigate();
  const { categories } = useAppStore();

  const [analysis, setAnalysis] = useState<AnalysisDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saveState, setSaveState] = useState<"saved" | "saving" | "error">("saved");

  // Filters
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState<string>("ALL");
  const [sourceFilter, setSourceFilter] = useState<string>("ALL");
  const [confFilter, setConfFilter] = useState<string>("ALL");
  const [riskFilter, setRiskFilter] = useState<string>("ALL");
  const [selectedOnly, setSelectedOnly] = useState(false);

  // Viewer state
  const [activeEntityId, setActiveEntityId] = useState<string | null>(null);
  const [pdfPage, setPdfPage] = useState(1);
  const [viewMode, setViewMode] = useState<"visual" | "text">("visual");

  // Manual entity creation state
  const [pendingManual, setPendingManual] = useState<{ start: number; end: number; text: string } | null>(null);
  const [manualCategory, setManualCategory] = useState("PERSON");

  // Undo / Redo snapshots (entity state snapshots)
  const [undoStack, setUndoStack] = useState<DetectedEntity[][]>([]);
  const [redoStack, setRedoStack] = useState<DetectedEntity[][]>([]);

  useEffect(() => {
    if (!analysisId) return;
    setLoading(true);
    analysisApi
      .getAnalysis(analysisId)
      .then((data) => {
        setAnalysis(data);
        setViewMode(data.input_format === "pdf" ? "visual" : "text");
      })
      .catch((err) => {
        setError(err?.response?.data?.detail || "Failed to load analysis.");
      })
      .finally(() => setLoading(false));
  }, [analysisId]);

  const catMap = useMemo(
    () => Object.fromEntries(categories.map((c) => [c.category, c])),
    [categories]
  );

  const pushUndoSnapshot = () => {
    if (!analysis) return;
    setUndoStack((prev) => [...prev.slice(-19), analysis.entities]);
    setRedoStack([]);
  };

  const syncEntitiesWithServer = async (targetEntities: DetectedEntity[]) => {
    if (!analysis) return;
    // Sync selection/category/transformation changes cleanly via bulk/individual or reload
    for (const ent of targetEntities) {
      const curr = analysis.entities.find((e) => e.id === ent.id);
      if (
        curr &&
        (curr.selected !== ent.selected ||
          curr.entity_type !== ent.entity_type ||
          curr.transformation !== ent.transformation)
      ) {
        await analysisApi.updateEntity(analysis.analysis_id, ent.id, {
          selected: ent.selected,
          entity_type: ent.entity_type,
          transformation: ent.transformation ?? "",
        });
      }
    }
    const refreshed = await analysisApi.getAnalysis(analysis.analysis_id);
    setAnalysis(refreshed);
  };

  const handleUndo = async () => {
    if (undoStack.length === 0 || !analysis) return;
    const prevSnapshot = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setRedoStack((r) => [...r, analysis.entities]);
    await syncEntitiesWithServer(prevSnapshot);
  };

  const handleRedo = async () => {
    if (redoStack.length === 0 || !analysis) return;
    const nextSnapshot = redoStack[redoStack.length - 1];
    setRedoStack((r) => r.slice(0, -1));
    setUndoStack((u) => [...u, analysis.entities]);
    await syncEntitiesWithServer(nextSnapshot);
  };

  const handleToggleEntity = async (ent: DetectedEntity, applyIdentical = false) => {
    if (!analysis) return;
    pushUndoSnapshot();
    setSaveState("saving");
    try {
      const updated = await analysisApi.updateEntity(analysis.analysis_id, ent.id, {
        selected: !ent.selected,
        apply_to_identical: applyIdentical,
      });
      setAnalysis(updated);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  };

  const handleChangeCategory = async (ent: DetectedEntity, entity_type: string) => {
    if (!analysis) return;
    pushUndoSnapshot();
    setSaveState("saving");
    try {
      const updated = await analysisApi.updateEntity(analysis.analysis_id, ent.id, { entity_type });
      setAnalysis(updated);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  };

  const handleChangeTransformation = async (ent: DetectedEntity, transformation: RedactionMethod | "") => {
    if (!analysis) return;
    pushUndoSnapshot();
    setSaveState("saving");
    try {
      const updated = await analysisApi.updateEntity(analysis.analysis_id, ent.id, { transformation });
      setAnalysis(updated);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  };

  const handleDeleteEntity = async (entId: string) => {
    if (!analysis) return;
    pushUndoSnapshot();
    setSaveState("saving");
    try {
      const updated = await analysisApi.deleteEntity(analysis.analysis_id, entId);
      setAnalysis(updated);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  };

  const handleBulkAction = async (
    action: "select_all" | "deselect_all" | "select_category" | "deselect_category" | "reset",
    category?: string
  ) => {
    if (!analysis) return;
    pushUndoSnapshot();
    setSaveState("saving");
    try {
      const updated = await analysisApi.bulkReview(analysis.analysis_id, { action, category });
      setAnalysis(updated);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  };

  const handleAddManualEntity = async () => {
    if (!analysis || !pendingManual) return;
    pushUndoSnapshot();
    setSaveState("saving");
    try {
      const updated = await analysisApi.addEntity(analysis.analysis_id, {
        text: pendingManual.text,
        entity_type: manualCategory,
        start: pendingManual.start,
        end: pendingManual.end,
        selected: true,
      });
      setAnalysis(updated);
      setPendingManual(null);
      window.getSelection()?.removeAllRanges();
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  };

  const handleSelectEntityFocus = (entityId: string) => {
    setActiveEntityId(entityId);
    const ent = analysis?.entities.find((e) => e.id === entityId);
    if (ent?.page_number) {
      setPdfPage(ent.page_number);
    }
  };

  const filteredEntities = useMemo(() => {
    if (!analysis) return [];
    return analysis.entities.filter((e) => {
      if (catFilter !== "ALL" && e.entity_type !== catFilter) return false;
      if (sourceFilter !== "ALL" && e.source !== sourceFilter) return false;
      if (confFilter !== "ALL" && e.confidence_tier !== confFilter) return false;
      if (riskFilter !== "ALL" && e.risk_level !== riskFilter) return false;
      if (selectedOnly && !e.selected) return false;
      if (search && !e.text.toLowerCase().includes(search.toLowerCase())) return false;
      return true;
    });
  }, [analysis, catFilter, sourceFilter, confFilter, riskFilter, selectedOnly, search]);

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const e of analysis?.entities || []) {
      counts[e.entity_type] = (counts[e.entity_type] || 0) + 1;
    }
    return counts;
  }, [analysis]);

  if (loading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading review workspace...</div>;
  }
  if (error || !analysis) {
    return (
      <div className="p-8 text-sm text-rose-500">
        {error || "Analysis not found."}
      </div>
    );
  }

  const totalCount = analysis.entities.length;
  const selectedCount = analysis.entities.filter((e) => e.selected).length;
  const excludedCount = totalCount - selectedCount;
  const lowConfCount = analysis.entities.filter((e) => e.confidence_tier === "low").length;
  const manualCount = analysis.entities.filter((e) => e.source === "manual").length;

  return (
    <div className="flex h-[calc(100vh-7rem)] flex-col gap-3">
      {/* Top Workspace Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-2.5">
        <div className="flex items-center gap-3 min-w-0">
          <FileText className="h-5 w-5 text-primary shrink-0" />
          <div className="min-w-0">
            <h1 className="truncate text-sm font-bold">{analysis.title}</h1>
            <div className="text-xs text-muted-foreground">
              {analysis.input_format.toUpperCase()} · {analysis.word_count} words ·{" "}
              {formatDuration(analysis.processing_time_ms)}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge
            variant={
              saveState === "saved" ? "success" : saveState === "saving" ? "warning" : "danger"
            }
          >
            {saveState === "saved"
              ? "All changes saved"
              : saveState === "saving"
              ? "Saving changes..."
              : "Failed to save"}
          </Badge>
          <Button size="sm" variant="outline" onClick={handleUndo} disabled={undoStack.length === 0}>
            <Undo2 className="h-3.5 w-3.5" /> Undo
          </Button>
          <Button size="sm" variant="outline" onClick={handleRedo} disabled={redoStack.length === 0}>
            <Redo2 className="h-3.5 w-3.5" /> Redo
          </Button>
          <Button size="sm" variant="outline" onClick={() => handleBulkAction("reset")}>
            <RotateCcw className="h-3.5 w-3.5" /> Reset
          </Button>
          <Button size="sm" onClick={() => navigate(`/export/${analysis.analysis_id}`)}>
            Preview & Export <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {/* Warnings */}
      {(analysis.unsupported_warnings.length > 0 || excludedCount > 0) && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-700 dark:text-amber-300">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {analysis.unsupported_warnings.length > 0 && (
            <span>
              <strong>Partial analysis notice:</strong> {analysis.unsupported_warnings[0].description}
            </span>
          )}
          {excludedCount > 0 && (
            <span>
              <strong>{excludedCount}</strong> detected entity(ies) are currently excluded from redaction.
            </span>
          )}
        </div>
      )}

      {/* Three-Panel Workspace */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-12">
        {/* Left Panel: Filters & Categories */}
        <div className="flex flex-col gap-3 overflow-y-auto rounded-xl border border-border bg-card p-3 lg:col-span-3">
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search entities..."
              className="w-full rounded-lg border border-border bg-background pl-8 pr-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/40"
            />
          </div>

          <div className="flex gap-1.5">
            <Button size="sm" variant="outline" className="flex-1 text-xs" onClick={() => handleBulkAction("select_all")}>
              <CheckSquare className="h-3.5 w-3.5" /> Select All
            </Button>
            <Button size="sm" variant="outline" className="flex-1 text-xs" onClick={() => handleBulkAction("deselect_all")}>
              <Square className="h-3.5 w-3.5" /> Deselect
            </Button>
          </div>

          <label className="flex items-center gap-2 text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={selectedOnly}
              onChange={(e) => setSelectedOnly(e.target.checked)}
              className="rounded accent-primary"
            />
            <span>Show selected only</span>
          </label>

          <div className="grid grid-cols-2 gap-1.5 text-xs">
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="rounded-md border border-border bg-background px-2 py-1"
            >
              <option value="ALL">All Sources</option>
              <option value="hybrid">Hybrid</option>
              <option value="ai">AI Only</option>
              <option value="regex">Regex</option>
              <option value="manual">Manual</option>
            </select>
            <select
              value={confFilter}
              onChange={(e) => setConfFilter(e.target.value)}
              className="rounded-md border border-border bg-background px-2 py-1"
            >
              <option value="ALL">All Confidence</option>
              <option value="high">High (≥0.95)</option>
              <option value="medium">Medium</option>
              <option value="low">Low (&lt;0.70)</option>
              <option value="pattern">Pattern</option>
            </select>
            <select
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="col-span-2 rounded-md border border-border bg-background px-2 py-1"
            >
              <option value="ALL">All Risk Levels</option>
              <option value="high">High Risk</option>
              <option value="medium">Medium Risk</option>
              <option value="low">Low Risk</option>
            </select>
          </div>

          <div className="space-y-1 border-t border-border pt-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              Categories
            </div>
            <button
              onClick={() => setCatFilter("ALL")}
              className={cn(
                "flex w-full items-center justify-between rounded-md px-2 py-1.5 text-xs",
                catFilter === "ALL" ? "bg-primary/10 text-primary font-semibold" : "hover:bg-muted"
              )}
            >
              <span>All Categories</span>
              <span>{totalCount}</span>
            </button>
            {Object.entries(categoryCounts).map(([cat, count]) => {
              const info = catMap[cat];
              return (
                <button
                  key={cat}
                  onClick={() => setCatFilter(cat)}
                  className={cn(
                    "flex w-full items-center justify-between rounded-md px-2 py-1.5 text-xs",
                    catFilter === cat ? "bg-primary/10 text-primary font-semibold" : "hover:bg-muted"
                  )}
                >
                  <span className="flex items-center gap-2 truncate">
                    <span
                      className="h-2.5 w-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: info?.color || "#6366f1" }}
                    />
                    <span className="truncate">{info?.display_name || cat}</span>
                  </span>
                  <span>{count}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Center Panel: Document Viewer */}
        <div className="flex flex-col overflow-hidden rounded-xl border border-border bg-card lg:col-span-5">
          <div className="flex items-center justify-between border-b border-border px-4 py-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Document Preview
            </span>
            <div className="flex items-center gap-2">
              {analysis.input_format === "pdf" && (
                <div className="flex rounded-md border border-border p-0.5 text-xs">
                  <button
                    onClick={() => setViewMode("visual")}
                    className={cn(
                      "rounded px-2 py-0.5",
                      viewMode === "visual" ? "bg-primary text-primary-foreground" : "text-muted-foreground"
                    )}
                  >
                    <Eye className="inline h-3 w-3 mr-1" />
                    PDF View
                  </button>
                  <button
                    onClick={() => setViewMode("text")}
                    className={cn(
                      "rounded px-2 py-0.5",
                      viewMode === "text" ? "bg-primary text-primary-foreground" : "text-muted-foreground"
                    )}
                  >
                    Text View
                  </button>
                </div>
              )}
            </div>
          </div>

          {pendingManual && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-primary/5 px-4 py-2 text-xs">
              <span>
                Add manual PII: <strong className="font-mono">"{pendingManual.text}"</strong>
              </span>
              <div className="flex items-center gap-2">
                <select
                  value={manualCategory}
                  onChange={(e) => setManualCategory(e.target.value)}
                  className="rounded border border-border bg-background px-2 py-1 text-xs"
                >
                  {categories.map((c) => (
                    <option key={c.category} value={c.category}>
                      {c.display_name}
                    </option>
                  ))}
                </select>
                <Button size="sm" onClick={handleAddManualEntity}>
                  <PlusCircle className="h-3.5 w-3.5" /> Add
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setPendingManual(null)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}

          <div className="flex-1 overflow-y-auto p-4">
            {analysis.input_format === "pdf" && viewMode === "visual" ? (
              <PdfViewer
                url={analysisApi.sourceDocumentUrl(analysis.analysis_id)}
                entities={analysis.entities}
                categories={categories}
                activeEntityId={activeEntityId}
                targetPage={pdfPage}
                onPageChange={setPdfPage}
                onSelectEntity={handleSelectEntityFocus}
              />
            ) : (
              <TextHighlighter
                text={analysis.text}
                entities={analysis.entities}
                categories={categories}
                activeEntityId={activeEntityId}
                onSelectEntity={handleSelectEntityFocus}
                onManualSelection={(start, end, text) => setPendingManual({ start, end, text })}
              />
            )}
          </div>
          {viewMode === "text" && (
            <div className="border-t border-border px-4 py-1.5 text-[11px] text-muted-foreground">
              Tip: Highlight any text span above to manually tag a missed PII entity.
            </div>
          )}
        </div>

        {/* Right Panel: Entity Review Cards */}
        <div className="flex flex-col overflow-hidden rounded-xl border border-border bg-card lg:col-span-4">
          <div className="flex items-center justify-between border-b border-border px-4 py-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Detected Entities ({filteredEntities.length})
            </span>
            <div className="flex gap-2 text-[11px] text-muted-foreground">
              <span>Selected: <strong className="text-foreground">{selectedCount}</strong></span>
              <span>Low: <strong className="text-amber-500">{lowConfCount}</strong></span>
              <span>Manual: <strong className="text-primary">{manualCount}</strong></span>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
            {filteredEntities.length === 0 ? (
              <div className="py-10 text-center text-xs text-muted-foreground">
                No entities match the current filters.
              </div>
            ) : (
              filteredEntities.map((ent) => {
                const info = catMap[ent.entity_type];
                const isActive = ent.id === activeEntityId;
                return (
                  <div
                    key={ent.id}
                    onClick={() => handleSelectEntityFocus(ent.id)}
                    className={cn(
                      "rounded-lg border p-3 transition-all cursor-pointer space-y-2",
                      isActive ? "border-primary ring-1 ring-primary/40 bg-primary/5" : "border-border hover:bg-muted/30",
                      !ent.selected && "opacity-65"
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <label
                        className="flex items-start gap-2 cursor-pointer min-w-0"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          checked={ent.selected}
                          onChange={() => handleToggleEntity(ent)}
                          className="mt-1 rounded accent-primary"
                        />
                        <span className="font-mono text-xs font-semibold break-all">{ent.text}</span>
                      </label>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteEntity(ent.id);
                        }}
                        className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-rose-500"
                        title="Remove detection"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant={ent.source === "ai" ? "ai" : ent.source === "hybrid" ? "default" : "secondary"}>
                        {ent.source.toUpperCase()}
                      </Badge>
                      <Badge
                        variant={
                          ent.risk_level === "high"
                            ? "danger"
                            : ent.risk_level === "medium"
                            ? "warning"
                            : "secondary"
                        }
                      >
                        {ent.risk_level} risk
                      </Badge>
                      {ent.score !== null && (
                        <span className="text-[11px] font-mono text-muted-foreground">
                          {(ent.score * 100).toFixed(0)}%
                        </span>
                      )}
                      {ent.page_number && (
                        <span className="text-[11px] text-muted-foreground">p.{ent.page_number}</span>
                      )}
                    </div>

                    <p className="text-[11px] text-muted-foreground leading-snug">{ent.reason}</p>

                    <div
                      className="grid grid-cols-2 gap-1.5 pt-1"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <select
                        value={ent.entity_type}
                        onChange={(e) => handleChangeCategory(ent, e.target.value)}
                        className="rounded border border-border bg-background px-2 py-1 text-[11px]"
                        style={{ borderLeftWidth: 3, borderLeftColor: info?.color || "#6366f1" }}
                      >
                        {categories.map((c) => (
                          <option key={c.category} value={c.category}>
                            {c.display_name}
                          </option>
                        ))}
                      </select>

                      <select
                        value={ent.transformation || ""}
                        onChange={(e) =>
                          handleChangeTransformation(ent, e.target.value as RedactionMethod | "")
                        }
                        className="rounded border border-border bg-background px-2 py-1 text-[11px]"
                      >
                        <option value="">Default Method</option>
                        <option value="redact">Redact (████)</option>
                        <option value="mask">Mask</option>
                        <option value="replace">Replace ([TYPE])</option>
                        <option value="pseudonymize">Pseudonymize</option>
                      </select>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
