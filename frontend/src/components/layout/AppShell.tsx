import { useEffect, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Moon, Sun, Plus, Lock } from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { Button } from "@/components/common/Button";
import { useAppStore } from "@/store/useAppStore";

export function AppShell({ children }: { children: ReactNode }) {
  const { theme, toggleTheme, fetchBackendStatus, fetchCategories } = useAppStore();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    fetchBackendStatus();
    fetchCategories();
    const id = setInterval(fetchBackendStatus, 10000);
    return () => clearInterval(id);
  }, [theme, fetchBackendStatus, fetchCategories]);

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-border bg-card px-6">
          <div className="flex items-center gap-3">
            <span className="text-sm font-medium text-muted-foreground hidden sm:inline">
              Detect. Protect. Share with confidence.
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-600 dark:text-emerald-400">
              <Lock className="h-3 w-3" />
              100% Local Inference
            </span>
          </div>
          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              className="rounded-lg border border-border p-2 text-muted-foreground hover:bg-muted hover:text-foreground"
              aria-label="Toggle theme"
              title="Toggle light/dark mode"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link to="/analyze">
              <Button size="sm">
                <Plus className="h-4 w-4" />
                New Analysis
              </Button>
            </Link>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto p-6">{children}</main>
      </div>
    </div>
  );
}
