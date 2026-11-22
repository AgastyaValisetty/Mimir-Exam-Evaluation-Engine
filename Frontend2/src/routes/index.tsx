import { Link, useNavigate } from "react-router-dom";
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell, PageHeader } from "@/components/kl/AppShell";
import { StatusBadge } from "@/components/kl/Badge";
import { IconUpload, IconInbox } from "@/components/kl/Icons";
import { useAuth } from "@/hooks/useAuth";
import { getJobs } from "@/api/jobs";
import { relativeTime } from "@/lib/format";

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 18) return "Good afternoon";
  return "Good evening";
}

const STATS_LIMIT = 1000;

export default function Dashboard() {
  const nav = useNavigate();
  const { user } = useAuth();

  useEffect(() => {
    document.title = "Dashboard — KL AI Exam Evaluator";
  }, []);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["dashboard-jobs"],
    queryFn: () => getJobs({ limit: STATS_LIMIT }),
  });

  const jobs = data?.jobs ?? [];
  const total = data?.total ?? 0;
  const completed = jobs.filter((j) => j.status === "completed").length;
  const failed = jobs.filter((j) => j.status === "failed").length;
  const active = jobs.filter(
    (j) => j.status === "queued" || j.status === "processing" || j.status === "retrying" || j.status === "pending",
  ).length;
  const recent = jobs.slice(0, 5);

  return (
    <AppShell>
      <PageHeader
        title={`${greeting()}, ${user?.username ?? "User"}`}
        subtitle="Your evaluation activity across all exams."
        actions={
          <Link to="/upload" className="btn btn-primary">
            <IconUpload style={{ width: 16, height: 16 }} />
            Upload exam
          </Link>
        }
      />

      {isLoading ? (
        <div className="stats-grid">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="card">
              <div className="skeleton" style={{ width: "60%", height: 14, marginBottom: 12 }} />
              <div className="skeleton" style={{ width: "40%", height: 28 }} />
            </div>
          ))}
        </div>
      ) : (
        <div className="stats-grid">
          <Stat label="Total jobs" value={total} />
          <Stat label="Completed" value={completed} tone="success" />
          <Stat label="In progress" value={active} tone="blue" />
          <Stat label="Failed" value={failed} tone="error" />
        </div>
      )}

      <div className="between mb-4">
        <h2 className="card-title">Recent jobs</h2>
        <Link to="/jobs" className="btn btn-link">
          View all →
        </Link>
      </div>

      {isError ? (
        <div className="card">
          <div className="empty">
            <p className="empty-msg">Failed to load jobs.</p>
            <span className="btn btn-secondary btn-sm" onClick={() => window.location.reload()}>
              Retry
            </span>
          </div>
        </div>
      ) : isLoading ? (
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
      ) : recent.length === 0 ? (
        <div className="card">
          <div className="empty">
            <IconInbox width={48} height={48} className="empty-icon" />
            <p className="empty-msg">No jobs yet — upload your first exam.</p>
            <Link to="/upload" className="btn btn-primary">
              Upload exam
            </Link>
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
              {recent.map((j) => (
                <tr key={j.id} onClick={() => nav(`/jobs/${j.id}`)} style={{ cursor: "pointer" }}>
                  <td className="mono">#{j.id}</td>
                  <td>{j.exam_id}</td>
                  <td className="muted">{j.filename}</td>
                  <td>
                    <StatusBadge status={j.status} />
                  </td>
                  <td className="muted">{relativeTime(j.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AppShell>
  );
}

function Stat({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: "success" | "error" | "blue";
}) {
  const color =
    tone === "success"
      ? "var(--success)"
      : tone === "error"
        ? "var(--error)"
        : tone === "blue"
          ? "var(--blue)"
          : "var(--text-primary)";
  return (
    <div className="card">
      <div className="card-label">{label}</div>
      <div className="card-value" style={{ color }}>
        {value}
      </div>
    </div>
  );
}
