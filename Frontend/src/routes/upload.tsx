import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { AppShell, PageHeader } from "@/components/app/AppShell";
import { IconUpload, IconFile, IconCheck, IconAlert } from "@/components/app/Icons";
import { uploadChunk } from "@/api/uploads";
import { formatBytes } from "@/lib/format";
import { ChoiceRulesEditor, getChoiceInfo, getChoiceRulesError, type ChoiceRuleDraft } from "@/components/app/ChoiceRulesEditor";

export const Route = createFileRoute("/upload")({
  head: () => ({ meta: [{ title: "Upload exam — KL AI Exam Evaluator" }] }),
  component: Upload,
});

const CHUNK_SIZE = 2 * 1024 * 1024; // 2 MB
const MAX_FILE_SIZE = 100 * 1024 * 1024; // 100 MB
const MAX_CHUNK_RETRIES = 3;

function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

function Upload() {
  const nav = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [examId, setExamId] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [chunk, setChunk] = useState(0);
  const [result, setResult] = useState<null | { ok: boolean; msg: string }>(null);
  const [choiceRules, setChoiceRules] = useState<ChoiceRuleDraft[]>([]);

  const totalChunks = file ? Math.max(1, Math.ceil(file.size / CHUNK_SIZE)) : 0;
  const choiceRulesError = getChoiceRulesError(choiceRules);

  const start = async () => {
    if (!file || !examId || choiceRulesError) return;

    // Enforce size limit client-side
    if (file.size > MAX_FILE_SIZE) {
      setResult({
        ok: false,
        msg: `File is ${(file.size / (1024 * 1024)).toFixed(1)} MB, which exceeds the 100 MB maximum.`,
      });
      return;
    }

    setResult(null);
    setUploading(true);
    setProgress(0);
    setChunk(0);

    try {
      for (let i = 0; i < totalChunks; i++) {
        const startByte = i * CHUNK_SIZE;
        const endByte = Math.min(startByte + CHUNK_SIZE, file.size);
        const blob = file.slice(startByte, endByte);

        let lastError: unknown;
        let ok = false;
        for (let attempt = 1; attempt <= MAX_CHUNK_RETRIES; attempt++) {
          try {
            const response = await uploadChunk(blob, file.name, examId, i, totalChunks, getChoiceInfo(choiceRules));
            lastError = undefined;
            setChunk(i + 1);
            setProgress(Math.round(((i + 1) / totalChunks) * 100));

            // If we got a job_id on the final chunk, navigate to job detail
            if (response.job_id && i + 1 === totalChunks) {
              setUploading(false);
              nav({ to: "/jobs/$id", params: { id: String(response.job_id) } });
              return;
            }
            ok = true;
            break;
          } catch (err) {
            lastError = err;
            if (attempt < MAX_CHUNK_RETRIES) {
              await sleep(Math.min(1000 * attempt, 3000));
            }
          }
        }
        if (!ok) throw lastError;
      }

      setUploading(false);
      setResult({ ok: true, msg: `Uploaded ${file.name} to ${examId}` });
    } catch (err: unknown) {
      setUploading(false);
      const msg =
        err instanceof Error && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
            "Upload failed. Check your connection and try again."
          : "Upload failed. Check your connection and try again.";
      setResult({ ok: false, msg });
    }
  };

  const cancel = () => {
    if (uploading) return;
    setFile(null);
    setExamId("");
    setChoiceRules([]);
    setResult(null);
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) setFile(f);
  };

  return (
    <AppShell>
      <PageHeader title="Upload exam" subtitle="Chunked upload with automatic evaluation." />

      <div className="field">
        <label className="label">Exam ID</label>
        <input
          className="input"
          placeholder="e.g. CS101-MID"
          value={examId}
          onChange={(e) => setExamId(e.target.value)}
        />
      </div>

      <ChoiceRulesEditor rules={choiceRules} onChange={setChoiceRules} disabled={uploading} />

      {choiceRulesError && (
        <div className="card mb-4" role="alert" style={{ borderColor: "var(--error)", color: "var(--error)" }}>
          {choiceRulesError}
        </div>
      )}

      <div className="field">
        <label className="label">Exam file (ZIP)</label>
        <div
          className={`dropzone${dragOver ? " dragover" : ""}`}
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
        >
          <IconUpload width={32} height={32} className="dropzone-icon" />
          <div style={{ fontWeight: 500, marginBottom: 4 }}>
            Drop your ZIP file here or click to browse
          </div>
          <div className="dropzone-hint">Up to 100 MB — split into 2 MB chunks automatically</div>
          <input
            ref={inputRef}
            type="file"
            accept=".zip,application/zip"
            hidden
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
      </div>

      {file && (
        <div className="card mb-4">
          <div className="between">
            <div className="row">
              <IconFile />
              <div>
                <div style={{ fontWeight: 500 }}>{file.name}</div>
                <div className="muted" style={{ fontSize: "var(--text-xs)" }}>
                  {formatBytes(file.size)} · {totalChunks} chunk{totalChunks === 1 ? "" : "s"}
                </div>
              </div>
            </div>
            {!uploading && (
              <button className="btn btn-ghost btn-sm" onClick={() => setFile(null)}>
                Remove
              </button>
            )}
          </div>

          {uploading && (
            <div className="mt-6">
              <div className="between mb-2">
                <span className="muted" style={{ fontSize: "var(--text-xs)" }}>
                  Chunk {chunk}/{totalChunks}
                </span>
                <span className="muted mono" style={{ fontSize: "var(--text-xs)" }}>
                  {progress}%
                </span>
              </div>
              <div className="progress">
                <div className="progress-fill" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}
        </div>
      )}

      {result && (
        <div
          className="card mb-4"
          style={{
            borderColor: result.ok ? "var(--success)" : "var(--error)",
            background: result.ok
              ? "color-mix(in oklab, var(--success) 8%, var(--surface))"
              : "color-mix(in oklab, var(--error) 8%, var(--surface))",
          }}
        >
          <div className="row">
            {result.ok ? <IconCheck /> : <IconAlert />}
            <div>
              <div style={{ fontWeight: 500 }}>
                {result.ok ? "Upload complete" : "Upload failed"}
              </div>
              <div className="muted" style={{ fontSize: "var(--text-xs)" }}>
                {result.msg}
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button className="btn btn-secondary" disabled={uploading} onClick={cancel}>
          Cancel
        </button>
        <button
          className="btn btn-primary"
          disabled={!file || !examId || uploading || Boolean(choiceRulesError)}
          onClick={start}
        >
          {uploading ? "Uploading…" : "Upload"}
        </button>
      </div>
    </AppShell>
  );
}
