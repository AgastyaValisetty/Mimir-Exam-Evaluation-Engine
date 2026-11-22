import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AppShell, PageHeader } from "@/components/kl/AppShell";
import { StatusBadge, StepBadge } from "@/components/kl/Badge";
import {
  IconArrowLeft,
  IconArrowDown,
  IconArrowUp,
  IconDownload,
  IconEye,
  IconFile,
  IconRefresh,
  IconX,
} from "@/components/kl/Icons";
import {
  getJob,
  retryJob,
  getJobDownloadUrl,
  getJobResultsCsv,
  getJobCsvDownloadUrl,
  getStudentDetail,
  getStudentPdfUrl,
  getRubric,
  type JobCsvResponse,
  type StudentDetail,
  type Rubric,
} from "@/api/jobs";
import { formatDateTime } from "@/lib/format";
import { useState, useCallback, useEffect, useMemo } from "react";
import { useJobWebSocket, type JobProgressEvent } from "@/hooks/useJobWebSocket";
import type { JobStep } from "@/api/jobs";

export default function JobDetail() {
  const { id } = useParams<{ id: string }>();
  const jobId = Number(id);

  useEffect(() => {
    if (jobId) {
      document.title = `Job #${jobId} — KL AI Exam Evaluator`;
    }
  }, [jobId]);
  const queryClient = useQueryClient();
  const [confirmRetry, setConfirmRetry] = useState(false);
  const [downloadMsg, setDownloadMsg] = useState<string | null>(null);
  const [showRubric, setShowRubric] = useState(false);

  // Track live WS updates
  const [liveProgress, setLiveProgress] = useState<number | null>(null);
  const [liveStep, setLiveStep] = useState<JobStep | null>(null);
  // Per-stage progress map: e.g. { "transcribing": 80, "evaluating": 40 }
  const [stageProgress, setStageProgress] = useState<Record<string, number>>({});

  const ALL_STAGES: { key: string; label: string }[] = [
    { key: "unzipping", label: "Unzipping" },
    { key: "processing_rubric", label: "Processing rubric" },
    { key: "transcribing", label: "Transcribing PDFs" },
    { key: "evaluating", label: "Evaluating answers" },
    { key: "parsing_evaluated_scripts", label: "Parsing results" },
    { key: "creating_zip", label: "Creating results ZIP" },
  ];

  const handleWsMessage = useCallback((data: JobProgressEvent) => {
    setLiveProgress(data.progress);
    // Update per-stage progress
    setStageProgress(prev => ({ ...prev, [data.step]: data.progress }));
    if (["unzipping", "transcribing", "processing_rubric", "evaluating", "parsing_evaluated_scripts", "creating_zip", "completed"].includes(data.step)) {
      setLiveStep(data.step as JobStep);
    }
    // Invalidate query on completion
    if (data.status === "completed") {
      queryClient.invalidateQueries({ queryKey: ["job", jobId] });
      queryClient.invalidateQueries({ queryKey: ["job", jobId, "results-csv"] });
      queryClient.invalidateQueries({ queryKey: ["job", jobId, "results"] });
    }
  }, [jobId, queryClient]);

  useJobWebSocket(jobId, handleWsMessage);

  const { data: job, isLoading, isError } = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => getJob(jobId),
    refetchInterval: (query) => {
      const j = query.state.data;
      if (j && (j.status === "processing" || j.status === "queued" || j.status === "retrying" || j.status === "pending")) {
        return 5000; // poll every 5s as fallback
      }
      return false;
    },
  });

  // Sync stage progress from polling data (when WS is not available).
  // Always advances with Math.max so the bar keeps moving on each poll and
  // never regresses a fresher live WS value.
  useEffect(() => {
    if (!job) return;
    const currentStep = job.step;
    const currentProgress = job.progress ?? 0;
    const stageKeys = ALL_STAGES.map(s => s.key);
    const idx = stageKeys.indexOf(currentStep);

    setStageProgress(prev => {
      const next = { ...prev };
      // Job finished — every stage is done.
      if (job.status === "completed") {
        for (const k of stageKeys) next[k] = 100;
        return next;
      }
      // Mark all stages before the current one as completed.
      for (let i = 0; i < idx; i++) {
        next[stageKeys[i]] = Math.max(prev[stageKeys[i]] ?? 0, 100);
      }
      // Advance the current stage from polling. Math.max (not assignment) means
      // polling never overwrites a fresher value already reported over WS.
      if (idx >= 0) {
        next[currentStep] = Math.max(prev[currentStep] ?? 0, currentProgress);
      }
      return next;
    });
  }, [job?.step, job?.progress, job?.status]);

  const retryMutation = useMutation({
    mutationFn: () => retryJob(jobId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["job", jobId] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      setConfirmRetry(false);
      // Reset live state on retry
      setLiveProgress(null);
      setLiveStep(null);
      setStageProgress({});
    },
  });

  const handleDownload = async () => {
    try {
      const url = getJobDownloadUrl(jobId);
      const token = localStorage.getItem("kl-ai-token");
      const response = await fetch(url, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) {
        const errData = await response.json().catch(() => null);
        throw new Error(errData?.detail || `Download failed (${response.status})`);
      }

      const reader = response.body?.getReader();
      if (!reader) {
        throw new Error("Response body is not readable");
      }

      const contentLength = response.headers.get("content-length");
      const totalBytes = contentLength ? parseInt(contentLength, 10) : 0;
      let receivedBytes = 0;
      // Feed each read chunk straight into the Blob — no contiguous merge,
      // so peak memory stays at ~one chunk instead of the whole archive.
      const chunks: BlobPart[] = [];

      setDownloadMsg("Starting download...");

      while (true) {
        const { done, value } = await reader.read();
        if (done) {
          break;
        }
        if (value) {
          chunks.push(value);
          receivedBytes += value.length;
          if (totalBytes > 0) {
            const pct = Math.round((receivedBytes / totalBytes) * 100);
            setDownloadMsg(`Downloading: ${pct}% (${(receivedBytes / (1024 * 1024)).toFixed(2)} MB of ${(totalBytes / (1024 * 1024)).toFixed(2)} MB)`);
          } else {
            setDownloadMsg(`Downloading: ${(receivedBytes / (1024 * 1024)).toFixed(2)} MB`);
          }
        }
      }

      const blob = new Blob(chunks, { type: "application/zip" });
      const blobUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = `job_${jobId}_results.zip`;
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      URL.revokeObjectURL(blobUrl);
      setDownloadMsg("Download complete!");
      setTimeout(() => setDownloadMsg(null), 3000);
    } catch (err: unknown) {
      setDownloadMsg(
        err instanceof Error
          ? err.message
          : "Download failed.",
      );
      setTimeout(() => setDownloadMsg(null), 5000);
    }
  };

  if (isLoading) {
    return (
      <AppShell>
        <div className="card">
          <div className="skeleton" style={{ width: "40%", height: 28, marginBottom: 16 }} />
          <div className="skeleton" style={{ width: "100%", height: 16, marginBottom: 8 }} />
          <div className="skeleton" style={{ width: "80%", height: 16 }} />
        </div>
      </AppShell>
    );
  }

  if (isError || !job) {
    return (
      <AppShell>
        <PageHeader title="Job not found" subtitle="This job doesn't exist or has been removed." />
        <Link to="/jobs" className="btn btn-secondary">
          <IconArrowLeft style={{ width: 16, height: 16 }} /> Back to jobs
        </Link>
      </AppShell>
    );
  }

  // Use live WS values when available, otherwise fall back to API data
  const progress = liveProgress ?? job.progress ?? 0;
  const step: JobStep = liveStep ?? (job.step as JobStep) ?? "pending";
  const isProcessing = job.status === "processing" || job.status === "retrying";

  return (
    <AppShell>
      <Link to="/jobs" className="btn btn-link mb-4" style={{ display: "inline-flex", gap: 6 }}>
        <IconArrowLeft style={{ width: 14, height: 14 }} /> All jobs
      </Link>

      <PageHeader
        title={`Job #${job.id}`}
        subtitle={`${job.exam_id} · ${job.filename}`}
        actions={
          <div className="row" style={{ gap: 8 }}>
            <StepBadge step={step} />
            <StatusBadge status={job.status} />
          </div>
        }
      />

      <div className="stats-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
        <TimeCard label="Created" value={job.created_at ? formatDateTime(job.created_at) : "—"} />
        <TimeCard label="Started" value={job.started_at ? formatDateTime(job.started_at) : "—"} />
        <TimeCard
          label="Completed"
          value={job.completed_at ? formatDateTime(job.completed_at) : "—"}
        />
      </div>

      <div className="card mb-6">
        <div className="between mb-4">
          <div className="card-label">Pipeline Stages</div>
          {isProcessing && (
            <span className="muted" style={{ fontSize: "var(--text-xs)" }}>
              Current: {STEP_LABEL[step] ?? step}
            </span>
          )}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {ALL_STAGES.map(stage => {
            const pct = stageProgress[stage.key] ?? 0;
            const isActive = step === stage.key;
            const isDone = pct >= 100;
            const isFuture = !isActive && !isDone && Object.keys(stageProgress).length > 0;
            const displayPct = isDone ? 100 : isFuture ? 0 : pct;
            const barColor = isDone
              ? "var(--success)"
              : isActive
                ? "var(--accent)"
                : "var(--border)";
            return (
              <div key={stage.key} style={{ opacity: isFuture ? 0.45 : 1 }}>
                <div className="between" style={{ marginBottom: 4 }}>
                  <div style={{ fontSize: "var(--text-sm)", fontWeight: 500 }}>
                    {isDone ? "✓ " : isActive ? "◌ " : "  "}
                    {stage.label}
                  </div>
                  <div className="mono" style={{ fontSize: "var(--text-xs)" }}>
                    {isDone ? "100%" : isFuture ? "—" : `${displayPct}%`}
                  </div>
                </div>
                <div className="progress" style={{ height: 8 }}>
                  <div
                    className="progress-fill"
                    style={{
                      width: `${displayPct}%`,
                      transition: "width 0.5s ease-in-out",
                      background: barColor,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {job.status === "completed" && <ResultsCsv jobId={job.id} />}

      {downloadMsg && (
        <div
          className="card mb-4"
          style={{
            borderColor: "var(--blue)",
            background: "color-mix(in oklab, var(--blue) 8%, var(--surface))",
          }}
        >
          <span className="muted">{downloadMsg}</span>
        </div>
      )}

      <h2 className="card-title mb-2">Logs</h2>
      <pre className="log-viewer mb-6" style={{ color: "var(--text-tertiary)" }}>
        {isProcessing ? `[${new Date().toLocaleTimeString()}] ${STEP_LABEL[step]}... (${progress}%)` : "No logs available yet."}
      </pre>

      <div className="row" style={{ justifyContent: "flex-end" }}>
        {job.status === "completed" && (
          <button className="btn btn-secondary" onClick={() => setShowRubric(true)}>
            <IconFile style={{ width: 16, height: 16 }} />
            View rubric
          </button>
        )}
        {job.status === "completed" && (
          <button className="btn btn-primary" onClick={handleDownload}>
            <IconDownload style={{ width: 16, height: 16 }} />
            Download results
          </button>
        )}
        {job.status === "failed" && (
          <button className="btn btn-secondary" onClick={() => setConfirmRetry(true)}>
            <IconRefresh style={{ width: 16, height: 16 }} />
            Retry job
          </button>
        )}
      </div>

      {confirmRetry && (
        <div className="overlay" onClick={() => setConfirmRetry(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3 className="modal-title">Retry this job?</h3>
            <p className="modal-body">
              The job will restart from the beginning using the original upload. Existing logs will
              be preserved.
            </p>
            <div className="modal-actions">
              <button className="btn btn-secondary" onClick={() => setConfirmRetry(false)}>
                Cancel
              </button>
              <button
                className="btn btn-primary"
                onClick={() => retryMutation.mutate()}
                disabled={retryMutation.isPending}
              >
                {retryMutation.isPending ? "Retrying…" : "Retry"}
              </button>
            </div>
          </div>
        </div>
      )}

      {showRubric && <RubricModal jobId={job.id} onClose={() => setShowRubric(false)} />}
    </AppShell>
  );
}

const STEP_LABEL: Record<string, string> = {
  pending: "Queued",
  unzipping: "Unzipping...",
  transcribing: "Transcribing PDFs...",
  processing_rubric: "Processing rubric...",
  evaluating: "Evaluating answers...",
  parsing_evaluated_scripts: "Parsing results...",
  creating_zip: "Creating results ZIP...",
  completed: "Complete",
};

function TimeCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="card">
      <div className="card-label">{label}</div>
      <div style={{ marginTop: 8, fontSize: "var(--text-sm)" }}>{value}</div>
    </div>
  );
}

type SortKey = "booklet" | "score";
type SortDir = "asc" | "desc";

function ResultsCsv({ jobId }: { jobId: number }) {
  const queryClient = useQueryClient();
  const [sortKey, setSortKey] = useState<SortKey>("booklet");
  const [sortDir, setSortDir] = useState<SortDir>("asc");
  const [detail, setDetail] = useState<StudentDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [csvMsg, setCsvMsg] = useState<string | null>(null);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["job", jobId, "results-csv"],
    queryFn: () => getJobResultsCsv(jobId),
    staleTime: 0,
  });

  // If the job was just completed while this page is open, the parent already
  // invalidates ["job", id]; also refetch the results once they become ready.
  useEffect(() => {
    if (isError) refetch();
  }, [isError, refetch]);

  const sorted = useMemo<JobCsvResponse["students"]>(() => {
    if (!data) return [];
    const arr = [...data.students];
    const dir = sortDir === "asc" ? 1 : -1;
    arr.sort((a, b) => {
      if (sortKey === "booklet") return a.booklet.localeCompare(b.booklet) * dir;
      return (a.score - b.score) * dir;
    });
    return arr;
  }, [data, sortKey, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (key === sortKey) {
      setSortDir(d => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const handleCsvDownload = async () => {
    setCsvMsg("Preparing CSV…");
    try {
      const url = getJobCsvDownloadUrl(jobId);
      const token = localStorage.getItem("kl-ai-token");
      const res = await fetch(url, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `Download failed (${res.status})`);
      }
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = `job_${jobId}_results.csv`;
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      URL.revokeObjectURL(blobUrl);
      setCsvMsg("CSV downloaded!");
    } catch (err: unknown) {
      setCsvMsg(err instanceof Error ? err.message : "CSV download failed.");
    } finally {
      setTimeout(() => setCsvMsg(null), 4000);
    }
  };

  const openDetail = async (booklet: string) => {
    setDetailError(null);
    setPdfError(null);
    setPdfUrl(null);
    setDetailLoading(true);
    setDetail(null);
    try {
      const d = await getStudentDetail(jobId, booklet);
      setDetail(d);
    } catch (err: unknown) {
      setDetailError(err instanceof Error ? err.message : "Failed to load student details.");
      setDetailLoading(false);
      return;
    }
    // Load the original PDF (needs the Bearer header, so fetch → blob → object URL).
    try {
      const url = getStudentPdfUrl(jobId, booklet);
      const token = localStorage.getItem("kl-ai-token");
      const res = await fetch(url, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error(`PDF failed (${res.status})`);
      const blob = await res.blob();
      setPdfUrl(URL.createObjectURL(blob));
    } catch {
      setPdfError("Couldn't load the original PDF for this student.");
    } finally {
      setDetailLoading(false);
    }
  };

  const closeDetail = useCallback(() => {
    setDetail(null);
    setDetailError(null);
    setPdfError(null);
    setPdfUrl(prev => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }, []);

  // Close the detail modal with the Escape key
  useEffect(() => {
    if (!detail && !detailLoading && !detailError) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeDetail();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [detail, detailLoading, detailError, closeDetail]);

  const pct = (score: number, max: number) =>
    max > 0 ? `${((score / max) * 100).toFixed(1)}%` : "—";

  return (
    <div className="card mb-6">
      <div className="between mb-4">
        <div className="card-label">
          Student results
          {data && <span className="muted" style={{ fontWeight: 400 }}> · {data.count} students</span>}
        </div>
        <div className="row" style={{ gap: 8 }}>
          <button
            className={`btn btn-sm ${sortKey === "booklet" ? "btn-primary" : "btn-ghost"}`}
            onClick={() => toggleSort("booklet")}
            title="Sort by ID"
          >
            {sortKey === "booklet" && (sortDir === "asc" ? <IconArrowUp style={{ width: 14, height: 14 }} /> : <IconArrowDown style={{ width: 14, height: 14 }} />)}
            By ID
          </button>
          <button
            className={`btn btn-sm ${sortKey === "score" ? "btn-primary" : "btn-ghost"}`}
            onClick={() => toggleSort("score")}
            title="Sort by score"
          >
            {sortKey === "score" && (sortDir === "asc" ? <IconArrowUp style={{ width: 14, height: 14 }} /> : <IconArrowDown style={{ width: 14, height: 14 }} />)}
            By Score
          </button>
          <button className="btn btn-secondary btn-sm" onClick={handleCsvDownload}>
            <IconDownload style={{ width: 14, height: 14 }} />
            Download CSV
          </button>
        </div>
      </div>

      {csvMsg && (
        <div className="muted" style={{ fontSize: "var(--text-xs)", marginBottom: 12 }}>
          {csvMsg}
        </div>
      )}

      {isLoading && (
        <div className="skeleton" style={{ width: "100%", height: 120 }} />
      )}

      {isError && !isLoading && (
        <div className="muted" style={{ fontSize: "var(--text-sm)" }}>
          Couldn't load results for this job.{" "}
          <button className="btn btn-link btn-sm" onClick={() => refetch()}>
            Retry
          </button>
        </div>
      )}

      {data && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 48 }}>#</th>
                <th>ID</th>
                <th>Score</th>
                <th>Max</th>
                <th>%</th>
                <th style={{ textAlign: "right" }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {sorted.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted">No students found.</td>
                </tr>
              )}
              {sorted.map((s, i) => (
                <tr key={s.booklet}>
                  <td className="mono tertiary">{i + 1}</td>
                  <td className="mono">{s.booklet}</td>
                  <td className="mono">{s.score}</td>
                  <td className="mono">{s.max_score}</td>
                  <td className="mono">{pct(s.score, s.max_score)}</td>
                  <td style={{ textAlign: "right" }}>
                    <button
                      className="btn btn-ghost btn-sm"
                      onClick={() => openDetail(s.booklet)}
                      disabled={detailLoading}
                      title="View transcript and original PDF"
                    >
                      <IconEye style={{ width: 14, height: 14 }} />
                      View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {(detail || detailLoading || detailError) && (
        <div className="overlay" onClick={closeDetail}>
          <div
            className="modal"
            style={{ maxWidth: 880 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="between modal-header mb-4">
              <h3 className="modal-title" style={{ marginBottom: 0 }}>
                {detail ? `Student ${detail.Booklet_Number}` : "Student details"}
              </h3>
              <button
                className="btn btn-ghost btn-sm"
                onClick={closeDetail}
                title="Close"
              >
                <IconX style={{ width: 16, height: 16 }} />
              </button>
            </div>

            <div className="modal-scroll">
              {detailLoading && (
                <div className="skeleton" style={{ width: "100%", height: 160 }} />
              )}

              {detailError && (
                <p className="modal-body" style={{ color: "var(--error)" }}>{detailError}</p>
              )}

              {detail && (
                <>
                  <div className="row badge-row" style={{ gap: 8 }}>
                    <span className="badge badge-neutral">
                      Score {detail.total_score_allotted} / {detail.total_score_max}
                    </span>
                    <span className="badge badge-neutral">
                      {pct(detail.total_score_allotted, detail.total_score_max)}
                    </span>
                    <span className="badge badge-neutral">{detail.questions.length} questions</span>
                  </div>

                  {detail.questions.length === 0 ? (
                    <p className="modal-body">No question-wise data was generated for this student.</p>
                  ) : (
                    <div className="table-wrap">
                      <table className="table">
                        <thead>
                          <tr>
                            <th>#</th>
                            <th>QID</th>
                            <th>Marks</th>
                            <th>%</th>
                            <th>Counted</th>
                          </tr>
                        </thead>
                        <tbody>
                          {detail.questions.map((q, idx) => (
                            <tr key={`${q.QID}-${idx}`}>
                              <td className="mono tertiary">{idx + 1}</td>
                              <td className="mono">{q.QID}</td>
                              <td className="mono">
                                {q.allotted} / {q.max_marks}
                              </td>
                              <td className="mono">{pct(q.allotted, q.max_marks)}</td>
                              <td>
                                <span className={`badge ${q.counted ? "badge-completed" : "badge-neutral"}`}>
                                  {q.counted ? "Counted" : "Not counted"}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {detail.questions.some(q => q.feedback) && (
                    <div className="mt-6">
                      <div className="card-label" style={{ marginBottom: 8 }}>Feedback</div>
                      <div className="stack">
                        {detail.questions.filter(q => q.feedback).map((q, idx) => (
                          <div key={`${q.QID}-fb-${idx}`} className="muted" style={{ fontSize: "var(--text-xs)" }}>
                            <span className="mono" style={{ color: "var(--text-primary)" }}>{q.QID}:</span>{" "}
                            {q.feedback}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="mt-6">
                    <div className="card-label" style={{ marginBottom: 8 }}>Transcribed script</div>
                    {detail.answer_script ? (
                      <pre className="log-viewer" style={{ maxHeight: 320 }}>
                        {detail.answer_script}
                      </pre>
                    ) : (
                      <p className="muted" style={{ fontSize: "var(--text-sm)" }}>
                        No transcription available for this student.
                      </p>
                    )}
                  </div>

                  <div className="mt-6">
                    <div className="card-label" style={{ marginBottom: 8 }}>Original PDF</div>
                    {pdfUrl ? (
                      <iframe
                        src={pdfUrl}
                        title="Original student PDF"
                        style={{
                          width: "100%",
                          height: 520,
                          border: "1px solid var(--border)",
                          borderRadius: "var(--radius-md)",
                          background: "#fff",
                        }}
                      />
                    ) : pdfError ? (
                      <p className="muted" style={{ fontSize: "var(--text-sm)" }}>{pdfError}</p>
                    ) : (
                      <div className="skeleton" style={{ width: "100%", height: 200 }} />
                    )}
                  </div>
                </>
              )}
            </div>

            <div className="modal-footer">
              <button className="btn btn-secondary btn-sm" onClick={closeDetail}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Rubric display ─────────────────────────────────────────────

interface NormCriterion {
  description: string;
  marks: number | null;
  keywords: string[];
  expectedEvidence: string[];
}

interface NormQuestion {
  id: string;
  totalMarks: number | null;
  questionType: string | null;
  solutionType: string | null;
  anchorTerms: string[];
  criteria: NormCriterion[];
}

interface NormRubric {
  version: string | null;
  note: string | null;
  questions: NormQuestion[];
}

function toNumber(v: unknown): number | null {
  const n = typeof v === "number" ? v : typeof v === "string" ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
}

function toStringList(v: unknown): string[] {
  if (Array.isArray(v)) return v.map(String).filter(Boolean);
  if (typeof v === "string") {
    return v.split(",").map(s => s.trim()).filter(Boolean);
  }
  return [];
}

function firstDefined(rec: Record<string, unknown>, ...keys: string[]): unknown {
  for (const k of keys) {
    const v = rec[k];
    if (v !== undefined && v !== null) return v;
  }
  return undefined;
}

/**
 * Normalize rubric.json into a uniform shape for display.
 *
 * The pipeline's rubric schema is ``{ rubric_version, questions: { qid: {...} } }``,
 * but the JSON comes from an LLM and older runs may differ, so tolerate:
 *  - ``questions`` as a keyed object OR an array of question objects
 *  - camelCase / snake_case field aliases
 *  - ``criteria`` as an array OR a keyed object
 *  - comma-separated strings instead of arrays for terms/evidence
 */
function normalizeRubric(rubric: Rubric): NormRubric {
  const version = rubric.rubric_version ? String(rubric.rubric_version) : null;
  const note = rubric.note ? String(rubric.note) : null;

  // Locate the questions container — `questions`, or a nested `rubric.questions`.
  let container: unknown = rubric.questions;
  if (!container) {
    const nested = (rubric as Record<string, unknown>).rubric;
    if (nested && typeof nested === "object" && !Array.isArray(nested)) {
      container = (nested as Record<string, unknown>).questions ?? nested;
    }
  }

  let rawList: Array<[string, unknown]> = [];
  if (Array.isArray(container)) {
    rawList = container.map((q, i) => {
      const rec = (q ?? {}) as Record<string, unknown>;
      const id = firstDefined(rec, "QID", "question_id", "id");
      return [id !== undefined ? String(id) : String(i + 1), q];
    });
  } else if (container && typeof container === "object") {
    rawList = Object.entries(container as Record<string, unknown>);
  }

  const questions = rawList.map(([id, q]) => {
    const rec = (q ?? {}) as Record<string, unknown>;

    const criteriaRaw = firstDefined(rec, "criteria", "rubric", "marks_breakdown");
    let criteriaList: unknown[] = [];
    if (Array.isArray(criteriaRaw)) criteriaList = criteriaRaw;
    else if (criteriaRaw && typeof criteriaRaw === "object") {
      criteriaList = Object.values(criteriaRaw as Record<string, unknown>);
    }

    const criteria = criteriaList.map(c => {
      const cr = (c ?? {}) as Record<string, unknown>;
      const description = firstDefined(cr, "description", "desc", "criterion");
      return {
        description: description !== undefined ? String(description) : "",
        marks: toNumber(firstDefined(cr, "marks", "points", "max_marks")),
        keywords: toStringList(firstDefined(cr, "keywords", "keyword_terms")),
        expectedEvidence: toStringList(
          firstDefined(cr, "expected_evidence", "expectedEvidence", "evidence"),
        ),
      };
    });

    const questionType = firstDefined(rec, "question_type", "questionType", "type");
    const solutionType = firstDefined(rec, "solution_type", "solutionType");

    return {
      id,
      totalMarks: toNumber(firstDefined(rec, "total_marks", "totalMarks", "marks", "max_marks")),
      questionType: questionType !== undefined ? String(questionType) : null,
      solutionType: solutionType !== undefined ? String(solutionType) : null,
      anchorTerms: toStringList(firstDefined(rec, "anchor_terms", "anchorTerms")),
      criteria,
    };
  });

  return { version, note, questions };
}

function RubricModal({ jobId, onClose }: { jobId: number; onClose: () => void }) {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["job", jobId, "rubric"],
    queryFn: () => getRubric(jobId),
  });

  // Close the modal with the Escape key
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const rubric = useMemo(() => (data ? normalizeRubric(data) : null), [data]);

  return (
    <div className="overlay" onClick={onClose}>
      <div
        className="modal"
        style={{ maxWidth: 780 }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="between modal-header mb-4">
          <div className="row" style={{ gap: 8 }}>
            <h3 className="modal-title" style={{ marginBottom: 0 }}>
              Extracted rubric
            </h3>
            {rubric?.version && (
              <span className="badge badge-neutral mono" style={{ fontSize: "var(--text-xs)" }}>
                v{rubric.version}
              </span>
            )}
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onClose} title="Close">
            <IconX style={{ width: 16, height: 16 }} />
          </button>
        </div>

        <div className="modal-scroll">
          {isLoading && <div className="skeleton" style={{ width: "100%", height: 200 }} />}

          {isError && (
            <div className="muted" style={{ fontSize: "var(--text-sm)" }}>
              Couldn't load the rubric.{" "}
              <button className="btn btn-link btn-sm" onClick={() => refetch()}>
                Retry
              </button>
            </div>
          )}

          {rubric?.note && (
            <div
              className="card mb-4"
              style={{
                borderColor: "var(--warning)",
                background: "color-mix(in oklab, var(--warning) 8%, var(--surface))",
              }}
            >
              <span className="muted" style={{ fontSize: "var(--text-sm)" }}>
                {rubric.note}
              </span>
            </div>
          )}

          {rubric && rubric.questions.length === 0 && (
            <p className="modal-body" style={{ marginBottom: 0 }}>
              No questions were extracted for this job.
            </p>
          )}

          {rubric && rubric.questions.length > 0 && (
            <div className="stack" style={{ gap: 16 }}>
              {rubric.questions.map(q => (
                <RubricQuestionBlock key={q.id} q={q} />
              ))}
            </div>
          )}
        </div>

        <div className="modal-footer">
          <button className="btn btn-secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

function RubricQuestionBlock({ q }: { q: NormQuestion }) {
  return (
    <div className="card" style={{ padding: 16 }}>
      <div className="between mb-4" style={{ flexWrap: "wrap", gap: 8 }}>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <span className="mono" style={{ fontSize: "1rem", fontWeight: 600 }}>
            {q.id}
          </span>
          {q.totalMarks !== null && (
            <span className="badge badge-neutral">{q.totalMarks} marks</span>
          )}
          {q.questionType && <span className="badge badge-neutral">{q.questionType}</span>}
          {q.solutionType && <span className="badge badge-neutral">{q.solutionType}</span>}
        </div>
      </div>

      {q.anchorTerms.length > 0 && (
        <div className="mb-4">
          <ChipList values={q.anchorTerms} />
        </div>
      )}

      {q.criteria.length === 0 ? (
        <p className="muted" style={{ fontSize: "var(--text-sm)", margin: 0 }}>
          No marking criteria extracted for this question.
        </p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 40 }}>#</th>
                <th>Description</th>
                <th style={{ width: 70 }}>Marks</th>
                <th>Keywords</th>
                <th>Expected evidence</th>
              </tr>
            </thead>
            <tbody>
              {q.criteria.map((c, i) => (
                <tr key={`${q.id}-c-${i}`}>
                  <td className="mono tertiary">{i + 1}</td>
                  <td>{c.description || "—"}</td>
                  <td className="mono">{c.marks ?? "—"}</td>
                  <td>{c.keywords.length ? <ChipList values={c.keywords} /> : "—"}</td>
                  <td>{c.expectedEvidence.length ? <ChipList values={c.expectedEvidence} /> : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ChipList({ values }: { values: string[] }) {
  return (
    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
      {values.map((v, i) => (
        <span key={i} className="chip">
          {v}
        </span>
      ))}
    </div>
  );
}