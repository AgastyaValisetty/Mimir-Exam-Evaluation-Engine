import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell, PageHeader } from "@/components/app/AppShell";
import { StatusBadge } from "@/components/app/Badge";
import { IconInbox } from "@/components/app/Icons";
import { getJobs, type Job } from "@/api/jobs";
import { formatDateTime } from "@/lib/format";

export const Route = createFileRoute("/jobs/")({
  head: () => ({ meta: [{ title: "Jobs — KL AI Exam Evaluator" }] }),
  component: JobsList,
});

const PAGE_SIZE = 20;

function JobsList() {
  const nav = useNavigate();
  const [status, setStatus] = useState<string>("all");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["jobs", status, q, offset],
    queryFn: () =>
      getJobs({
        status: status === "all" ? undefined : status,
        q: q || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
  });

  const jobs = data?.jobs ?? [];
  const total = data?.total ?? 0;
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const hasPrev = offset > 0;
  const hasNext = offset + PAGE_SIZE < total;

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
            setOffset(0);
          }}
        />
        <select
          className="select"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setOffset(0);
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
                <tr key={j.id} onClick={() => nav({ to: "/jobs/$id", params: { id: String(j.id) } })}>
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
          <div className="pagination">
            <span className="muted" style={{ fontSize: "var(--text-xs)" }}>
              Page {page} of {totalPages} ({total} total)
            </span>
            <div className="row" style={{ gap: 8 }}>
              <button
                className="btn btn-secondary btn-sm"
                disabled={!hasPrev}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
              >
                ← Prev
              </button>
              <button
                className="btn btn-secondary btn-sm"
                disabled={!hasNext}
                onClick={() => setOffset((o) => o + PAGE_SIZE)}
              >
                Next →
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}