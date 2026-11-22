# Issues & Bugs to Fix

## 1. Frontend Query Cache Stale / Not Invalidating on Job Completion
- **Symptom**: When a job completes, the student results table continues showing stale data (e.g. 0 / 72 or previous placeholder scores) unless the user does a hard browser refresh (`Ctrl + Shift + R`) or restarts the dev server.
- **Root Cause**:
  In `Frontend2/src/routes/jobs.$id.tsx` (around lines 77–80):
  ```tsx
  if (data.status === "completed") {
    queryClient.invalidateQueries({ queryKey: ["job", jobId] });
  }
  ```
  The WebSocket handler invalidates `["job", jobId]`, but **fails to invalidate** `["job", jobId, "results-csv"]`.
  Because `ResultsCsv` uses `queryKey: ["job", jobId, "results-csv"]`, TanStack React Query serves the stale cached result indefinitely.
- **Fix**:
  Update `handleWsMessage` in `Frontend2/src/routes/jobs.$id.tsx` and `Frontend/src/routes/jobs.$id.tsx`:
  ```tsx
  if (data.status === "completed") {
    queryClient.invalidateQueries({ queryKey: ["job", jobId] });
    queryClient.invalidateQueries({ queryKey: ["job", jobId, "results-csv"] });
  }
  ```
  Also set `staleTime: 0` or invalidate on job status change inside the `useEffect` watching `job?.status === "completed"`.

---

## 2. Silent Dummy Fallback in Evaluator
- **Symptom**: If the LLM grading server (Gemma / Qwen) crashes or fails to respond, all students receive score 0 without any error or warning.
- **Root Cause**: `_produce_dummy_evaluations` and `_produce_dummy_rubric` were silently writing 0 scores instead of raising an error.
- **Fix**: Replaced silent dummy fallbacks in `evaluator.py` with `_wait_for_server_ready` polling retry loops (up to 60s) and explicit `RuntimeError` exceptions so jobs fail cleanly with error notifications.

---

## 3. Early Return in `parse_graded_outputs` Skipping Graded Text Files
- **Symptom**: Re-running or retrying jobs when an output directory already contains `.json` files could cause the parser to skip re-reading `*_graded.txt` files.
- **Root Cause**: Lines 901–944 in `evaluator.py` returned early if `output_dir` had existing `.json` files.
- **Fix**: Ensure `parse_graded_outputs` always processes the fresh `*_graded.txt` files as the ground truth.


---

## 4. Replaced TanStack Start / Nitro Meta-framework with Pure Vite + React SPA
- **Symptom**: Sluggish dev server, SSR hydration errors, duplicate route generation (`routeTree.gen.ts`), complex `useRouterState` abstractions, and unpredictable caching.
- **Root Cause**: The template was using `@tanstack/react-start` bundled with `nitro` and `@lovable.dev/vite-tanstack-config`, adding heavy SSR overhead for what is strictly a client-side faculty dashboard.
- **Fix**: Replaced the entire meta-framework with a pure Vite + React 19 SPA:
  - Standard `index.html` and `src/main.tsx` entry point.
  - Standard `react-router-dom` client-side routes.
  - Clean `App.tsx` layout with `AuthGate` client-side protection.
  - Retained `tailwindcss` v4 and standard `@tanstack/react-query` with `staleTime: 0`.
  - Removed all obsolete TanStack Start artifacts (`start.ts`, `server.ts`, `routeTree.gen.ts`, `router.tsx`, `__root.tsx`).
  - Production build completes in ~500ms with 0 errors.
