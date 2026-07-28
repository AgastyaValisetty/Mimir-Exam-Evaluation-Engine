from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import aiofiles
import os
import mimetypes

from .database import get_db
from .auth import get_current_user, require_admin

router = APIRouter(tags=["jobs"])


# ─── Schemas ───────────────────────────────────────────────

class RetryRequest(BaseModel):
    pass


# ─── Helpers ───────────────────────────────────────────────

def _row_to_job(row) -> dict:
    d = dict(row)  # Convert sqlite3.Row to plain dict
    return {
        "id": d["id"],
        "exam_id": d["exam_id"],
        "filename": d["filename"],
        "status": d["status"],
        "progress": d["progress"],
        "step": d.get("step", "pending"),
        "created_by": d["created_by"],
        "created_at": d["created_at"],
        "started_at": d["started_at"],
        "completed_at": d["completed_at"],
        "error_msg": d.get("error_msg"),
    }


# ─── Routes ────────────────────────────────────────────────

@router.get("/jobs")
def list_jobs(
    status: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    """List jobs — admin sees all, regular users see only their own."""
    conn = get_db()

    where_clauses = []
    params = []

    if not user.get("is_admin"):
        where_clauses.append("created_by = ?")
        params.append(user["username"])

    if status:
        where_clauses.append("status = ?")
        params.append(status)

    if q:
        where_clauses.append("exam_id LIKE ?")
        params.append(f"%{q}%")

    where = ""
    if where_clauses:
        where = "WHERE " + " AND ".join(where_clauses)

    count_row = conn.execute(
        f"SELECT COUNT(*) as cnt FROM jobs {where}", params
    ).fetchone()
    total = count_row["cnt"] if count_row else 0

    rows = conn.execute(
        f"SELECT * FROM jobs {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()

    conn.close()
    return {"jobs": [_row_to_job(r) for r in rows], "total": total}


@router.get("/jobs/{job_id}")
def get_job(
    job_id: int,
    user: dict = Depends(get_current_user),
):
    conn = get_db()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Job not found")

    # Regular users can only see their own jobs
    if not user.get("is_admin") and row["created_by"] != user["username"]:
        raise HTTPException(status_code=404, detail="Job not found")

    return {"job": _row_to_job(row)}


@router.post("/jobs/{job_id}/retry")
def retry_job(
    job_id: int,
    req: RetryRequest,
    user: dict = Depends(get_current_user),
):
    conn = get_db()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()

    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Job not found")

    # Regular users can only retry their own jobs
    if not user.get("is_admin") and row["created_by"] != user["username"]:
        conn.close()
        raise HTTPException(status_code=404, detail="Job not found")

    conn.execute(
        """UPDATE jobs
           SET status = 'queued', progress = 0, completed_at = NULL, error_msg = NULL
           WHERE id = ?""",
        (job_id,),
    )
    conn.commit()
    conn.close()

    # Try to advance the queue — this retried job will wait its turn.
    from .job_queue import process_next_job
    process_next_job()

    return {"status": "ok"}


@router.get("/jobs/{job_id}/results")
def get_job_results(
    job_id: int,
    user: dict = Depends(get_current_user),
):
    conn = get_db()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Job not found")

    row = dict(row)  # convert sqlite3.Row → plain dict so .get() works

    if not user.get("is_admin") and row["created_by"] != user["username"]:
        raise HTTPException(status_code=404, detail="Job not found")

    output_dir = row.get("output_dir")
    zip_path = _find_results_zip(job_id, output_dir)

    if row["status"] != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Job status is '{row['status']}', not 'completed'. Results not available yet.",
        )

    return {
        "message": "",
        "job_id": job_id,
        "filename": row["filename"],
        "results_available": zip_path is not None or output_dir is not None,
        "download_url": f"/jobs/{job_id}/download",
    }


def _find_results_zip(job_id: int, output_dir: str | None) -> str | None:
    """Locate an existing results ZIP for a job, or None."""
    if not output_dir:
        return None
    base = os.path.join(output_dir, f"{os.path.basename(output_dir)}_output_json")
    # Check for existing zip
    for candidate in [f"{base}.zip", f"{output_dir}.zip"]:
        if os.path.isfile(candidate):
            return candidate
    # Check for a *_output_json/ folder
    json_dir = f"{output_dir}_output_json" if not output_dir.endswith("_output_json") else output_dir
    if os.path.isdir(json_dir):
        return json_dir
    return None


@router.get("/jobs/{job_id}/download")
def download_job_results(
    job_id: int,
    user: dict = Depends(get_current_user),
):
    """
    Download job results as a ZIP, streamed in chunks.

    First tries to serve the pre-built ZIP created by the pipeline's
    ``create_zip_task``.  If that doesn't exist, creates the ZIP on-the-fly
    from the parsed output folder.  Always streams to the client in 1 MB
    chunks, and saves a copy to the user's configured download_dir if set.
    """
    import shutil
    import tempfile

    conn = get_db()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()

    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Job not found")

    row = dict(row)  # convert sqlite3.Row → plain dict so .get() works

    if not user.get("is_admin") and row["created_by"] != user["username"]:
        conn.close()
        raise HTTPException(status_code=404, detail="Job not found")

    if row["status"] != "completed":
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Job status is '{row['status']}', not 'completed'. Results not available yet.",
        )

    output_dir = row.get("output_dir")
    if not output_dir or not os.path.isdir(output_dir):
        conn.close()
        raise HTTPException(status_code=404, detail="Job output directory not found on disk.")

    conn.close()

    zip_name = f"{os.path.basename(output_dir)}_results"
    json_dir = os.path.join(output_dir, f"{os.path.basename(output_dir)}_output_json")

    # Fall back to output_dir if no *_output_json subfolder exists
    if not os.path.isdir(json_dir):
        json_dir = output_dir

    # ── Try to use the pre-built ZIP from the pipeline ───────────────────
    prebuilt_zip = f"{json_dir}.zip"
    use_prebuilt = os.path.isfile(prebuilt_zip)

    if use_prebuilt:
        source_zip = prebuilt_zip
        file_size = os.path.getsize(source_zip)
        filename_display = f"{os.path.basename(json_dir)}.zip"

        # Optionally save a copy to the user's configured download dir
        user_dir_setting = _get_user_download_dir(user["username"])
        if user_dir_setting:
            os.makedirs(user_dir_setting, exist_ok=True)
            save_path = os.path.join(user_dir_setting, f"{zip_name}.zip")
            if not os.path.isfile(save_path):
                shutil.copy2(source_zip, save_path)

        async def _stream_prebuilt():
            """Yield 1 MB chunks from the pre-built ZIP, no cleanup needed."""
            CHUNK_SIZE = 1024 * 1024
            async with aiofiles.open(source_zip, "rb") as f:
                while chunk := await f.read(CHUNK_SIZE):
                    yield chunk

        media_type, _ = mimetypes.guess_type(filename_display)
        return StreamingResponse(
            _stream_prebuilt(),
            media_type=media_type or "application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename_display}"',
                "Content-Length": str(file_size),
            },
        )

    # ── Fallback: create ZIP on-the-fly ─────────────────────────────────
    # Optionally save a copy to the user's configured download dir
    user_dir_setting = _get_user_download_dir(user["username"])
    if user_dir_setting:
        os.makedirs(user_dir_setting, exist_ok=True)
        save_path = os.path.join(user_dir_setting, f"{zip_name}.zip")
        shutil.make_archive(
            base_name=os.path.splitext(save_path)[0],
            format="zip",
            root_dir=json_dir,
        )

    # Create temp ZIP for streaming to the browser
    temp_zip_path = os.path.join(tempfile.gettempdir(), f"{zip_name}.zip")
    shutil.make_archive(
        base_name=os.path.splitext(temp_zip_path)[0],
        format="zip",
        root_dir=json_dir,
    )

    if not os.path.isfile(temp_zip_path):
        raise HTTPException(status_code=500, detail="Failed to create results archive.")

    file_size = os.path.getsize(temp_zip_path)
    filename_display = f"{zip_name}.zip"

    async def _stream_zip():
        """Async generator that yields 1 MB chunks and cleans up afterwards."""
        CHUNK_SIZE = 1024 * 1024
        try:
            async with aiofiles.open(temp_zip_path, "rb") as f:
                while chunk := await f.read(CHUNK_SIZE):
                    yield chunk
        finally:
            try:
                os.remove(temp_zip_path)
            except OSError:
                pass

    media_type, _ = mimetypes.guess_type(filename_display)
    return StreamingResponse(
        _stream_zip(),
        media_type=media_type or "application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename_display}"',
            "Content-Length": str(file_size),
        },
    )


def _get_user_download_dir(username: str) -> str | None:
    """Fetch the user's configured download directory from DB."""
    try:
        conn = get_db()
        row = conn.execute(
            "SELECT download_dir FROM users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()
        if row and row["download_dir"]:
            d = row["download_dir"].strip()
            return d if d else None
        return None
    except Exception:
        return None


@router.delete("/jobs/{job_id}")
def delete_job(
    job_id: int,
    admin: dict = Depends(require_admin),
):
    conn = get_db()
    cursor = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    conn.commit()
    deleted = cursor.rowcount
    conn.close()

    if deleted == 0:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"status": "ok", "deleted": job_id}