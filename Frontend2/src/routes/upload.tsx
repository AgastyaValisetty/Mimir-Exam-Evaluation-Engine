import { useNavigate } from "react-router-dom";
import { useRef, useState, useEffect } from "react";
import { AppShell, PageHeader } from "@/components/kl/AppShell";
import { IconUpload, IconFile, IconCheck, IconAlert } from "@/components/kl/Icons";
import { uploadChunk } from "@/api/uploads";
import { formatBytes } from "@/lib/format";
import { ChoiceRulesEditor, getChoiceInfo, getChoiceRulesError, type ChoiceRuleDraft } from "@/components/kl/ChoiceRulesEditor";

// Chunk size defaults to 10 MB; override via VITE_CHUNK_SIZE_MB in .env
const CHUNK_SIZE = (Number(import.meta.env.VITE_CHUNK_SIZE_MB) || 10) * 1024 * 1024;
const MAX_CHUNK_RETRIES = 3;

export default function Upload() {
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

  useEffect(() => {
    document.title = "Upload exam — KL AI Exam Evaluator";
  }, []);

  const selectFile = (f: File | null) => {
    setFile(f);
  };

  const totalChunks = file ? Math.max(1, Math.ceil(file.size / CHUNK_SIZE)) : 0;
  const choiceRulesError = getChoiceRulesError(choiceRules);

  const start = async () => {
    if (!file || !examId || choiceRulesError) return;
    setResult(null);
    setUploading(true);
    setProgress(0);
    setChunk(0);

    // Retry a chunk a few times with backoff before giving up — a single
    // dropped request shouldn't abort the whole upload.
    const uploadChunkWithRetry = async (i: number, blob: Blob) => {
      let lastErr: unknown;
      for (let attempt = 0; attempt < MAX_CHUNK_RETRIES; attempt++) {
        try {
          return await uploadChunk(blob, file.name, examId, i, totalChunks, getChoiceInfo(choiceRules));
        } catch (err) {
          lastErr = err;
          if (attempt < MAX_CHUNK_RETRIES - 1) {
            await new Promise((r) => setTimeout(r, 500 * 2 ** attempt)); // 0.5s, 1s, give up
          }
        }
      }
      throw lastErr;
    };

    try {
      const concurrency = 4;
      let completedChunks = 0;
      let createdJobId: number | null = null;

      // Queue of chunk indices [0, 1, ..., totalChunks - 1]
      const queue = Array.from({ length: totalChunks }, (_, idx) => idx);

      const worker = async () => {
        while (queue.length > 0) {
          const i = queue.shift();
          if (i === undefined) break;

          const startByte = i * CHUNK_SIZE;
          const endByte = Math.min(startByte + CHUNK_SIZE, file.size);
          const blob = file.slice(startByte, endByte);

          const response = await uploadChunkWithRetry(i, blob);
          completedChunks++;
          setChunk(completedChunks);
          setProgress(Math.round((completedChunks / totalChunks) * 100));

          if (response?.job_id) {
            createdJobId = response.job_id;
          }
        }
      };

      // Launch parallel workers
      const workers = Array.from({ length: Math.min(concurrency, totalChunks) }, () => worker());
      await Promise.all(workers);

      setUploading(false);
      if (createdJobId) {
        nav(`/jobs/${createdJobId}`);
        return;
      }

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
    const f = e.dataTransfer.files?.[0] ?? null;
    selectFile(f);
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
          <div className="dropzone-hint">No size limit — split into {Math.round(CHUNK_SIZE / (1024 * 1024))} MB chunks automatically</div>
          <input
            ref={inputRef}
            type="file"
            accept=".zip,application/zip"
            hidden
            onChange={(e) => selectFile(e.target.files?.[0] ?? null)}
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
              <button className="btn btn-ghost btn-sm" onClick={() => selectFile(null)}>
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
