import { create } from "zustand";
import type { UserPublic } from "@/types";
import { authApi } from "@/services/api";

interface AuthState {
  user: UserPublic | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  isInitializing: boolean;

  setAuth: (user: UserPublic, accessToken: string) => void;
  setUser: (user: UserPublic) => void;
  clearAuth: () => void;
  initializeAuth: () => Promise<void>;
  login: (identifier: string, password: string) => Promise<void>;
  register: (payload: {
    full_name: string;
    username: string;
    email: string;
    password: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  accessToken: null,
  isAuthenticated: false,
  isInitializing: true,

  setAuth: (user, accessToken) =>
    set({ user, accessToken, isAuthenticated: true, isInitializing: false }),

  setUser: (user) => set({ user }),

  clearAuth: () =>
    set({ user: null, accessToken: null, isAuthenticated: false, isInitializing: false }),

  initializeAuth: async () => {
    try {
      const res = await authApi.refresh();
      set({
        user: res.user,
        accessToken: res.access_token,
        isAuthenticated: true,
        isInitializing: false,
      });
    } catch {
      set({
        user: null,
        accessToken: null,
        isAuthenticated: false,
        isInitializing: false,
      });
    }
  },

  login: async (identifier, password) => {
    const res = await authApi.login(identifier, password);
    set({
      user: res.user,
      accessToken: res.access_token,
      isAuthenticated: true,
      isInitializing: false,
    });
  },

  register: async (payload) => {
    await authApi.register(payload);
  },

  logout: async () => {
    try {
      await authApi.logout();
    } finally {
      set({
        user: null,
        accessToken: null,
        isAuthenticated: false,
        isInitializing: false,
      });
    }
  },

  logoutAll: async () => {
    try {
      await authApi.logoutAll();
    } finally {
      set({
        user: null,
        accessToken: null,
        isAuthenticated: false,
        isInitializing: false,
      });
    }
  },
}));
