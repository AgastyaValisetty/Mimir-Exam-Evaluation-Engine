import { createFileRoute, Link, notFound, useNavigate } from "@tanstack/react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AppShell, PageHeader } from "@/components/mimir/AppShell";
import { StatusBadge, StepBadge } from "@/components/mimir/Badge";
import {
  IconArrowLeft,
  IconDownload,
  IconRefresh,
} from "@/components/mimir/Icons";
import { getJob, retryJob, getJobDownloadUrl } from "@/api/jobs";
import { formatDateTime } from "@/lib/format";
import { useState, useCallback, useEffect } from "react";
import { useJobWebSocket, type JobProgressEvent } from "@/hooks/useJobWebSocket";
import type { JobStep } from "@/lib/mimir-data";

export const Route = createFileRoute("/jobs/$id")({
  head: ({ params }) => ({ meta: [{ title: `Job #${params.id} — Mimir` }] }),
  component: JobDetail,
  notFoundComponent: () => (
    <AppShell>
      <PageHeader title="Job not found" subtitle="This job doesn't exist or has been removed." />
      <Link to="/jobs" className="btn btn-secondary">
        <IconArrowLeft style={{ width: 16, height: 16 }} /> Back to jobs
      </Link>
    </AppShell>
  ),
});

function JobDetail() {
  const { id } = Route.useParams();
  const jobId = Number(id);
  const queryClient = useQueryClient();
  const [confirmRetry, setConfirmRetry] = useState(false);
  const [downloadMsg, setDownloadMsg] = useState<string | null>(null);

  // Track live WS updates
  const [liveProgress, setLiveProgress] = useState<number | null>(null);
  const [liveStep, setLiveStep] = useState<JobStep | null>(null);
  // Per-stage progress map: e.g. { "transcribing": 80, "evaluating": 40 }
  const [stageProgress, setStageProgress] = useState<Record<string, number>>({});

  const ALL_STAGES: { key: string; label: string }[] = [
    { key: "unzipping", label: "Unzipping" },
    { key: "transcribing", label: "Transcribing PDFs" },
    { key: "processing_rubric", label: "Processing rubric" },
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

  // Sync stage progress from polling data (when WS is not available)
  useEffect(() => {
    if (!job) return;
    const currentStep = job.step;
    const currentProgress = job.progress ?? 0;
    const stageKeys = ALL_STAGES.map(s => s.key);
    const idx = stageKeys.indexOf(currentStep);

    setStageProgress(prev => {
      const next = { ...prev };
      // Mark all stages before current as 100 (completed)
      for (let i = 0; i < idx; i++) {
        // Only override if WS hasn't reported a value (WS takes priority)
        if (prev[stageKeys[i]] === undefined) {
          next[stageKeys[i]] = 100;
        }
      }
      // Set current stage progress from polling (if WS hasn't reported)
      if (idx >= 0 && prev[currentStep] === undefined) {
        next[currentStep] = currentProgress;
      }
      // Mark completed status
      if (job.status === "completed") {
        for (const k of stageKeys) {
          if (next[k] === undefined) next[k] = 100;
        }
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
      const token = localStorage.getItem("mimir-token");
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
      const chunks: Uint8Array[] = [];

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