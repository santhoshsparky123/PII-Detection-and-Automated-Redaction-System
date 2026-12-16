import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Download,
  Edit3,
  FileText,
  FolderOpen,
  LayoutGrid,
  List,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";
import { Card, CardContent } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { Badge } from "@/components/common/Badge";
import { analysisApi, documentsApi, downloadAuthenticatedBlob } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { DocumentListItem, RedactedFileSummary } from "@/types";
import { formatBytes } from "@/utils/cn";

export function Documents() {
  const navigate = useNavigate();
  const { defaultDetectionMode, defaultAiThreshold, defaultRedactionMethod, enabledCategories, maskingConfig } =
    useAppStore();

  const [items, setItems] = useState<DocumentListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<"table" | "grid">("table");

  const [search, setSearch] = useState("");
  const [inputType, setInputType] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<DocumentListItem | null>(null);
  const [selectedDocExports, setSelectedDocExports] = useState<{
    doc: DocumentListItem;
    exports: RedactedFileSummary[];
  } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await documentsApi.list({
        search: search || undefined,
        input_type: inputType || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 12,
      });
      setItems(res.items);
      setTotal(res.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [page, inputType, sortBy, sortDir]);

  const handleRename = async (docId: string) => {
    if (!renameValue.trim()) return;
    await documentsApi.rename(docId, renameValue.trim());
    setRenamingId(null);
    load();
  };

  const handleDelete = async (docId: string) => {
    await documentsApi.delete(docId);
    setConfirmDelete(null);
    load();
  };

  const handleReanalyze = async (docId: string) => {
    const created = await documentsApi.reanalyze(docId, {
      detection_mode: defaultDetectionMode,
      ai_threshold: defaultAiThreshold,
      enabled_categories: enabledCategories,
      default_redaction_method: defaultRedactionMethod,
      masking_config: maskingConfig,
      preset: "general",
    });
    navigate(`/review/${created.analysis_id}`);
  };

  const openExportsDrawer = async (doc: DocumentListItem) => {
    const exports = await documentsApi.listExports(doc.id);
    setSelectedDocExports({ doc, exports });
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Documents</h1>
          <p className="text-sm text-muted-foreground">
            Encrypted confidential documents and verified sanitized outputs stored in your isolated workspace.
          </p>
        </div>
        <Link to="/analyze">
          <Button>
            <Plus className="h-4 w-4" /> Upload / Analyze New
          </Button>
        </Link>
      </div>

      {/* Filters & View Switcher */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2 flex-1">
            <div className="relative flex-1 min-w-[200px] max-w-sm">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && load()}
                placeholder="Search by document name..."
                className="w-full rounded-lg border border-border bg-background pl-9 pr-3 py-1.5 text-sm"
              />
            </div>
            <Button size="sm" variant="outline" onClick={load}>
              Search
            </Button>

            <select
              value={inputType}
              onChange={(e) => {
                setInputType(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm"
            >
              <option value="">All Formats</option>
              <option value="PDF">PDF</option>
              <option value="DOCX">DOCX</option>
              <option value="TEXT">TEXT</option>
            </select>

            <select
              value={`${sortBy}:${sortDir}`}
              onChange={(e) => {
                const [col, dir] = e.target.value.split(":");
                setSortBy(col);
                setSortDir(dir);
              }}
              className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm"
            >
              <option value="created_at:desc">Newest First</option>
              <option value="created_at:asc">Oldest First</option>
              <option value="file_size:desc">Largest First</option>
              <option value="display_name:asc">Name (A-Z)</option>
            </select>
          </div>

          <div className="flex rounded-lg border border-border p-0.5">
            <button
              onClick={() => setViewMode("table")}
              className={`rounded-md p-1.5 ${viewMode === "table" ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}
              aria-label="Table view"
            >
              <List className="h-4 w-4" />
            </button>
            <button
              onClick={() => setViewMode("grid")}
              className={`rounded-md p-1.5 ${viewMode === "grid" ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}
              aria-label="Grid view"
            >
              <LayoutGrid className="h-4 w-4" />
            </button>
          </div>
        </CardContent>
      </Card>

      {loading ? (
        <div className="py-12 text-center text-sm text-muted-foreground">Loading your documents...</div>
      ) : items.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <FolderOpen className="h-10 w-10 text-muted-foreground" />
            <h2 className="mt-3 text-base font-semibold">No documents found</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Upload a PDF or Word document, or analyze text to save it to your workspace.
            </p>
            <Link to="/analyze" className="mt-4">
              <Button>New Analysis</Button>
            </Link>
          </CardContent>
        </Card>
      ) : viewMode === "table" ? (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="p-4 font-medium">Document</th>
                  <th className="p-4 font-medium">Type</th>
                  <th className="p-4 font-medium">Size</th>
                  <th className="p-4 font-medium">Analyses</th>
                  <th className="p-4 font-medium">Latest Entities</th>
                  <th className="p-4 font-medium">Status</th>
                  <th className="p-4 font-medium">Redacted Outputs</th>
                  <th className="p-4 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {items.map((doc) => (
                  <tr key={doc.id} className="hover:bg-muted/20">
                    <td className="p-4 font-medium">
                      {renamingId === doc.id ? (
                        <div className="flex items-center gap-1.5">
                          <input
                            value={renameValue}
                            onChange={(e) => setRenameValue(e.target.value)}
                            className="rounded border border-border bg-background px-2 py-1 text-xs"
                          />
                          <Button size="sm" onClick={() => handleRename(doc.id)}>
                            Save
                          </Button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2">
                          <FileText className="h-4 w-4 text-primary shrink-0" />
                          <span className="truncate max-w-[200px]">{doc.display_name}</span>
                        </div>
                      )}
                    </td>
                    <td className="p-4 text-xs uppercase text-muted-foreground">{doc.input_type}</td>
                    <td className="p-4 text-xs text-muted-foreground">{formatBytes(doc.file_size)}</td>
                    <td className="p-4">{doc.analyses_count}</td>
                    <td className="p-4">{doc.latest_entity_count}</td>
                    <td className="p-4">
                      <Badge
                        variant={
                          doc.latest_status === "COMPLETED"
                            ? "success"
                            : doc.latest_status === "PENDING_REVIEW"
                            ? "warning"
                            : "secondary"
                        }
                      >
                        {doc.latest_status || "NEW"}
                      </Badge>
                    </td>
                    <td className="p-4">
                      {doc.available_formats.length > 0 ? (
                        <button
                          onClick={() => openExportsDrawer(doc)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600 dark:text-emerald-400 hover:underline"
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          {doc.available_formats.map((f) => f.toUpperCase()).join(", ")}
                        </button>
                      ) : (
                        <span className="text-xs text-muted-foreground">None yet</span>
                      )}
                    </td>
                    <td className="p-4 text-right space-x-1 whitespace-nowrap">
                      {doc.latest_analysis_id && (
                        <Link to={`/review/${doc.latest_analysis_id}`}>
                          <Button size="sm" variant="ghost" title="Open Analysis">
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Button>
                        </Link>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Download Original (Confidential)"
                        onClick={() =>
                          downloadAuthenticatedBlob(
                            documentsApi.downloadOriginalUrl(doc.id),
                            doc.display_name
                          )
                        }
                      >
                        <Download className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Re-run Analysis"
                        onClick={() => handleReanalyze(doc.id)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Rename"
                        onClick={() => {
                          setRenamingId(doc.id);
                          setRenameValue(doc.display_name);
                        }}
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Delete"
                        onClick={() => setConfirmDelete(doc)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((doc) => (
            <Card key={doc.id}>
              <CardContent className="p-4 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className="h-4 w-4 text-primary shrink-0" />
                    <span className="truncate font-semibold text-sm">{doc.display_name}</span>
                  </div>
                  <Badge variant="outline">{doc.input_type}</Badge>
                </div>
                <div className="text-xs text-muted-foreground space-y-1">
                  <div>Size: {formatBytes(doc.file_size)} · Entities: {doc.latest_entity_count}</div>
                  <div>Uploaded: {new Date(doc.created_at).toLocaleDateString()}</div>
                </div>
                <div className="flex items-center justify-between pt-2 border-t border-border">
                  {doc.latest_analysis_id ? (
                    <Link to={`/review/${doc.latest_analysis_id}`}>
                      <Button size="sm" variant="outline">
                        Open Review
                      </Button>
                    </Link>
                  ) : (
                    <Button size="sm" variant="outline" onClick={() => handleReanalyze(doc.id)}>
                      Analyze
                    </Button>
                  )}
                  <div className="flex gap-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        downloadAuthenticatedBlob(
                          documentsApi.downloadOriginalUrl(doc.id),
                          doc.display_name
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" />
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(doc)}>
                      <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Pagination */}
      {total > 12 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            Showing page {page} of {Math.ceil(total / 12)} ({total} documents)
          </span>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= Math.ceil(total / 12)}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      {/* Export Versions Modal */}
      {selectedDocExports && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-lg">
            <CardContent className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">Verified Redacted Exports — {selectedDocExports.doc.display_name}</h3>
                <Button size="sm" variant="ghost" onClick={() => setSelectedDocExports(null)}>
                  Close
                </Button>
              </div>
              <div className="max-h-72 overflow-y-auto space-y-2">
                {selectedDocExports.exports.map((ex) => (
                  <div
                    key={ex.id}
                    className="flex items-center justify-between rounded-lg border border-border p-3 text-xs"
                  >
                    <div>
                      <div className="font-medium">{ex.filename}</div>
                      <div className="text-muted-foreground">
                        Rev {ex.review_revision} · {ex.redaction_method} · {formatBytes(ex.file_size)}
                      </div>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={ex.verification_status !== "PASSED"}
                      onClick={() =>
                        downloadAuthenticatedBlob(
                          analysisApi.downloadUrl(
                            ex.analysis_id,
                            ex.output_format as "pdf" | "docx" | "txt"
                          ),
                          ex.filename
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> {ex.output_format.toUpperCase()}
                    </Button>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Delete Confirmation Dialog */}
      {confirmDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md">
            <CardContent className="p-5 space-y-4">
              <h3 className="font-semibold text-rose-600">Delete Document & Associated Data?</h3>
              <p className="text-sm text-muted-foreground">
                This will permanently remove <strong>{confirmDelete.display_name}</strong>, all of its analyses, detected PII entities, and redacted exports from your workspace.
              </p>
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setConfirmDelete(null)}>
                  Cancel
                </Button>
                <Button variant="destructive" onClick={() => handleDelete(confirmDelete.id)}>
                  Delete Permanently
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
