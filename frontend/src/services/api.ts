import axios from "axios";
import type {
  ActivityLogItem,
  AnalysisConfig,
  AnalysisDetail,
  AnalysisStatus,
  AnalyticsSummary,
  AuthResponse,
  CategoryInfo,
  DistributionResponse,
  DocumentListItem,
  DocumentListResponse,
  HealthStatus,
  HistoryItem,
  MaskingConfig,
  ModelStatus,
  RedactedFileSummary,
  RedactionApplyResponse,
  RedactionMethod,
  RedactionPreviewResponse,
  StorageStats,
  UserPreferences,
  UserProfile,
  UserPublic,
} from "@/types";
import { useAuthStore } from "@/store/useAuthStore";

export const api = axios.create({
  baseURL: "/api",
  timeout: 120000,
  withCredentials: true,
});

// Attach in-memory JWT access token to every request
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken;
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Single-flight refresh queue to prevent concurrent refresh storms
let refreshPromise: Promise<string | null> | null = null;

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config as (typeof error.config & { _retry?: boolean }) | undefined;
    const status = error.response?.status;
    const url = original?.url || "";

    const isAuthRoute =
      url.includes("/auth/login") ||
      url.includes("/auth/register") ||
      url.includes("/auth/refresh");

    if (status === 401 && original && !original._retry && !isAuthRoute) {
      original._retry = true;
      try {
        if (!refreshPromise) {
          refreshPromise = axios
            .post<AuthResponse>("/api/auth/refresh", {}, { withCredentials: true })
            .then((res) => {
              useAuthStore.getState().setAuth(res.data.user, res.data.access_token);
              return res.data.access_token;
            })
            .catch(() => {
              useAuthStore.getState().clearAuth();
              return null;
            })
            .finally(() => {
              refreshPromise = null;
            });
        }
        const newToken = await refreshPromise;
        if (newToken) {
          original.headers = original.headers || {};
          original.headers.Authorization = `Bearer ${newToken}`;
          return api(original);
        }
      } catch {
        useAuthStore.getState().clearAuth();
      }
    }
    return Promise.reject(error);
  }
);

export async function downloadAuthenticatedBlob(url: string, fallbackFilename: string): Promise<void> {
  const res = await api.get(url, { responseType: "blob" });
  const disp = res.headers["content-disposition"] as string | undefined;
  let filename = fallbackFilename;
  if (disp) {
    const match = /filename="?([^"]+)"?/i.exec(disp);
    if (match?.[1]) filename = match[1];
  }
  const blobUrl = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(blobUrl);
}

export const authApi = {
  register: async (payload: {
    full_name: string;
    username: string;
    email: string;
    password: string;
  }): Promise<UserPublic> => (await api.post("/auth/register", payload)).data,

  login: async (identifier: string, password: string): Promise<AuthResponse> =>
    (await api.post("/auth/login", { identifier, password })).data,

  refresh: async (): Promise<AuthResponse> => (await api.post("/auth/refresh")).data,

  logout: async (): Promise<void> => {
    await api.post("/auth/logout");
  },

  logoutAll: async (): Promise<void> => {
    await api.post("/auth/logout-all");
  },

  me: async (): Promise<UserPublic> => (await api.get("/auth/me")).data,
};

export const usersApi = {
  getProfile: async (): Promise<UserProfile> => (await api.get("/users/profile")).data,
  updateProfile: async (payload: {
    full_name?: string;
    username?: string;
    email?: string;
    current_password?: string;
  }): Promise<UserProfile> => (await api.patch("/users/profile", payload)).data,

  changePassword: async (current_password: string, new_password: string): Promise<void> => {
    await api.post("/users/change-password", { current_password, new_password });
  },

  deleteAccount: async (password: string): Promise<void> => {
    await api.delete("/users/account", { data: { password } });
  },

  getPreferences: async (): Promise<UserPreferences> => (await api.get("/users/preferences")).data,
  updatePreferences: async (payload: Partial<UserPreferences>): Promise<UserPreferences> =>
    (await api.patch("/users/preferences", payload)).data,
  resetPreferences: async (): Promise<UserPreferences> =>
    (await api.post("/users/preferences/reset")).data,
};

export const documentsApi = {
  list: async (params?: {
    search?: string;
    input_type?: string;
    status?: string;
    sort_by?: string;
    sort_dir?: string;
    page?: number;
    page_size?: number;
  }): Promise<DocumentListResponse> => (await api.get("/documents", { params })).data,

  rename: async (documentId: string, display_name: string): Promise<DocumentListItem> =>
    (await api.patch(`/documents/${documentId}`, { display_name })).data,

  delete: async (documentId: string): Promise<void> => {
    await api.delete(`/documents/${documentId}`);
  },

  listAnalyses: async (documentId: string): Promise<Array<Record<string, unknown>>> =>
    (await api.get(`/documents/${documentId}/analyses`)).data,

  listExports: async (documentId: string): Promise<RedactedFileSummary[]> =>
    (await api.get(`/documents/${documentId}/exports`)).data,

  reanalyze: async (documentId: string, config: AnalysisConfig): Promise<AnalysisDetail> =>
    (await api.post(`/documents/${documentId}/analyze`, config)).data,

  downloadOriginalUrl: (documentId: string) => `/documents/${documentId}/download`,
};

export const healthApi = {
  getHealth: async (): Promise<HealthStatus> => (await api.get("/health")).data,
  getModelStatus: async (): Promise<ModelStatus> => (await api.get("/model/status")).data,
  getCategories: async (): Promise<CategoryInfo[]> => (await api.get("/categories")).data,
};

export const analysisApi = {
  analyzeText: async (text: string, title: string, config: AnalysisConfig): Promise<AnalysisDetail> =>
    (await api.post("/analyze/text", { text, title, config })).data,

  analyzeDocument: async (file: File, config: AnalysisConfig): Promise<AnalysisDetail> => {
    const form = new FormData();
    form.append("file", file);
    form.append("config_json", JSON.stringify(config));
    return (await api.post("/analyze/document", form)).data;
  },

  getStatus: async (
    analysisId: string
  ): Promise<{ analysis_id: string; status: AnalysisStatus; stage_label: string; error: string | null }> =>
    (await api.get(`/analyses/${analysisId}/status`)).data,

  getAnalysis: async (analysisId: string): Promise<AnalysisDetail> =>
    (await api.get(`/analyses/${analysisId}`)).data,

  updateEntity: async (
    analysisId: string,
    entityId: string,
    payload: {
      entity_type?: string;
      selected?: boolean;
      transformation?: RedactionMethod | "";
      apply_to_identical?: boolean;
    }
  ): Promise<AnalysisDetail> =>
    (await api.patch(`/analyses/${analysisId}/entities/${entityId}`, payload)).data,

  addEntity: async (
    analysisId: string,
    payload: {
      text: string;
      entity_type: string;
      start: number;
      end: number;
      selected?: boolean;
      transformation?: RedactionMethod;
    }
  ): Promise<AnalysisDetail> =>
    (await api.post(`/analyses/${analysisId}/entities`, payload)).data,

  deleteEntity: async (analysisId: string, entityId: string): Promise<AnalysisDetail> =>
    (await api.delete(`/analyses/${analysisId}/entities/${entityId}`)).data,

  bulkReview: async (
    analysisId: string,
    payload: {
      action: "select_all" | "deselect_all" | "select_category" | "deselect_category" | "reset";
      category?: string;
      transformation?: RedactionMethod;
    }
  ): Promise<AnalysisDetail> =>
    (await api.post(`/analyses/${analysisId}/review`, payload)).data,

  previewRedaction: async (
    analysisId: string,
    payload: {
      default_method: RedactionMethod;
      category_overrides: Record<string, RedactionMethod>;
      masking_config: MaskingConfig;
    }
  ): Promise<RedactionPreviewResponse> =>
    (await api.post(`/analyses/${analysisId}/redaction/preview`, payload)).data,

  applyRedaction: async (
    analysisId: string,
    payload: {
      default_method: RedactionMethod;
      category_overrides: Record<string, RedactionMethod>;
      masking_config: MaskingConfig;
      target_formats: Array<"pdf" | "docx" | "txt">;
      run_second_pass_scan?: boolean;
    }
  ): Promise<RedactionApplyResponse> =>
    (await api.post(`/analyses/${analysisId}/redaction/apply`, payload)).data,

  deleteAnalysis: async (analysisId: string): Promise<void> => {
    await api.delete(`/analyses/${analysisId}`);
  },

  sourceDocumentUrl: (analysisId: string) => `/api/analyses/${analysisId}/document`,
  downloadUrl: (analysisId: string, format: "pdf" | "docx" | "txt") =>
    `/analyses/${analysisId}/download/${format}`,
  reportUrl: (analysisId: string, format: "json" | "pdf") =>
    `/analyses/${analysisId}/report?format=${format}`,
};

export const analyticsApi = {
  getSummary: async (): Promise<AnalyticsSummary> => (await api.get("/analytics/summary")).data,
  getDistribution: async (): Promise<DistributionResponse> =>
    (await api.get("/analytics/distribution")).data,
  getHistory: async (): Promise<{ items: HistoryItem[] }> =>
    (await api.get("/analytics/history")).data,
  getStorage: async (): Promise<StorageStats> => (await api.get("/analytics/storage")).data,
  getActivity: async (): Promise<ActivityLogItem[]> => (await api.get("/analytics/activity")).data,
  clearAll: async (): Promise<void> => {
    await api.delete("/analyses");
  },
};
