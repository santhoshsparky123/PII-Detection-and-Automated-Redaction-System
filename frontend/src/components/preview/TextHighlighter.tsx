import { useMemo, useRef } from "react";
import type { CategoryInfo, DetectedEntity } from "@/types";

interface TextHighlighterProps {
  text: string;
  entities: DetectedEntity[];
  categories: CategoryInfo[];
  activeEntityId: string | null;
  onSelectEntity: (entityId: string) => void;
  onManualSelection?: (start: number, end: number, selectedText: string) => void;
}

/**
 * Convert a browser UTF-16 code unit offset into a Unicode code-point offset
 * matching Python string indexing.
 */
function utf16ToCodePointOffset(str: string, utf16Offset: number): number {
  return [...str.slice(0, utf16Offset)].length;
}

export function TextHighlighter({
  text,
  entities,
  categories,
  activeEntityId,
  onSelectEntity,
  onManualSelection,
}: TextHighlighterProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const catColorMap = useMemo(
    () => Object.fromEntries(categories.map((c) => [c.category, c.color])),
    [categories]
  );

  // Build non-overlapping segments from sorted entities
  const segments = useMemo(() => {
    const sorted = [...entities]
      .filter((e) => e.start >= 0 && e.end <= [...text].length && e.end > e.start)
      .sort((a, b) => a.start - b.start || (b.selected ? 1 : 0) - (a.selected ? 1 : 0));

    const chars = [...text];
    const parts: Array<{ type: "text"; content: string } | { type: "entity"; entity: DetectedEntity; content: string }> = [];
    let cursor = 0;

    for (const ent of sorted) {
      if (ent.start < cursor) continue; // skip overlapping in inline view
      if (ent.start > cursor) {
        parts.push({ type: "text", content: chars.slice(cursor, ent.start).join("") });
      }
      parts.push({
        type: "entity",
        entity: ent,
        content: chars.slice(ent.start, ent.end).join(""),
      });
      cursor = ent.end;
    }
    if (cursor < chars.length) {
      parts.push({ type: "text", content: chars.slice(cursor).join("") });
    }
    return parts;
  }, [text, entities]);

  const handleMouseUp = () => {
    if (!onManualSelection || !containerRef.current) return;
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) return;

    const range = sel.getRangeAt(0);
    if (!containerRef.current.contains(range.commonAncestorContainer)) return;

    // Compute UTF-16 offset relative to container textContent
    const preRange = range.cloneRange();
    preRange.selectNodeContents(containerRef.current);
    preRange.setEnd(range.startContainer, range.startOffset);
    const utf16Start = preRange.toString().length;
    const selectedStr = range.toString();
    if (!selectedStr.trim()) return;

    const utf16End = utf16Start + selectedStr.length;
    const cpStart = utf16ToCodePointOffset(text, utf16Start);
    const cpEnd = utf16ToCodePointOffset(text, utf16End);

    if (cpEnd > cpStart) {
      onManualSelection(cpStart, cpEnd, selectedStr);
    }
  };

  return (
    <div
      ref={containerRef}
      onMouseUp={handleMouseUp}
      className="whitespace-pre-wrap break-words font-mono text-sm leading-relaxed select-text"
    >
      {segments.map((seg, idx) => {
        if (seg.type === "text") {
          return <span key={idx}>{seg.content}</span>;
        }
        const ent = seg.entity;
        const color = catColorMap[ent.entity_type] || "#6366f1";
        const isActive = ent.id === activeEntityId;

        return (
          <mark
            key={ent.id}
            onClick={() => onSelectEntity(ent.id)}
            style={{
              backgroundColor: ent.selected ? `${color}28` : "transparent",
              borderBottom: `2px ${ent.selected ? "solid" : "dashed"} ${color}`,
              color: "inherit",
            }}
            className={`cursor-pointer rounded px-0.5 transition-all ${
              isActive ? "ring-2 ring-primary ring-offset-1" : ""
            } ${!ent.selected ? "opacity-60" : ""}`}
            title={`${ent.entity_type} (${ent.source})`}
          >
            {seg.content}
          </mark>
        );
      })}
    </div>
  );
}
