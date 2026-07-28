import aiofiles
import json
import time
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .config import UPLOAD_DIR, SERVER_PORT
from .auth import router as auth_router, get_current_user
from .jobs import router as jobs_router
from .database import get_db
from .websocket_manager import connect_job, disconnect_job, broadcast_job_update, start_redis_listener
from .cloudflare import get_tunnel_url
from .job_queue import process_next_job
from .choice_info import parse_choice_info

app = FastAPI(title="ZIP Chunk Uploader")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Length"],
)

# Include auth routes (prefix /auth)
app.include_router(auth_router)

# Include jobs routes (prefix /jobs — routes defined in jobs.py)
app.include_router(jobs_router)

# Ensure the upload directory exists
UPLOAD_PATH = Path(UPLOAD_DIR)
UPLOAD_PATH.mkdir(exist_ok=True)


@app.post("/upload-chunk/")
async def upload_chunk(
    file: UploadFile = File(...),
    filename: str = Form(...),
    exam_id: str = Form(...),
    chunk_index: str = Form(...),
    total_chunks: str = Form(...),
    choice_info: str | None = Form(None),
    user: dict = Depends(get_current_user),  # <-- protected
):
    """Receive one chunk and append it to the target file in UPLOAD_DIR.

    On the final chunk, creates a job record in the database.
    """
    try:
        c_index = int(chunk_index)
        t_chunks = int(total_chunks)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chunk indexes must be integers") from exc
    if t_chunks < 1 or c_index < 0 or c_index >= t_chunks:
        raise HTTPException(status_code=400, detail="Invalid chunk indexes")

    # Namespace files by username so uploads don't mix
    user_dir = UPLOAD_PATH / user["username"]
    user_dir.mkdir(exist_ok=True)
    safe_filename = Path(filename).name
    if not safe_filename or safe_filename != filename or not safe_filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Filename must be a ZIP filename without a path")
    save_path = user_dir / safe_filename
    normalized_choice_info = parse_choice_info(choice_info) if c_index + 1 == t_chunks else None

    mode = "wb" if c_index == 0 else "ab"

    async with aiofiles.open(save_path, mode) as f:
        await f.write(await file.read())

    print(f"[upload] Chunk {c_index + 1}/{t_chunks} saved -> {save_path.name}")

    response = {
        "status": "ok",
        "chunk": c_index,
        "total": t_chunks,
        "filename": filename,
    }

    # On final chunk: create a job record with status *queued*
    if c_index + 1 == t_chunks:
        print(f"[upload] {safe_filename} fully assembled in {user_dir}/")
        conn = get_db()
        cursor = conn.execute(
            """INSERT INTO jobs (exam_id, filename, status, progress, step, created_by, upload_path, choice_info, created_at)
               VALUES (?, ?, 'queued', 0, 'pending', ?, ?, ?, CURRENT_TIMESTAMP)""",
            (exam_id, safe_filename, user["username"], str(save_path), json.dumps(normalized_choice_info)),
        )
        conn.commit()
        job_id = cursor.lastrowid
        conn.close()
        response["job_id"] = job_id
        print(f"[upload] Job #{job_id} created (queued) for {filename}")

        # ── Try to advance the queue ─────────────────────────────────────
        # If no job is currently processing, this will pick up the new job.
        # If one is already running, the new job simply waits in line.
        from backend.job_queue import process_next_job
        process_next_job()

    return response


@app.on_event("startup")
async def startup():
    start_redis_listener()
    # Process any queued jobs left from a previous run.
    process_next_job()


@app.websocket("/ws/{job_id}")
async def websocket_endpoint(websocket: WebSocket, job_id: int):
    await connect_job(job_id, websocket)
    try:
        while True:
            # Keep the connection alive; client may send pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        disconnect_job(job_id, websocket)


@app.get("/tunnel-url")
def tunnel_url():
    """Return the current Cloudflare tunnel public URL (or null if not active)."""
    url = get_tunnel_url()
    return {"tunnel_url": url}


@app.get("/health")
def health():
    return {"ok": True}


if __name__ == "__main__":
    print(f"[start] Server running on http://localhost:{SERVER_PORT}")
    uvicorn.run(app, host="0.0.0.0", port=SERVER_PORT)
