import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Trash2, AlertCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { analysisApi, analyticsApi } from "@/services/api";
import type { HistoryItem } from "@/types";
import { formatDuration } from "@/utils/cn";

export function History() {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  const loadHistory = async () => {
    setLoading(true);
    try {
      const res = await analyticsApi.getHistory();
      setItems(res.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleDelete = async (id: string) => {
    await analysisApi.deleteAnalysis(id);
    setItems((prev) => prev.filter((i) => i.analysis_id !== id));
  };

  const handleClearAll = async () => {
    await analyticsApi.clearAll();
    setItems([]);
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Processing History</h1>
          <p className="text-sm text-muted-foreground">
            Session-scoped analyses stored temporarily on the local backend (cleared on expiration or restart).
          </p>
        </div>
        {items.length > 0 && (
          <Button variant="destructive" size="sm" onClick={handleClearAll}>
            <Trash2 className="h-4 w-4" /> Clear All History
          </Button>
        )}
      </div>

      <div className="flex items-center gap-2 rounded-lg border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>
          Phase 1 uses bounded in-memory session storage and temporary local files without a database. History is not persisted across backend restarts.
        </span>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Active Sessions ({items.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="text-sm text-muted-foreground">Loading history...</p>
          ) : items.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              No active processing sessions. Start a new analysis to see it here.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted-foreground">
                    <th className="pb-2 font-medium">Analysis ID</th>
                    <th className="pb-2 font-medium">Document</th>
                    <th className="pb-2 font-medium">Format</th>
                    <th className="pb-2 font-medium">PII Found</th>
                    <th className="pb-2 font-medium">Selected</th>
                    <th className="pb-2 font-medium">Duration</th>
                    <th className="pb-2 font-medium">Verification</th>
                    <th className="pb-2 font-medium text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {items.map((item) => (
                    <tr key={item.analysis_id}>
                      <td className="py-3 font-mono text-xs text-muted-foreground">{item.analysis_id}</td>
                      <td className="py-3 font-medium">{item.title}</td>
                      <td className="py-3 uppercase text-xs">{item.input_format}</td>
                      <td className="py-3">{item.total_entities}</td>
                      <td className="py-3">{item.selected_entities}</td>
                      <td className="py-3 text-muted-foreground">{formatDuration(item.processing_time_ms)}</td>
                      <td className="py-3">
                        <Badge
                          variant={
                            item.verification_passed === true
                              ? "success"
                              : item.verification_passed === false
                              ? "danger"
                              : "secondary"
                          }
                        >
                          {item.verification_passed === true
                            ? "Verified"
                            : item.verification_passed === false
                            ? "Blocked"
                            : item.status}
                        </Badge>
                      </td>
                      <td className="py-3 text-right space-x-2">
                        <Link
                          to={`/review/${item.analysis_id}`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                        >
                          Reopen <ArrowRight className="h-3 w-3" />
                        </Link>
                        <button
                          onClick={() => handleDelete(item.analysis_id)}
                          className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-rose-500"
                          title="Delete session"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
