import type { JobStatus, JobStep } from "@/lib/mimir-data";

export function StatusBadge({ status }: { status: JobStatus }) {
  return <span className={`badge badge-${status}`}>{status}</span>;
}

const STEP_LABELS: Record<JobStep, string> = {
  pending: "Pending",
  unzipping: "Unzipping",
  transcribing: "Transcribing",
  processing_rubric: "Processing rubric",
  evaluating: "Evaluating",
  parsing_evaluated_scripts: "Parsing scripts",
  creating_zip: "Creating ZIP",
  completed: "Completed",
};

const STEP_COLORS: Record<JobStep, string> = {
  pending: "var(--text-tertiary)",
  unzipping: "var(--blue)",
  transcribing: "var(--blue)",
  processing_rubric: "var(--orange)",
  evaluating: "var(--purple)",
  parsing_evaluated_scripts: "var(--teal)",
  creating_zip: "var(--teal)",
  completed: "var(--success)",
};

export function StepBadge({ step }: { step: JobStep }) {
  return (
    <span
      className="badge"
      style={{
        background: `color-mix(in oklab, ${STEP_COLORS[step] ?? "var(--text-tertiary)"} 15%, var(--surface))`,
        color: STEP_COLORS[step] ?? "var(--text-tertiary)",
        borderColor: `color-mix(in oklab, ${STEP_COLORS[step] ?? "var(--text-tertiary)"} 30%, transparent)`,
      }}
    >
      {STEP_LABELS[step] ?? step}
    </span>
  );
}
