import { useEffect } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { Dashboard } from "@/pages/Dashboard";
import { Analyze } from "@/pages/Analyze";
import { Review } from "@/pages/Review";
import { Playground } from "@/pages/Playground";
import { ExportPreview } from "@/pages/ExportPreview";
import { History } from "@/pages/History";
import { Settings } from "@/pages/Settings";
import { Documents } from "@/pages/Documents";
import { Profile } from "@/pages/Profile";
import { Login } from "@/pages/Login";
import { Register } from "@/pages/Register";
import { useAuthStore } from "@/store/useAuthStore";
import { useAppStore } from "@/store/useAppStore";

export function App() {
  const initializeAuth = useAuthStore((s) => s.initializeAuth);
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const loadUserPreferences = useAppStore((s) => s.loadUserPreferences);

  useEffect(() => {
    initializeAuth();
  }, [initializeAuth]);

  useEffect(() => {
    if (isAuthenticated) {
      loadUserPreferences();
    }
  }, [isAuthenticated, loadUserPreferences]);

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <AppShell>
                <Routes>
                  <Route path="/" element={<Dashboard />} />
                  <Route path="/analyze" element={<Analyze />} />
                  <Route path="/documents" element={<Documents />} />
                  <Route path="/review/:analysisId" element={<Review />} />
                  <Route path="/export/:analysisId" element={<ExportPreview />} />
                  <Route path="/playground" element={<Playground />} />
                  <Route path="/history" element={<History />} />
                  <Route path="/settings" element={<Settings />} />
                  <Route path="/profile" element={<Profile />} />
                </Routes>
              </AppShell>
            </ProtectedRoute>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
