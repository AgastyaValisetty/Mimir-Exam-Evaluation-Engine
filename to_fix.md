# Mimir Evaluation Engine — Bugs & Issues Audit

> **Status**: Review Complete. Listed and ranked by criticality. **DO NOT FIX YET** pending user confirmation.

---

## 🔴 CRITICAL (Must Fix Before Production Use)

### 1. Parallel Chunk Upload Race Condition & Duplicate Job Creation
- **Location**: `backend-2H200_V3/main.py` (lines 92–126) & `Frontend2/src/routes/upload.tsx` (line 61)
- **Root Cause**:
  `Frontend2/src/routes/upload.tsx` uploads chunks with `concurrency = 4`. When the final chunks (e.g. chunk $N-2$ and $N-1$) finish writing to disk concurrently, both FastAPI worker threads execute lines 93–94 at the exact same millisecond:
  ```python
  existing_parts = [user_dir / f"{safe_filename}.part_{i}" for i in range(t_chunks)]
  all_ready = all(p.exists() for p in existing_parts)
  ```
  Both handlers find `all_ready == True`! Both enter the assembly block:
  - Both handlers open `save_path` in `"wb"` mode simultaneously. Handler 2 truncates `save_path` while Handler 1 is writing.
  - While Handler 1 is reading parts, Handler 2 is deleting them with `part.unlink()`.
  - Both handlers execute `INSERT INTO jobs (...)`, creating **two duplicate rows in SQLite** for the exact same upload.
  - Both handlers call `process_next_job()`.
- **What Could Go Wrong**:
  - High probability of corrupted / truncated ZIP archives failing `zipfile.is_zipfile` or failing downstream extraction.
  - Duplicate jobs created for single uploads.
  - Concurrent pipeline queue triggers causing race conditions in Celery / background worker.
- **Recommended Fix Strategy**: Wrap the chunk completion check and archive assembly inside an `asyncio.Lock()` per file, or use atomic file renaming/staging (`.assembling` lockfile) so exactly one worker thread can claim assembly.

---

### 2. Infinite Refetch Network Loop on Results Error in Frontend
- **Location**: `Frontend2/src/routes/jobs.$id.tsx` (lines 411–413)
- **Root Cause**:
  ```tsx
  useEffect(() => {
    if (isError) refetch();
  }, [isError, refetch]);
  ```
  In the `ResultsCsv` component, if `getJobResultsCsv(jobId)` fails (for example, HTTP 404 because files are still saving, HTTP 500 server error, expired auth token, or temporary connection glitch), React Query sets `isError = true`.
  This triggers the `useEffect`, which immediately invokes `refetch()`. The refetched request fails again, `isError` remains `true`, and the component triggers another immediate `refetch()`.
- **What Could Go Wrong**:
  - Creates a relentless infinite loop making hundreds of HTTP requests per second.
  - Freezes the user's browser tab completely (100% CPU lockup).
  - Floods the FastAPI backend and JarvisLabs proxy with request spam, triggering 429 rate limits or server crash.
- **Recommended Fix Strategy**: Remove the automatic `if (isError) refetch()` effect. Rely on manual retry buttons or standard React Query exponential backoff (`retry: 2`).

---

### 3. Output Directory Collisions and Overwriting on Identical ZIP Filenames
- **Location**: `backend-2H200_V3/job_queue.py` (lines 106–114)
- **Root Cause**:
  ```python
  zip_path = Path(save_path)
  zip_name = zip_path.stem
  outputs_root = (Path(UPLOAD_DIR).parent / "outputs" / zip_name).resolve()
  ```
  The pipeline outputs folder is keyed solely on `zip_name` without `job_id`.
- **What Could Go Wrong**:
  - If a faculty member uploads `exam.zip` (Job #1) and later uploads `exam.zip` (Job #2), or if two faculty members upload archives with the same name, Job #2 writes directly to `outputs/exam/`, overwriting Job #1's extracted PDFs, transcriptions, graded scripts, and `master.csv`.
  - If Job #1 is in progress while Job #2 starts, the pipeline crashes or mixes student answers from both exams.
  - When users download results for Job #1 (`/jobs/1/download`), they will receive Job #2's evaluation results.
- **Recommended Fix Strategy**: Namespace the output directory with the unique job ID:
  `outputs_root = (Path(UPLOAD_DIR).parent / "outputs" / f"job_{job_id}_{zip_name}").resolve()`.

---

## 🟠 HIGH (Functional & Data Accuracy Bugs)

### 4. Hardcoded `/50` Total Marks in Evaluator Output
- **Location**: `backend-2H200_V3/evaluator.py` (line 682)
- **Root Cause**:
  ```python
  with open(os.path.join(output_dir, f"{booklet_number}_graded.txt"), "w", encoding="utf-8") as f:
      f.write(f"TOTAL SCORE: {total}/50\n\n{output}")
  ```
  Line 682 hardcodes `/50` regardless of the exam's actual maximum marks.
- **What Could Go Wrong**:
  - For any exam with maximum marks different from 50 (e.g., 20, 70, 72, 100), the generated `*_graded.txt` headers will state `TOTAL SCORE: XX/50`.
  - In `_parse_graded_text` (line 813–814), regex reads `TOTAL SCORE: [0-9.]+/([0-9.]+)` to infer `total_score_max`. If choice logic is bypassed or falls back to text parsing, the maximum score will incorrectly be set to 50 instead of the real total.
- **Recommended Fix Strategy**: Compute rubric total marks dynamically from `rubric.json` or pass `max_marks` into `_grade_script`.

---

### 5. Zero Max Score Bug in `apply_choices_to_json_dir` When Rubric Map is Empty
- **Location**: `backend-2H200_V3/evaluator.py` (lines 1160–1168)
- **Root Cause**:
  ```python
  mandatory_max_marks = sum(
      data.get("total_marks", 0)
      for qid, data in rubric_map.items()
      if qid not in choice_qids
  )
  data["total_score_max"] = mandatory_max_marks + total_choice_max_marks
  ```
  If `rubric_map` is empty (for example, if the answer key had no questions extracted or was not present), `mandatory_max_marks` is 0 and `total_choice_max_marks` is 0.
- **What Could Go Wrong**:
  - `total_score_max` is overwritten to `0` for all students in both the per-student JSON files and `master.csv`.
  - In the UI, student scores display as `42 / 0 (—%)`, and exported CSV files have 0 for maximum marks.
- **Recommended Fix Strategy**: Fall back to preserving existing `data.get("total_score_max")` or summing question `max_marks` if `mandatory_max_marks + total_choice_max_marks == 0`.

---

### 6. Stale Chunks Reused on Re-upload Due to Missing Upload Session ID
- **Location**: `backend-2H200_V3/main.py` (lines 77–78)
- **Root Cause**:
  ```python
  part_path = user_dir / f"{safe_filename}.part_{c_index}"
  ```
  Chunk filenames are scoped only to `username` and `filename`. There is no upload session ID or token.
- **What Could Go Wrong**:
  - If an upload was interrupted (e.g. 5 of 20 chunks uploaded before connection dropped) and the user uploads an updated `exam.zip` with the same name, leftover `.part_0` to `.part_4` from the previous upload are not cleaned up.
  - If the new file has fewer chunks or chunks overwrite unevenly, the backend will stitch together obsolete chunks with new chunks, causing silent corruption of the uploaded archive.
- **Recommended Fix Strategy**: Generate an `upload_id` (UUID) per upload session in `Frontend2/src/routes/upload.tsx`, pass it with each chunk, and store parts under `user_dir / upload_id / ...`.

---

### 7. Broken Rubric Modal Display Due to String `criteria` Schema Mismatch
- **Location**: `Frontend2/src/routes/jobs.$id.tsx` (lines 833–851)
- **Root Cause**:
  In `evaluator.py`, Gemma is instructed to generate rubric questions with `"solution": string` and `"criteria": "Mark breakdown (e.g. 1 mark for method, 1 mark for value)"` (a plain string).
  However, in `jobs.$id.tsx`, `normalizeRubric` expects `criteria` to be an array of criterion objects. Because `criteriaRaw` is a string, `Array.isArray()` and `typeof == 'object'` fail, leaving `criteriaList = []`.
- **What Could Go Wrong**:
  - In the "View Rubric" modal, every question displays: *"No marking criteria extracted for this question"*.
  - The actual `"solution"` text generated by Gemma is completely ignored and hidden from the UI.
- **Recommended Fix Strategy**: Update `normalizeRubric` in `jobs.$id.tsx` to handle string criteria (e.g. `{ description: criteriaRaw, marks: q.totalMarks }`) and display the `solution` field in `RubricQuestionBlock`.

---

## 🟡 MEDIUM (Stability & User Experience Bugs)

### 8. Missing Pipeline Steps in Frontend Stage Tracking & Log Viewer
- **Location**: `Frontend2/src/routes/jobs.$id.tsx` (lines 53–60, 66–68, 369–378) & `Frontend2/src/api/jobs.ts` (lines 5–13)
- **Root Cause**:
  Backend V3 added pipeline stages: `extracting_choices` and `applying_choices`.
  However, in `jobs.$id.tsx`:
  - `ALL_STAGES` does not include `extracting_choices` or `applying_choices`.
  - `STEP_LABEL` does not include them.
  - `handleWsMessage` ignores `data.step` when not in the legacy list.
- **What Could Go Wrong**:
  - In the live log viewer, line 316 renders: `[time] undefined... (0%)` when choice extraction runs.
  - The stage progress bar freezes or does not advance properly during choice extraction because `stageKeys.indexOf(currentStep)` returns `-1`.
- **Recommended Fix Strategy**: Add `extracting_choices` and `applying_choices` to `ALL_STAGES`, `JobStep` type, and `STEP_LABEL`.

---

### 9. WebSocket Disconnect Lacks Auto-Reconnect in `useJobWebSocket`
- **Location**: `Frontend2/src/hooks/useJobWebSocket.ts` (lines 45–52)
- **Root Cause**:
  Unlike `JobNotificationBridge` (which has a 3-second reconnect timeout), `useJobWebSocket` does nothing in `ws.onclose` and `ws.onerror` except log a message.
- **What Could Go Wrong**:
  - If a user experiences a brief network blip, laptop sleep/wake, or proxy reconnect on JarvisLabs, the job progress WebSocket closes permanently.
  - The UI stops receiving live updates until the user manually refreshes the browser page.
- **Recommended Fix Strategy**: Add an exponential-backoff or 3-second reconnection loop inside `useJobWebSocket`.

---

### 10. Potential Unbound Import Crash if Run Outside `run.py`
- **Location**: `backend-2H200_V3/main.py` (line 130)
- **Root Cause**:
  Line 23 cleanly imports:
  ```python
  from .job_queue import process_next_job
  ```
  However, line 130 contains a redundant absolute import:
  ```python
  from backend.job_queue import process_next_job
  ```
- **What Could Go Wrong**:
  - If the backend is executed with `uvicorn main:app` directly (standard deployment or container) instead of `python -m backend.run`, `backend` is not in `sys.modules`.
  - When the final chunk arrives, line 130 crashes with `ModuleNotFoundError: No module named 'backend'`, causing the upload to fail with HTTP 500 right at the final step!
- **Recommended Fix Strategy**: Remove line 130 and use the clean module-level import from line 23.

---

### 11. Non-atomic Concurrent Iteration in WebSocket Broadcast
- **Location**: `backend-2H200_V3/websocket_manager.py` (line 84)
- **Root Cause**:
  `broadcast_job_update` iterates directly over `_connections[job_id]` without copying:
  ```python
  for ws in _connections[job_id]:
      await ws.send_text(payload)
  ```
  (Whereas `broadcast_global` correctly uses `for ws in list(_global_connections):`).
- **What Could Go Wrong**:
  - If a client disconnects while a broadcast loop is awaiting `send_text`, `disconnect_job` mutates `_connections[job_id]`, causing a `RuntimeError: Set/list changed size during iteration`.
- **Recommended Fix Strategy**: Change to `for ws in list(_connections.get(job_id, [])):`.

---

### 12. Admin Self-Deletion Vulnerability
- **Location**: `backend-2H200_V3/auth.py` (lines 202–215)
- **Root Cause**:
  `admin_delete_user` deletes any username passed in `DeleteUserRequest`. There is no check verifying `req.username != admin["username"]` or checking that at least one admin remains.
- **What Could Go Wrong**:
  - An admin can accidentally delete their own account, locking themselves out with no way to recover without manual SQLite manipulation.
- **Recommended Fix Strategy**: Reject deletion if `req.username == admin["username"]`.

---

### 13. Deprecated `datetime.utcnow()` Usage
- **Location**: `backend-2H200_V3/auth.py` (line 45)
- **Root Cause**:
  Uses `datetime.utcnow()`, which is deprecated in Python 3.12+ and produces runtime `DeprecationWarning`s.
- **Recommended Fix Strategy**: Use `datetime.now(timezone.utc)`.

---

## 🟢 LOW (Housekeeping & Minor Cleanup)

### 14. Orphaned Files on Job Deletion
- **Location**: `backend-2H200_V3/jobs.py` (lines 658–670)
- **Root Cause**:
  `DELETE /jobs/{job_id}` deletes the SQLite database row, but does not remove `upload_path` or `output_dir` from the disk.
- **What Could Go Wrong**:
  - Over time, gigabytes of scanned PDFs, image pages, and zip archives remain on the GPU VM disk indefinitely.
- **Recommended Fix Strategy**: Call `shutil.rmtree` on `output_dir` and unlink `upload_path` when a job is deleted.

### 15. Redundant `choice_info.json` Output
- **Location**: `backend-2H200_V3/job_queue.py` (lines 117–125)
- **Root Cause**:
  `job_queue.py` writes both `choice_info.json` and `choices.json`. Downstream tasks (`tasks.py`, `evaluator.py`) only ever read `choices.json`.
- **Recommended Fix Strategy**: Standardize on writing only `choices.json`.

---

## 📋 Previously Resolved Issues (Reference)
1. **Frontend Query Cache Stale / Not Invalidating on Job Completion**: Added invalidation for `["job", jobId, "results-csv"]` and set `staleTime: 0`.
2. **Silent Dummy Fallback in Evaluator**: Replaced dummy scores with 60-second retry polling and clean `RuntimeError` exceptions.
3. **Early Return in `parse_graded_outputs`**: Prevented stale JSON checks from bypassing fresh evaluation parses.
4. **TanStack Start / Nitro Meta-framework Overhead**: Migrated `Frontend2` to pure Vite + React 19 SPA.
