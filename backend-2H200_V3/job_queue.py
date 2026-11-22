"""
queue.py — FIFO job queue for Mimir.

Processes jobs one at a time in submission order (first uploaded = first processed).
Each job runs through the full pipeline (unzip → OCR → rubric → evaluate → parse)
before the next queued job is picked up.
"""

import json
import threading
from pathlib import Path

from .database import get_db
from .config import UPLOAD_DIR
from .choice_info import save_choice_info

_lock = threading.Lock()


def process_next_job():
    """
    Find the oldest ``queued`` job and start its pipeline.

    Only fires when no job currently has status ``processing``, so at most
    one pipeline runs at any time.  Safe to call from multiple threads /
    processes — uses an atomic UPDATE with a ``status = 'queued'`` guard
    to prevent double-claiming.
    """
    print("[queue] process_next_job called")
    with _lock:
        conn = get_db()

        # ── Is another job already running? ────────────────────────────────
        running = conn.execute(
            "SELECT id FROM jobs WHERE status = 'processing' LIMIT 1"
        ).fetchone()
        if running:
            conn.close()
            print(f"[queue] Job #{running['id']} is already processing — skipping")
            return

        # ── Pick the oldest queued job ─────────────────────────────────────
        row = conn.execute(
            "SELECT id, filename, upload_path, choice_info FROM jobs "
            "WHERE status = 'queued' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        if not row:
            conn.close()
            print("[queue] No queued jobs — nothing to do")
            return

        job_id = row["id"]
        save_path = row["upload_path"]
        filename = row["filename"]
        try:
            choice_info = json.loads(row["choice_info"] or '{"rules": []}')
        except json.JSONDecodeError:
            choice_info = {"rules": []}

        # ── Atomically claim it (only UPDATE if still queued) ──────────────
        cursor = conn.execute(
            "UPDATE jobs SET status = 'processing', step = 'pending', "
            "progress = 0 WHERE id = ? AND status = 'queued'",
            (job_id,),
        )
        conn.commit()
        conn.close()

        if cursor.rowcount == 0:
            print(f"[queue] Job #{job_id} was claimed by another process — skipping")
            return

    print(f"[queue] Starting job #{job_id} ({filename})")
    _launch_pipeline(job_id, save_path, choice_info)


# ── Private helpers ────────────────────────────────────────────────────────────


def _launch_pipeline(job_id: int, save_path: str, choice_info: dict):
    """
    Spin up the full Celery chain in a daemon background thread.

    Because Celery eager mode (the default) is *synchronous*, we must run
    the chain in a separate thread so the queue manager can return immediately.
    """

    def _run():
        # Local imports to avoid circular dependencies at module load time.
        from celery import chain
        from backend.celery_app import celery_app
        from backend.tasks import (
            unzip_task,
            transcribe_task,
            rubric_task,
            choice_extractor_task,
            evaluate_task,
            parse_task,
            apply_choices_task,
            create_zip_task,
            finalize_task,
        )
        from backend.evaluator import QWEN_PORT, GEMMA_PORT
        from backend.config import OCR_CONCURRENCY, GRADING_CONCURRENCY

        zip_path = Path(save_path)
        zip_name = zip_path.stem
        outputs_root = (Path(UPLOAD_DIR).parent / "outputs" / zip_name).resolve()
        extract_dir = outputs_root / "_extracted"
        pics_out_dir = outputs_root / "pics"
        transcript_out_dir = outputs_root / "transcriptions"
        graded_dir = outputs_root / "graded"
        json_dir = outputs_root / f"{zip_name}_output_json"

        for d in [extract_dir, pics_out_dir, transcript_out_dir, graded_dir, json_dir]:
            d.mkdir(parents=True, exist_ok=True)
        save_choice_info(choice_info, outputs_root)

        # If manual choice_info was provided, write it to the job's outputs root (parent) so
        # downstream tasks read choices.json from the parent outputs directory rather than
        # nesting it under graded/. This keeps choices next to the outputs folder itself.
        if choice_info and choice_info.get("rules"):
            import json
            choices_file = outputs_root / "choices.json"
            choices_file.write_text(json.dumps(choice_info, indent=2) + "\n", encoding="utf-8")
            print(f"[queue] Manual choices saved to {choices_file}")

        conn = get_db()
        conn.execute(
            "UPDATE jobs SET output_dir = ? WHERE id = ?",
            (str(outputs_root), job_id),
        )
        conn.commit()
        conn.close()

        pipeline = chain(
            unzip_task.si(job_id, str(save_path), str(extract_dir)),
            # Pre-compute rubric & extract choice rules immediately from answer key / question paper
            rubric_task.si(job_id, "", str(graded_dir), GEMMA_PORT),
            choice_extractor_task.si(job_id, str(extract_dir), str(graded_dir), GEMMA_PORT),
            transcribe_task.si(
                job_id,
                str(extract_dir),
                str(pics_out_dir),
                str(transcript_out_dir),
                "",
                OCR_CONCURRENCY,
                QWEN_PORT,
            ),
            evaluate_task.si(
                job_id,
                str(transcript_out_dir),
                str(graded_dir),
                None,
                GRADING_CONCURRENCY,
                GEMMA_PORT,
            ),
            # parse_task will read choices from outputs_root/choices.json (parent) or graded/choices.json if present
            parse_task.si(job_id, str(graded_dir), str(json_dir), choice_info),
            # Apply choice rules to the parsed JSON files (mark counted flags & update totals)
            apply_choices_task.si(job_id, str(json_dir), str(graded_dir)),
            # Create a ZIP archive of the parsed JSON results
            create_zip_task.si(job_id, str(json_dir)),
            # finalize_task triggers the NEXT queued job
            finalize_task.si(job_id),
        )
        pipeline.delay()

    t = threading.Thread(target=_run, daemon=True)
    t.start()
