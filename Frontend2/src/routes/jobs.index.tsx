import { useNavigate } from "react-router-dom";
import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell, PageHeader } from "@/components/kl/AppShell";
import { StatusBadge } from "@/components/kl/Badge";
import { IconInbox } from "@/components/kl/Icons";
import { getJobs, type Job } from "@/api/jobs";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 20;

export default function JobsList() {
  const nav = useNavigate();
  const [status, setStatus] = useState<string>("all");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);

  useEffect(() => {
    document.title = "Jobs — KL AI Exam Evaluator";
  }, []);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["jobs", status, q, page],
    queryFn: () =>
      getJobs({
        status: status === "all" ? undefined : status,
        q: q || undefined,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });

  const jobs = data?.jobs ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <AppShell>
      <PageHeader title="Jobs" subtitle="Every exam batch, past and present." />

      <div className="filter-bar">
        <input
          className="input"
          placeholder="Search by exam ID…"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(0);
          }}
        />
        <select
          className="select"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All statuses</option>
          <option value="queued">Queued</option>
          <option value="pending">Pending</option>
          <option value="processing">Processing</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="retrying">Retrying</option>
        </select>
      </div>

      {isLoading ? (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Exam</th>
                <th>Filename</th>
                <th>Status</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {[1, 2, 3].map((i) => (
                <tr key={i}>
                  <td colSpan={5}>
                    <div className="skeleton" style={{ width: "100%", height: 20 }} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : isError ? (
        <div className="card">
          <div className="empty">
            <p className="empty-msg">Failed to load jobs.</p>
            <span className="btn btn-secondary btn-sm" onClick={() => window.location.reload()}>
              Retry
            </span>
          </div>
        </div>
      ) : jobs.length === 0 ? (
        <div className="card">
          <div className="empty">
            <IconInbox width={48} height={48} className="empty-icon" />
            <p className="empty-msg">
              {q || status !== "all"
                ? "No jobs match these filters."
                : "No jobs yet — upload your first exam."}
            </p>
          </div>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table table-clickable">
            <thead>
              <tr>
                <th>ID</th>
                <th>Exam</th>
                <th>Filename</th>
                <th>Status</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((j: Job) => (
                <tr key={j.id} onClick={() => nav(`/jobs/${j.id}`)} style={{ cursor: "pointer" }}>
                  <td className="mono">#{j.id}</td>
                  <td>{j.exam_id}</td>
                  <td className="muted">{j.filename}</td>
                  <td>
                    <StatusBadge status={j.status} />
                  </td>
                  <td className="muted">{formatDateTime(j.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="between mt-4">
          <span className="muted" style={{ fontSize: "var(--text-xs)" }}>
            Showing {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {total}
          </span>
          <div className="row">
            <button
              className="btn btn-secondary btn-sm"
              disabled={page === 0}
              onClick={() => setPage((p) => p - 1)}
            >
              ← Prev
            </button>
            <button
              className="btn btn-secondary btn-sm"
              disabled={page >= totalPages - 1}
              onClick={() => setPage((p) => p + 1)}
            >
              Next →
            </button>
          </div>
        </div>
      )}
    </AppShell>
  );
}
