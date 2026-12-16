import { describe, it, expect } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { TextHighlighter } from "@/components/preview/TextHighlighter";
import { Privacy_Presets } from "./helpers";
import type { CategoryInfo, DetectedEntity } from "@/types";

const MOCK_CATS: CategoryInfo[] = [
  {
    category: "PERSON",
    display_name: "Full Name",
    group: "Personal Information",
    description: "Name",
    color: "#8B5CF6",
    default_risk_level: "high",
    enabled_by_default: true,
    support_level: "hybrid",
    gliner_labels: ["name"],
  },
  {
    category: "EMAIL",
    display_name: "Email Address",
    group: "Contact Information",
    description: "Email",
    color: "#3B82F6",
    default_risk_level: "high",
    enabled_by_default: true,
    support_level: "reliable_pattern",
    gliner_labels: ["email address"],
  },
];

const MOCK_ENTITIES: DetectedEntity[] = [
  {
    id: "e1",
    text: "Arun Kumar",
    entity_type: "PERSON",
    start: 8,
    end: 18,
    score: 0.94,
    source: "ai",
    validation_status: "ai_predicted",
    risk_level: "high",
    confidence_tier: "medium",
    selected: true,
    page_number: null,
    bounding_boxes: [],
    reason: "GLiNER",
    transformation: null,
    evidence: {},
  },
];

describe("TextHighlighter", () => {
  it("renders highlighted entity and handles click selection", () => {
    let clicked = "";
    render(
      <TextHighlighter
        text="Name is Arun Kumar."
        entities={MOCK_ENTITIES}
        categories={MOCK_CATS}
        activeEntityId={null}
        onSelectEntity={(id) => {
          clicked = id;
        }}
      />
    );
    const mark = screen.getByText("Arun Kumar");
    expect(mark).toBeInTheDocument();
    fireEvent.click(mark);
    expect(clicked).toBe("e1");
  });

  it("loads privacy presets cleanly", () => {
    expect(Privacy_Presets.length).toBeGreaterThanOrEqual(4);
  });
});
