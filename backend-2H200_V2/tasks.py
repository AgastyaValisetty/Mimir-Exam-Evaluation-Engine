import glob
import json
import os
import time
import traceback
from pathlib import Path

from backend.celery_app import celery_app
from backend.database import get_db
from backend.config import OCR_CONCURRENCY, GRADING_CONCURRENCY
from .evaluator import (
    QWEN_PORT,
    GEMMA_PORT,
    unzip_pdfs,
    transcribe_sync,
    rubric_sync,
    evaluate_sync,
    parse_graded_outputs,
    create_results_zip,
    choice_extract_sync,
    apply_choices_sync,
)

# Lazy Redis client — created on first use, not at import time.
_redis_client = None


def _get_redis():
    global _redis_client
    if _redis_client is None:
        try:
            import redis as redis_py
            _redis_client = redis_py.Redis(host="localhost", port=6379, db=1)
        except Exception:
            _redis_client = False  # Sentinel: Redis unavailable
    return _redis_client if _redis_client is not False else None


def _publish(job_id: int, step: str, progress: int, status: str = "processing"):
    """Push a progress update to connected WebSocket clients for this job.

    Two paths:
    1. In-process broadcast — works without Redis. Celery eager tasks run on a
       daemon thread inside the FastAPI process, so we hand the message
       straight to the WS manager, which schedules it onto the server loop.
    2. Redis pub/sub — only needed for ``CELERY_EAGER=0`` where the pipeline
       runs in a separate worker process; the server's Redis bridge relays it.
    """
    payload = json.dumps({
        "job_id": job_id,
        "status": status,
        "step": step,
        "progress": progress,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    })
    try:
        from backend.websocket_manager import publish_job
        publish_job(job_id, json.loads(payload))
    except Exception:
        pass

    # In eager mode the in-process broadcast above already reaches every client,
    # so skip Redis to avoid double-delivery through the bridge. A real worker
    # (CELERY_EAGER=0) lives in a different process and needs Redis.
    if os.getenv("CELERY_EAGER", "1") != "1":
        try:
            _get_redis().publish(f"job:{job_id}", payload)
        except Exception:
            pass  # Redis not available — in-process broadcast already handled it

    # A terminal status transition also raises a global toast notification.
    if status in ("completed", "failed"):
        _notify_terminal(job_id, status)


def _notify_terminal(job_id: int, status: str):
    """Broadcast a global job notification (completed / failed) for toasts.

    Sent over the global WS channel (and Redis when ``CELERY_EAGER=0``) so any
    connected client sees a toast when a job finishes, regardless of page.
    """
    try:
        conn = get_db()
        row = conn.execute(
            "SELECT filename FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        conn.close()
        filename = row["filename"] if row else None
    except Exception:
        filename = None

    message = {
        "type": "job_notification",
        "job_id": job_id,
        "filename": filename,
        "status": status,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        from backend.websocket_manager import publish_global
        publish_global(message)
    except Exception:
        pass

    if os.getenv("CELERY_EAGER", "1") != "1":
        try:
            _get_redis().publish("notifications:job", json.dumps(message))
        except Exception:
            pass


def _update_db(job_id: int, **kwargs):
    """Update job fields in SQLite."""
    if not kwargs:
        return
    sets = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [job_id]
    try:
        conn = get_db()
        conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", vals)
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[tasks] DB error: {e}")


def _trigger_next_job():
    """Ask the queue manager to process the next waiting job."""
    try:
        from backend.job_queue import process_next_job
        process_next_job()
    except Exception as e:
        print(f"[tasks] queue trigger failed: {e}")


def _run_step(job_id: int, step_name: str, fn, *args, progress_total: int | None = None, **kwargs):
    """Wrapper that runs a step with error handling, DB + pub/sub updates.

    If *progress_total* is given, passes a ``progress_callback(current, total)``
    to *fn* so it can report item-level completion during the step.
    """
    try:
        _update_db(job_id, status="processing", step=step_name, progress=0,
                   started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        _publish(job_id, step_name, 0)

        if progress_total is not None:
            def _progress(current: int, total: int):
                pct = min(int(current / total * 100), 99)  # leave 100 for the "done" call below
                _update_db(job_id, step=step_name, progress=pct)
                _publish(job_id, step_name, pct)
            kwargs["progress_callback"] = _progress

        fn(*args, **kwargs)

        _update_db(job_id, step=step_name, progress=100)
        _publish(job_id, step_name, 100)
        return {"job_id": job_id, "step": step_name, "status": "done"}
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        print(f"[tasks] ❌ {step_name} failed for job #{job_id}: {err_msg}")
        traceback.print_exc()
        _update_db(job_id, status="failed", step=step_name, error_msg=err_msg)
        _publish(job_id, step_name, 0, status="failed")

        # Unblock the queue so the next queued job can start.
        _trigger_next_job()

        raise  # Re-raise so Celery knows the task failed


# =============================================================================
# CELERY TASKS
# =============================================================================

@celery_app.task(bind=True, max_retries=0)
def unzip_task(self, job_id: int, zip_path: str, output_base: str):
    """
    Unzip the uploaded zip and set up the output directory structure.
    Extracts to: {output_base}/{zip_name}/_extracted/
    """
    # Count total files for progress reporting
    import zipfile as _zipfile
    try:
        with _zipfile.ZipFile(zip_path, "r") as _zf:
            _total = len(_zf.namelist())
    except Exception:
        _total = 100  # fallback

    return _run_step(job_id, "unzipping", unzip_pdfs, zip_path, output_base,
                     progress_total=_total)


@celery_app.task(bind=True, max_retries=0)
def transcribe_task(self, job_id: int, pdf_dir: str, pics_out_dir: str, transcript_out_dir: str,
                    sys_prompt: str, concurrency: int = OCR_CONCURRENCY, port: int = QWEN_PORT):
    # Estimate folder count for progress
    _subs = [d for d in os.listdir(pics_out_dir) if os.path.isdir(os.path.join(pics_out_dir, d))] if os.path.isdir(pics_out_dir) else []
    _total = max(len(_subs), 1)
    return _run_step(job_id, "transcribing", transcribe_sync,
                     pdf_dir, pics_out_dir, transcript_out_dir, sys_prompt, concurrency, port,
                     progress_total=_total)


@celery_app.task(bind=True, max_retries=0)
def rubric_task(self, job_id: int, key_file_location: str, output_directory: str, port: int = GEMMA_PORT):
    """
    Generate rubric from answer key PDF.

    If key_file_location is a directory (not a file), scans it for a key PDF.
    If key_file_location is empty, looks in output_directory's parent for _extracted/.
    """
    # Auto-discover key file if not explicitly given
    resolved_key = key_file_location
    if not key_file_location or not os.path.isfile(key_file_location):
        # Try scanning potential locations
        candidates = []
        if key_file_location and os.path.isdir(key_file_location):
            scan_dir = key_file_location
        else:
            # Walk up from output_directory to find _extracted/
            out_path = Path(output_directory)
            for parent in [out_path, out_path.parent]:
                extracted = parent / "_extracted"
                if extracted.is_dir():
                    scan_dir = str(extracted)
                    break
            else:
                scan_dir = None

        if scan_dir:
            for pdf in Path(scan_dir).rglob("*.pdf"):
                stem = pdf.stem.lower().replace(" ", "_").replace("-", "_")
                if any(kw in stem for kw in ["key", "answer_key", "answerkey", "rubric", "solution"]):
                    candidates.append(str(pdf))

    if not resolved_key or not os.path.isfile(resolved_key):
        if candidates:
            resolved_key = candidates[0]
        else:
            print(f"[tasks] ⚠️ No answer key found for job #{job_id}. Skipping rubric step.")
            _update_db(job_id, step="processing_rubric", progress=100)
            _publish(job_id, "processing_rubric", 100)
            return {"job_id": job_id, "step": "processing_rubric", "status": "skipped"}

    return _run_step(job_id, "processing_rubric", rubric_sync,
                     resolved_key, output_directory, port)


@celery_app.task(bind=True, max_retries=0)
def choice_extractor_task(self, job_id: int, key_file_location: str, output_directory: str, port: int = GEMMA_PORT):
    """
    Extract choice rules (pick_n, or_groups) from the question paper PDF using Gemma.

    Only runs if no manual choices were provided by the user via UI.
    Saves choices JSON to output_directory/choices.json for parse_task to use.
    """
    # Try to find the question paper (QP) in the extracted folder
    qp_path = key_file_location
    if not qp_path or not os.path.isfile(qp_path):
        out_path = Path(output_directory)
        for parent in [out_path, out_path.parent]:
            extracted = parent / "_extracted"
            if extracted.is_dir():
                for pdf in extracted.rglob("*.pdf"):
                    stem = pdf.stem.lower().replace(" ", "_").replace("-", "_")
                    if any(kw in stem for kw in ["qp", "question_paper", "questionpaper", "paper", "exam"]):
                        qp_path = str(pdf)
                        break
                if qp_path and os.path.isfile(qp_path):
                    break

    if not qp_path or not os.path.isfile(qp_path):
        print(f"[tasks] ⚠️ No question paper found for job #{job_id}. Skipping choice extraction.")
        _update_db(job_id, step="extracting_choices", progress=100)
        _publish(job_id, "extracting_choices", 100)
        return {"job_id": job_id, "step": "extracting_choices", "status": "skipped", "choices": None}

    parent_dir = os.path.dirname(output_directory)
    choices_output = os.path.join(parent_dir, "choices.json")

    # Check if choices already provided manually (from UI) in parent outputs dir first,
    # fall back to graded/choices.json for backward compatibility.
    if os.path.isfile(choices_output):
        with open(choices_output, "r") as f:
            try:
                existing = json.load(f)
                print(f"[tasks] ✅ Manual choices found for job #{job_id}, skipping auto-extraction.")
                _update_db(job_id, step="extracting_choices", progress=100)
                _publish(job_id, "extracting_choices", 100)
                return {"job_id": job_id, "step": "extracting_choices", "status": "manual", "choices": existing}
            except json.JSONDecodeError:
                pass

    graded_choices = os.path.join(output_directory, "choices.json")
    if os.path.isfile(graded_choices):
        with open(graded_choices, "r") as f:
            try:
                existing = json.load(f)
                print(f"[tasks] ✅ Manual choices found in graded/ for job #{job_id}, skipping auto-extraction.")
                _update_db(job_id, step="extracting_choices", progress=100)
                _publish(job_id, "extracting_choices", 100)
                return {"job_id": job_id, "step": "extracting_choices", "status": "manual", "choices": existing}
            except json.JSONDecodeError:
                pass

    # Run choice extraction (write choices.json into parent outputs dir)
    try:
        _update_db(job_id, status="processing", step="extracting_choices", progress=0)
        _publish(job_id, "extracting_choices", 0)

        # Pass parent_dir (a directory) so evaluator writes parent_dir/choices.json
        choice_extract_sync(qp_path, parent_dir, port)

        _update_db(job_id, step="extracting_choices", progress=100)
        _publish(job_id, "extracting_choices", 100)

        with open(choices_output, "r") as f:
            choices = json.load(f)

        print(f"[tasks] ✅ Choices extracted for job #{job_id}: {choices}")
        return {"job_id": job_id, "step": "extracting_choices", "status": "done", "choices": choices}
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        print(f"[tasks] ❌ choice extraction failed for job #{job_id}: {err_msg}")
        traceback.print_exc()
        _update_db(job_id, status="failed", step="extracting_choices", error_msg=err_msg)
        _publish(job_id, "extracting_choices", 0, status="failed")
        _trigger_next_job()
        raise


@celery_app.task(bind=True, max_retries=0)
def evaluate_task(self, job_id: int, transcriptions_directory: str, output_directory: str,
                  grading_prompt: str | None = None, concurrency: int = GRADING_CONCURRENCY, port: int = GEMMA_PORT):
    _scripts = glob.glob(os.path.join(transcriptions_directory, "*_transcription.txt")) if os.path.isdir(transcriptions_directory) else []
    _total = max(len(_scripts), 1)
    return _run_step(job_id, "evaluating", evaluate_sync,
                     transcriptions_directory, output_directory, grading_prompt, concurrency, port,
                     progress_total=_total)


@celery_app.task(bind=True, max_retries=0)
def parse_task(self, job_id: int, graded_dir: str, output_dir: str | None = None,
               choices: list | None = None):
    try:
        _update_db(job_id, status="processing", step="parsing_evaluated_scripts", progress=0)
        _publish(job_id, "parsing_evaluated_scripts", 0)

        # Count graded files for progress
        _graded = glob.glob(os.path.join(graded_dir, "*_graded.txt")) if os.path.isdir(graded_dir) else []
        _total = max(len(_graded), 1)
        _completed = 0

        def _parse_progress(current: int, total: int):
            nonlocal _completed
            _completed = current
            pct = min(int(current / total * 100), 99)
            _update_db(job_id, step="parsing_evaluated_scripts", progress=pct)
            _publish(job_id, "parsing_evaluated_scripts", pct)

        # Auto-load choices from choices.json if not provided manually. Prefer parent outputs dir first.
        if not choices:
            parent_choices = os.path.join(os.path.dirname(graded_dir), "choices.json")
            graded_choices = os.path.join(graded_dir, "choices.json")
            if os.path.isfile(parent_choices):
                try:
                    with open(parent_choices, "r") as f:
                        choices = json.load(f)
                    print(f"[tasks] ✅ Loaded auto-extracted choices for job #{job_id} from parent outputs: {choices}")
                except json.JSONDecodeError:
                    choices = None
            elif os.path.isfile(graded_choices):
                try:
                    with open(graded_choices, "r") as f:
                        choices = json.load(f)
                    print(f"[tasks] ✅ Loaded auto-extracted choices for job #{job_id} from graded/: {choices}")
                except json.JSONDecodeError:
                    choices = None

        # Auto-load rubric from rubric.json
        rubric = None
        rubric_file = os.path.join(graded_dir, "rubric.json")
        if os.path.isfile(rubric_file):
            try:
                with open(rubric_file, "r") as f:
                    rubric = json.load(f)
                print(f"[tasks] ✅ Loaded rubric for job #{job_id}")
            except json.JSONDecodeError:
                rubric = None

        parse_graded_outputs(graded_dir, output_dir, choices, rubric,
                             progress_callback=_parse_progress)

        _update_db(job_id, step="parsing_evaluated_scripts", progress=100)
        _publish(job_id, "parsing_evaluated_scripts", 100)
        return {"job_id": job_id, "step": "parsing_evaluated_scripts", "status": "done"}
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        print(f"[tasks] ❌ parse failed for job #{job_id}: {err_msg}")
        traceback.print_exc()
        _update_db(job_id, status="failed", step="parsing_evaluated_scripts", error_msg=err_msg)
        _publish(job_id, "parsing_evaluated_scripts", 0, status="failed")

        # Unblock the queue so the next queued job can start.
        _trigger_next_job()

        raise


@celery_app.task(bind=True, max_retries=0)
def apply_choices_task(self, job_id: int, output_json_dir: str, graded_dir: str | None = None):
    """
    Celery task wrapper that applies choice rules to parsed JSON files.
    """
    # Count files for progress reporting
    _jsons = glob.glob(os.path.join(output_json_dir, "*.json")) if os.path.isdir(output_json_dir) else []
    _total = max(len(_jsons), 1)
    return _run_step(job_id, "applying_choices", apply_choices_sync, output_json_dir, graded_dir,
                     progress_total=_total)


@celery_app.task(bind=True, max_retries=0)
def create_zip_task(self, job_id: int, output_json_dir: str):
    """
    Create a ZIP archive of the parsed output JSON folder.

    Produces ``{output_json_dir}.zip`` so the download endpoint can serve
    a pre-built archive instead of creating one on the fly.
    """
    try:
        _update_db(job_id, status="processing", step="creating_zip", progress=0)
        _publish(job_id, "creating_zip", 0)

        zip_path = create_results_zip(output_json_dir)

        _update_db(job_id, step="creating_zip", progress=100,
                   status="completed", completed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        _publish(job_id, "creating_zip", 100)
        _publish(job_id, "completed", 100, status="completed")
        print(f"[tasks] ✅ results ZIP created for job #{job_id}: {zip_path}")
        return {"job_id": job_id, "step": "creating_zip", "status": "done", "zip_path": zip_path}
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        print(f"[tasks] ❌ create_zip failed for job #{job_id}: {err_msg}")
        traceback.print_exc()
        _update_db(job_id, status="failed", step="creating_zip", error_msg=err_msg)
        _publish(job_id, "creating_zip", 0, status="failed")

        # Unblock the queue so the next queued job can start.
        _trigger_next_job()
        raise


@celery_app.task(bind=True, max_retries=0)
def finalize_task(self, job_id: int):
    """
    Final step in the pipeline — triggers the next queued job.

    This task is appended to the end of every job's chain so that, regardless
    of eager or async mode, the queue advances automatically.
    """
    print(f"[tasks] finalize_task for job #{job_id} — triggering next queued job")
    _trigger_next_job()
    return {"job_id": job_id, "step": "finalize", "status": "done"}