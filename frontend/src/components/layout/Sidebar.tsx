import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  FilePlus2,
  FolderOpen,
  FlaskConical,
  History,
  Settings,
  User as UserIcon,
  ShieldCheck,
  PanelLeftClose,
  PanelLeftOpen,
  Cpu,
  Database,
  LogOut,
} from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { useAuthStore } from "@/store/useAuthStore";
import { cn } from "@/utils/cn";

const WORKSPACE_NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/analyze", label: "New Analysis", icon: FilePlus2 },
  { to: "/documents", label: "My Documents", icon: FolderOpen },
  { to: "/playground", label: "Redaction Playground", icon: FlaskConical },
  { to: "/history", label: "Processing History", icon: History },
];

const ACCOUNT_NAV = [
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/profile", label: "My Profile", icon: UserIcon },
];

export function Sidebar() {
  const { sidebarCollapsed, setSidebarCollapsed, modelStatus, healthStatus, backendConnected } = useAppStore();
  const { user, logout } = useAuthStore();

  const statusColor = !backendConnected
    ? "bg-rose-500"
    : modelStatus?.status === "ready"
    ? "bg-emerald-500"
    : modelStatus?.status === "failed"
    ? "bg-rose-500"
    : "bg-amber-500 animate-pulse";

  const statusLabel = !backendConnected
    ? "Backend offline"
    : modelStatus?.status === "ready"
    ? "Model ready"
    : modelStatus?.status === "loading"
    ? "Loading model..."
    : modelStatus?.status === "failed"
    ? "Model failed"
    : "Initializing...";

  const dbOk = healthStatus?.database?.connected === true;
  const initials = (user?.full_name || "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <aside
      className={cn(
        "flex h-screen flex-col border-r border-border bg-card transition-all duration-200 shrink-0",
        sidebarCollapsed ? "w-[68px]" : "w-64"
      )}
    >
      {/* Brand */}
      <div className="flex h-16 items-center justify-between border-b border-border px-4">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm">
            <ShieldCheck className="h-5 w-5" />
          </div>
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <div className="truncate text-sm font-bold tracking-tight">PrivacyShield AI</div>
              <div className="truncate text-[11px] text-muted-foreground">Encrypted Workspace</div>
            </div>
          )}
        </div>
        <button
          onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
          className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
          title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-label="Toggle sidebar"
        >
          {sidebarCollapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto space-y-4 p-3">
        <div className="space-y-1">
          {!sidebarCollapsed && (
            <div className="px-3 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
              Workspace
            </div>
          )}
          {WORKSPACE_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                    sidebarCollapsed && "justify-center px-2"
                  )
                }
                title={sidebarCollapsed ? item.label : undefined}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </div>

        <div className="space-y-1">
          {!sidebarCollapsed && (
            <div className="px-3 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
              Account
            </div>
          )}
          {ACCOUNT_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                    sidebarCollapsed && "justify-center px-2"
                  )
                }
                title={sidebarCollapsed ? item.label : undefined}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </div>
      </nav>

      {/* System Status */}
      <div className="border-t border-border p-3 space-y-2">
        {!sidebarCollapsed && (
          <div className="rounded-lg border border-border bg-muted/40 p-2.5 space-y-1.5 text-xs">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
              <span>System</span>
              <Cpu className="h-3.5 w-3.5 text-purple-500" />
            </div>
            <div className="flex items-center gap-2">
              <span className={cn("h-2 w-2 rounded-full shrink-0", statusColor)} />
              <span className="truncate">{statusLabel}</span>
            </div>
            <div className="flex items-center gap-2 text-muted-foreground">
              <Database className="h-3 w-3 shrink-0" />
              <span className={dbOk ? "text-emerald-600 dark:text-emerald-400" : "text-rose-500"}>
                PostgreSQL: {dbOk ? "Connected" : "Unavailable"}
              </span>
            </div>
          </div>
        )}

        {/* User Footer */}
        {user && (
          <div className={cn("flex items-center gap-2.5 rounded-lg p-1.5", sidebarCollapsed && "justify-center")}>
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-bold text-primary">
              {initials}
            </div>
            {!sidebarCollapsed && (
              <>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs font-semibold">{user.full_name}</div>
                  <div className="truncate text-[11px] text-muted-foreground">{user.email}</div>
                </div>
                <button
                  onClick={logout}
                  className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-rose-500"
                  title="Sign out"
                  aria-label="Sign out"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
