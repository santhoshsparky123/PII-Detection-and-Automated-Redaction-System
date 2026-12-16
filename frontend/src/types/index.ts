export type DetectionMode = "hybrid" | "ai_only" | "regex_only";
export type RedactionMethod = "redact" | "mask" | "replace" | "pseudonymize";
export type RiskLevel = "high" | "medium" | "low";
export type DetectionSource = "regex" | "ai" | "hybrid" | "manual";
export type ConfidenceTier = "high" | "medium" | "low" | "manual" | "pattern";
export type AnalysisStatus =
  | "queued"
  | "validating"
  | "extracting"
  | "detecting_regex"
  | "detecting_ai"
  | "resolving"
  | "ready"
  | "failed";

export interface BoundingBox {
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface DetectionEvidence {
  ai_score?: number | null;
  ai_label?: string | null;
  regex_pattern?: string | null;
  regex_validation?: string | null;
  heuristic_score?: number | null;
  context_adjustment?: string | null;
}

export interface DetectedEntity {
  id: string;
  text: string;
  entity_type: string;
  start: number;
  end: number;
  score: number | null;
  source: DetectionSource;
  validation_status: string;
  risk_level: RiskLevel;
  confidence_tier: ConfidenceTier;
  selected: boolean;
  page_number: number | null;
  bounding_boxes: BoundingBox[];
  reason: string;
  transformation: RedactionMethod | null;
  evidence: DetectionEvidence;
}

export interface MaskingConfig {
  visible_start: number;
  visible_end: number;
  mask_char: string;
}

export interface AnalysisConfig {
  detection_mode: DetectionMode;
  ai_threshold: number;
  enabled_categories: string[] | null;
  default_redaction_method: RedactionMethod;
  masking_config: MaskingConfig;
  preset: string;
}

export interface DocumentPageInfo {
  page_number: number;
  width: number;
  height: number;
  has_text: boolean;
  has_images: boolean;
}

export interface DocxBlockInfo {
  block_type: "paragraph" | "heading" | "table" | "header" | "footer";
  level?: number | null;
  text: string;
  start: number;
  end: number;
  rows?: Array<Array<{ text: string; start: number; end: number }>> | null;
}

export interface UnsupportedRegionWarning {
  region_type: string;
  page_number?: number | null;
  description: string;
}

export interface VerificationReport {
  passed: boolean;
  verified_at: string;
  selected_entities_processed: number;
  unexpected_retained_count: number;
  retained_findings: string[];
  second_pass_pii_count: number;
  unsupported_warnings: string[];
  output_modes: Record<string, string>;
  notes: string[];
}

export interface AnalysisDetail {
  analysis_id: string;
  title: string;
  input_format: "text" | "pdf" | "docx";
  status: AnalysisStatus;
  stage_label: string;
  created_at: string;
  expires_at: string;
  processing_time_ms: number | null;
  char_count: number;
  word_count: number;
  page_count: number | null;
  text: string;
  entities: DetectedEntity[];
  config: AnalysisConfig;
  pages: DocumentPageInfo[];
  docx_blocks: DocxBlockInfo[];
  unsupported_warnings: UnsupportedRegionWarning[];
  verification: VerificationReport | null;
  redacted_formats_ready: string[];
  model_name: string;
  error: string | null;
}

export interface TransformedSpan {
  entity_id: string;
  entity_type: string;
  original_start: number;
  original_end: number;
  redacted_start: number;
  redacted_end: number;
  replacement: string;
  method: RedactionMethod;
}

export interface RedactionPreviewResponse {
  analysis_id: string;
  redacted_text: string;
  transformed_count: number;
  spans: TransformedSpan[];
}

export interface RedactionApplyResponse {
  analysis_id: string;
  redacted_text: string;
  generated_formats: string[];
  verification: VerificationReport;
  generation_time_ms: number;
}

export interface CategoryInfo {
  category: string;
  display_name: string;
  group: string;
  description: string;
  color: string;
  default_risk_level: RiskLevel;
  enabled_by_default: boolean;
  support_level: "reliable_pattern" | "hybrid" | "experimental_zero_shot";
  gliner_labels: string[];
}

export interface ModelStatus {
  model_name: string;
  status: "unloaded" | "loading" | "ready" | "failed";
  device: string;
  max_sequence_length: number | null;
  default_threshold: number;
  error: string | null;
}

export interface HealthStatus {
  status: string;
  app_name: string;
  version: string;
  libreoffice_available: boolean;
  active_sessions: number;
  database?: { connected: boolean; status: string; detail?: string } | null;
}

export interface UserPublic {
  id: string;
  username: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserPublic;
}

export interface UserProfile extends UserPublic {
  total_documents: number;
  total_analyses: number;
  storage_used_bytes: number;
  storage_limit_bytes: number;
}

export interface UserPreferences {
  theme: "light" | "dark" | "system";
  default_detection_mode: DetectionMode;
  ai_confidence_threshold: number;
  default_redaction_method: RedactionMethod;
  enabled_pii_categories: string[] | null;
  masking_configuration: MaskingConfig;
  default_privacy_preset: string;
  default_export_format: "pdf" | "docx" | "txt";
  original_file_retention_days: number | null;
  output_file_retention_days: number | null;
  auto_delete_originals: boolean;
  preferences: Record<string, unknown>;
}

export interface DocumentListItem {
  id: string;
  display_name: string;
  input_type: string;
  file_extension: string;
  file_size: number;
  page_count: number | null;
  word_count: number;
  character_count: number;
  created_at: string;
  analyses_count: number;
  latest_analysis_id: string | null;
  latest_status: string | null;
  latest_entity_count: number;
  available_formats: string[];
}

export interface DocumentListResponse {
  items: DocumentListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface RedactedFileSummary {
  id: string;
  analysis_id: string;
  filename: string;
  output_format: string;
  file_size: number;
  redaction_method: string;
  review_revision: number;
  verification_status: string;
  created_at: string;
}

export interface StorageStats {
  documents_bytes: number;
  redacted_files_bytes: number;
  total_bytes: number;
  limit_bytes: number;
  document_count: number;
  redacted_file_count: number;
}

export interface ActivityLogItem {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AnalyticsSummary {
  total_documents: number;
  total_entities_detected: number;
  total_entities_redacted: number;
  pending_review_count: number;
  average_processing_time_ms: number;
  verified_exports_count: number;
}

export interface DistributionResponse {
  by_category: Array<{ category: string; display_name: string; count: number; color: string }>;
  by_source: Array<{ source: string; count: number }>;
  by_confidence: Array<{ tier: string; count: number }>;
  over_time: Array<{ timestamp: string; label: string; documents: number; entities: number }>;
}

export interface HistoryItem {
  analysis_id: string;
  title: string;
  input_format: string;
  created_at: string;
  processing_time_ms: number | null;
  total_entities: number;
  selected_entities: number;
  status: string;
  verification_passed: boolean | null;
  redacted_formats_ready: string[];
}
