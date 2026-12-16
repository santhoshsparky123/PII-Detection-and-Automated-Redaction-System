import { useEffect, useRef, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import type { CategoryInfo, DetectedEntity } from "@/types";
import { Button } from "@/components/common/Button";
import { useAuthStore } from "@/store/useAuthStore";

pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url
).toString();

interface PdfViewerProps {
  url: string;
  entities: DetectedEntity[];
  categories: CategoryInfo[];
  activeEntityId: string | null;
  targetPage: number;
  onPageChange: (page: number) => void;
  onSelectEntity: (entityId: string) => void;
  showOverlays?: boolean;
}

export function PdfViewer({
  url,
  entities,
  categories,
  activeEntityId,
  targetPage,
  onPageChange,
  onSelectEntity,
  showOverlays = true,
}: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [numPages, setNumPages] = useState(0);
  const [scale, setScale] = useState(1.15);
  const [viewportSize, setViewportSize] = useState({ width: 0, height: 0 });
  const [loadError, setLoadError] = useState<string | null>(null);

  const catColorMap = Object.fromEntries(categories.map((c) => [c.category, c.color]));

  useEffect(() => {
    let cancelled = false;
    setLoadError(null);
    const token = useAuthStore.getState().accessToken;
    const task = pdfjsLib.getDocument({
      url,
      httpHeaders: token ? { Authorization: `Bearer ${token}` } : undefined,
      withCredentials: true,
    });
    task.promise
      .then((doc) => {
        if (!cancelled) {
          setPdfDoc(doc);
          setNumPages(doc.numPages);
        }
      })
      .catch((err) => {
        if (!cancelled) setLoadError(err?.message || "Failed to load PDF preview.");
      });
    return () => {
      cancelled = true;
      task.destroy();
    };
  }, [url]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let renderTask: pdfjsLib.RenderTask | null = null;
    let cancelled = false;

    const pageNum = Math.min(Math.max(1, targetPage), pdfDoc.numPages);
    pdfDoc.getPage(pageNum).then((page) => {
      if (cancelled || !canvasRef.current) return;
      const viewport = page.getViewport({ scale });
      const canvas = canvasRef.current;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      canvas.width = viewport.width;
      canvas.height = viewport.height;
      setViewportSize({ width: viewport.width, height: viewport.height });

      renderTask = page.render({ canvasContext: ctx, viewport });
    });

    return () => {
      cancelled = true;
      if (renderTask) renderTask.cancel();
    };
  }, [pdfDoc, targetPage, scale]);

  const pageEntities = entities.filter(
    (e) => e.bounding_boxes.some((b) => b.page === targetPage)
  );

  if (loadError) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border border-border bg-muted/30 p-4 text-sm text-rose-500">
        {loadError}
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center space-y-3">
      <div className="flex w-full items-center justify-between rounded-lg border border-border bg-muted/30 px-3 py-1.5">
        <div className="flex items-center gap-1.5">
          <Button
            size="sm"
            variant="ghost"
            disabled={targetPage <= 1}
            onClick={() => onPageChange(targetPage - 1)}
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <span className="text-xs font-medium">
            Page {targetPage} of {numPages || 1}
          </span>
          <Button
            size="sm"
            variant="ghost"
            disabled={targetPage >= numPages}
            onClick={() => onPageChange(targetPage + 1)}
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>

        <div className="flex items-center gap-1.5">
          <Button size="sm" variant="ghost" onClick={() => setScale((s) => Math.max(0.6, s - 0.15))}>
            <ZoomOut className="h-4 w-4" />
          </Button>
          <span className="text-xs font-mono w-12 text-center">{Math.round(scale * 100)}%</span>
          <Button size="sm" variant="ghost" onClick={() => setScale((s) => Math.min(2.2, s + 0.15))}>
            <ZoomIn className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="overflow-auto max-w-full rounded-lg border border-border bg-white shadow-sm">
        <div className="relative" style={{ width: viewportSize.width, height: viewportSize.height }}>
          <canvas ref={canvasRef} className="block" />
          {showOverlays &&
            pageEntities.map((ent) =>
              ent.bounding_boxes
                .filter((b) => b.page === targetPage)
                .map((box, idx) => {
                  const color = catColorMap[ent.entity_type] || "#6366f1";
                  const isActive = ent.id === activeEntityId;
                  return (
                    <button
                      key={`${ent.id}-${idx}`}
                      onClick={() => onSelectEntity(ent.id)}
                      title={`${ent.entity_type}: ${ent.text}`}
                      style={{
                        left: box.x0 * scale,
                        top: box.y0 * scale,
                        width: Math.max(4, (box.x1 - box.x0) * scale),
                        height: Math.max(4, (box.y1 - box.y0) * scale),
                        borderColor: color,
                        backgroundColor: ent.selected ? `${color}33` : `${color}12`,
                      }}
                      className={`absolute rounded-sm border-2 transition-all ${
                        isActive ? "ring-2 ring-primary ring-offset-1 z-10" : "hover:opacity-90"
                      } ${!ent.selected ? "border-dashed opacity-60" : ""}`}
                    />
                  );
                })
            )}
        </div>
      </div>
    </div>
  );
}
