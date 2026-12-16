import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  CategoryInfo,
  DetectionMode,
  HealthStatus,
  MaskingConfig,
  ModelStatus,
  RedactionMethod,
  UserPreferences,
} from "@/types";
import { healthApi, usersApi } from "@/services/api";

interface AppState {
  theme: "light" | "dark";
  defaultDetectionMode: DetectionMode;
  defaultAiThreshold: number;
  defaultRedactionMethod: RedactionMethod;
  enabledCategories: string[] | null;
  maskingConfig: MaskingConfig;
  defaultPrivacyPreset: string;
  defaultExportFormat: "pdf" | "docx" | "txt";
  originalFileRetentionDays: number | null;
  outputFileRetentionDays: number | null;
  autoDeleteOriginals: boolean;
  sidebarCollapsed: boolean;

  categories: CategoryInfo[];
  modelStatus: ModelStatus | null;
  healthStatus: HealthStatus | null;
  backendConnected: boolean;

  setTheme: (theme: "light" | "dark") => void;
  toggleTheme: () => void;
  setDefaultDetectionMode: (mode: DetectionMode) => void;
  setDefaultAiThreshold: (threshold: number) => void;
  setDefaultRedactionMethod: (method: RedactionMethod) => void;
  setEnabledCategories: (cats: string[] | null) => void;
  setMaskingConfig: (cfg: MaskingConfig) => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  applyServerPreferences: (prefs: UserPreferences) => void;
  loadUserPreferences: () => Promise<void>;
  fetchBackendStatus: () => Promise<void>;
  fetchCategories: () => Promise<void>;
}

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      theme: "light",
      defaultDetectionMode: "hybrid",
      defaultAiThreshold: 0.3,
      defaultRedactionMethod: "redact",
      enabledCategories: null,
      maskingConfig: { visible_start: 1, visible_end: 4, mask_char: "X" },
      defaultPrivacyPreset: "general",
      defaultExportFormat: "pdf",
      originalFileRetentionDays: 30,
      outputFileRetentionDays: 30,
      autoDeleteOriginals: false,
      sidebarCollapsed: false,

      categories: [],
      modelStatus: null,
      healthStatus: null,
      backendConnected: false,

      setTheme: (theme) => {
        document.documentElement.classList.toggle("dark", theme === "dark");
        set({ theme });
      },
      toggleTheme: () => {
        const next = get().theme === "light" ? "dark" : "light";
        document.documentElement.classList.toggle("dark", next === "dark");
        set({ theme: next });
      },
      setDefaultDetectionMode: (defaultDetectionMode) => set({ defaultDetectionMode }),
      setDefaultAiThreshold: (defaultAiThreshold) => set({ defaultAiThreshold }),
      setDefaultRedactionMethod: (defaultRedactionMethod) => set({ defaultRedactionMethod }),
      setEnabledCategories: (enabledCategories) => set({ enabledCategories }),
      setMaskingConfig: (maskingConfig) => set({ maskingConfig }),
      setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),

      applyServerPreferences: (prefs) => {
        const resolvedTheme =
          prefs.theme === "system"
            ? window.matchMedia("(prefers-color-scheme: dark)").matches
              ? "dark"
              : "light"
            : prefs.theme;
        document.documentElement.classList.toggle("dark", resolvedTheme === "dark");
        set({
          theme: resolvedTheme,
          defaultDetectionMode: prefs.default_detection_mode,
          defaultAiThreshold: prefs.ai_confidence_threshold,
          defaultRedactionMethod: prefs.default_redaction_method,
          enabledCategories: prefs.enabled_pii_categories,
          maskingConfig: prefs.masking_configuration,
          defaultPrivacyPreset: prefs.default_privacy_preset,
          defaultExportFormat: prefs.default_export_format,
          originalFileRetentionDays: prefs.original_file_retention_days,
          outputFileRetentionDays: prefs.output_file_retention_days,
          autoDeleteOriginals: prefs.auto_delete_originals,
        });
      },

      loadUserPreferences: async () => {
        try {
          const prefs = await usersApi.getPreferences();
          get().applyServerPreferences(prefs);
        } catch {
          // ignore if unauthenticated
        }
      },

      fetchBackendStatus: async () => {
        try {
          const [health, model] = await Promise.all([
            healthApi.getHealth(),
            healthApi.getModelStatus(),
          ]);
          set({ healthStatus: health, modelStatus: model, backendConnected: true });
        } catch {
          set({ backendConnected: false });
        }
      },

      fetchCategories: async () => {
        try {
          const cats = await healthApi.getCategories();
          set({ categories: cats });
          if (get().enabledCategories === null) {
            set({ enabledCategories: cats.filter((c) => c.enabled_by_default).map((c) => c.category) });
          }
        } catch {
          // ignore
        }
      },
    }),
    {
      name: "privacyshield-preferences",
      partialize: (state) => ({
        theme: state.theme,
        sidebarCollapsed: state.sidebarCollapsed,
      }),
    }
  )
);
