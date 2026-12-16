import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FileText,
  ShieldAlert,
  ShieldCheck,
  Clock,
  CheckCircle2,
  Hourglass,
  ArrowRight,
  Cpu,
  Plus,
  FlaskConical,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  AreaChart,
  Area,
  CartesianGrid,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { analyticsApi } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { AnalyticsSummary, DistributionResponse, HistoryItem } from "@/types";
import { formatDuration } from "@/utils/cn";

const SOURCE_COLORS: Record<string, string> = {
  hybrid: "#6366f1",
  ai: "#a855f7",
  regex: "#10b981",
  manual: "#f59e0b",
};

export function Dashboard() {
  const { modelStatus, defaultDetectionMode, defaultAiThreshold } = useAppStore();
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [dist, setDist] = useState<DistributionResponse | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [s, d, h] = await Promise.all([
          analyticsApi.getSummary(),
          analyticsApi.getDistribution(),
          analyticsApi.getHistory(),
        ]);
        if (active) {
          setSummary(s);
          setDist(d);
          setHistory(h.items.slice(0, 6));
        }
      } catch {
        // backend may still be starting
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, []);

  const statCards = [
    {
      label: "Documents Analyzed",
      value: summary?.total_documents ?? 0,
      icon: FileText,
      color: "text-indigo-500",
    },
    {
      label: "PII Entities Detected",
      value: summary?.total_entities_detected ?? 0,
      icon: ShieldAlert,
      color: "text-amber-500",
    },
    {
      label: "Entities Redacted",
      value: summary?.total_entities_redacted ?? 0,
      icon: ShieldCheck,
      color: "text-emerald-500",
    },
    {
      label: "Pending Review",
      value: summary?.pending_review_count ?? 0,
      icon: Hourglass,
      color: "text-purple-500",
    },
    {
      label: "Avg Processing Time",
      value: formatDuration(summary?.average_processing_time_ms),
      icon: Clock,
      color: "text-cyan-500",
    },
    {
      label: "Verified Exports",
      value: summary?.verified_exports_count ?? 0,
      icon: CheckCircle2,
      color: "text-emerald-600",
    },
  ];

  const hasData = (summary?.total_documents ?? 0) > 0;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Privacy Analytics Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Real-time session metrics computed from local PII detection and redaction workflows.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link to="/playground">
            <Button variant="outline">
              <FlaskConical className="h-4 w-4" />
              Playground
            </Button>
          </Link>
          <Link to="/analyze">
            <Button>
              <Plus className="h-4 w-4" />
              New Analysis
            </Button>
          </Link>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
        {statCards.map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.label}>
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-muted-foreground">{c.label}</span>
                  <Icon className={`h-4 w-4 ${c.color}`} />
                </div>
                <div className="mt-2 text-2xl font-bold">{c.value}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Empty state or Charts */}
      {!loading && !hasData ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <h2 className="mt-4 text-lg font-semibold">No documents analyzed in this session yet</h2>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">
              Upload a PDF or Word document, paste raw text, or try the interactive Redaction Playground to see live detection analytics.
            </p>
            <div className="mt-6 flex gap-3">
              <Link to="/analyze">
                <Button>Start New Analysis</Button>
              </Link>
              <Link to="/playground">
                <Button variant="outline">Open Playground</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Category Distribution */}
          <Card>
            <CardHeader>
              <CardTitle>PII Distribution by Category</CardTitle>
            </CardHeader>
            <CardContent className="h-72">
              {dist && dist.by_category.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dist.by_category.slice(0, 8)} layout="vertical" margin={{ left: 20, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis dataKey="display_name" type="category" width={120} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                      {dist.by_category.slice(0, 8).map((entry) => (
                        <Cell key={entry.category} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                  No category detections recorded yet.
                </div>
              )}
            </CardContent>
          </Card>

          {/* Detection Source Donut */}
          <Card>
            <CardHeader>
              <CardTitle>Detection Source Breakdown</CardTitle>
            </CardHeader>
            <CardContent className="h-72">
              {dist && dist.by_source.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={dist.by_source}
                      dataKey="count"
                      nameKey="source"
                      innerRadius={55}
                      outerRadius={90}
                      paddingAngle={3}
                    >
                      {dist.by_source.map((entry) => (
                        <Cell key={entry.source} fill={SOURCE_COLORS[entry.source] || "#64748b"} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                  No source breakdown available.
                </div>
              )}
            </CardContent>
          </Card>

          {/* Confidence Distribution */}
          <Card>
            <CardHeader>
              <CardTitle>Confidence & Validation Tiers</CardTitle>
            </CardHeader>
            <CardContent className="h-64">
              {dist && dist.by_confidence.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dist.by_confidence}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="tier" />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                  No confidence data available.
                </div>
              )}
            </CardContent>
          </Card>

          {/* Over Time */}
          <Card>
            <CardHeader>
              <CardTitle>Documents & Entities Over Time</CardTitle>
            </CardHeader>
            <CardContent className="h-64">
              {dist && dist.over_time.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={dist.over_time}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="label" />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Area type="monotone" dataKey="entities" stroke="#6366f1" fill="#6366f1" fillOpacity={0.2} />
                    <Area type="monotone" dataKey="documents" stroke="#10b981" fill="#10b981" fillOpacity={0.2} />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                  No timeline data available.
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Bottom Row: Recent Activity + Model Info */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Recent Activity</CardTitle>
            <Link to="/history" className="text-xs font-medium text-primary hover:underline">
              View all history
            </Link>
          </CardHeader>
          <CardContent>
            {history.length === 0 ? (
              <p className="text-sm text-muted-foreground">No recent processing sessions.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-border text-xs text-muted-foreground">
                      <th className="pb-2 font-medium">Document</th>
                      <th className="pb-2 font-medium">Format</th>
                      <th className="pb-2 font-medium">Detected</th>
                      <th className="pb-2 font-medium">Time</th>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {history.map((item) => (
                      <tr key={item.analysis_id}>
                        <td className="py-2.5 font-medium truncate max-w-[180px]">{item.title}</td>
                        <td className="py-2.5 uppercase text-xs text-muted-foreground">{item.input_format}</td>
                        <td className="py-2.5">{item.total_entities}</td>
                        <td className="py-2.5 text-muted-foreground">{formatDuration(item.processing_time_ms)}</td>
                        <td className="py-2.5">
                          <Badge variant={item.verification_passed ? "success" : "secondary"}>
                            {item.verification_passed ? "Verified" : item.status}
                          </Badge>
                        </td>
                        <td className="py-2.5 text-right">
                          <Link
                            to={`/review/${item.analysis_id}`}
                            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                          >
                            Open <ArrowRight className="h-3 w-3" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-purple-500" />
              Local AI Engine
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Model</span>
              <span className="font-mono text-xs">{modelStatus?.model_name || "knowledgator/gliner-pii-base-v1.0"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Status</span>
              <Badge variant={modelStatus?.status === "ready" ? "success" : "warning"}>
                {modelStatus?.status || "unknown"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Compute Device</span>
              <span className="font-medium uppercase">{modelStatus?.device || "CPU"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Default Mode</span>
              <span className="capitalize">{defaultDetectionMode.replace("_", " ")}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">AI Threshold</span>
              <span>{defaultAiThreshold.toFixed(2)}</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
