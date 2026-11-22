import json
import asyncio
import threading
from fastapi import WebSocket, WebSocketDisconnect


# Lazy Redis client — created on first use, not at import time.
_redis_client = None


def _get_redis():
    global _redis_client
    if _redis_client is None:
        import redis as redis_py
        _redis_client = redis_py.Redis(host="localhost", port=6379, db=1)
    return _redis_client


# Track connected clients per job
_connections: dict[int, list[WebSocket]] = {}
# Global (non-job-scoped) clients — receive job notifications (toasts)
_global_connections: list[WebSocket] = []
_listener_started = False

# The server's running event loop — captured at startup / first WS connect.
# Progress publishers run on worker threads (Celery eager tasks), so we need
# the loop to schedule the async broadcast back onto it.
_loop: asyncio.AbstractEventLoop | None = None


def set_loop(loop: asyncio.AbstractEventLoop | None = None):
    """Record the server's event loop.

    Called from the uvicorn loop at startup and whenever a WS connects, so
    ``publish_job``/the Redis bridge can hand coroutines to the right thread.
    """
    global _loop
    if loop is not None:
        _loop = loop
    else:
        try:
            _loop = asyncio.get_running_loop()
        except RuntimeError:
            pass


def publish_job(job_id: int, message: dict):
    """Thread-safe, in-process broadcast to WS clients for *job_id*.

    Safe to call from any thread (Celery eager tasks run on a daemon thread
    inside this process): schedules the async broadcast onto the server's
    running event loop. No-op when the job has no connected clients or the
    loop isn't running yet.
    """
    loop = _loop
    if loop is None or not loop.is_running():
        return
    try:
        asyncio.run_coroutine_threadsafe(broadcast_job_update(job_id, message), loop)
    except Exception:
        pass


async def connect_job(job_id: int, ws: WebSocket):
    set_loop()
    await ws.accept()
    if job_id not in _connections:
        _connections[job_id] = []
    _connections[job_id].append(ws)


def disconnect_job(job_id: int, ws: WebSocket):
    if job_id in _connections:
        _connections[job_id] = [w for w in _connections[job_id] if w != ws]
        if not _connections[job_id]:
            del _connections[job_id]


async def broadcast_job_update(job_id: int, message: dict):
    """Push a message to all WebSocket clients for this job."""
    if job_id not in _connections:
        return
    payload = json.dumps(message)
    for ws in _connections[job_id]:
        try:
            await ws.send_text(payload)
        except Exception:
            pass


# ── Global notifications (job toasts) ─────────────────────────────────────────


def publish_global(message: dict):
    """Thread-safe, in-process broadcast to *all* global WS clients.

    Mirrors ``publish_job``: safe from any thread (Celery eager tasks run on a
    daemon thread inside this process) and no-ops when the loop isn't running.
    """
    loop = _loop
    if loop is None or not loop.is_running():
        return
    try:
        asyncio.run_coroutine_threadsafe(broadcast_global(message), loop)
    except Exception:
        pass


async def connect_global(ws: WebSocket):
    set_loop()
    await ws.accept()
    _global_connections.append(ws)


def disconnect_global(ws: WebSocket):
    if ws in _global_connections:
        _global_connections.remove(ws)


async def broadcast_global(message: dict):
    """Push a message to all global WebSocket clients (job notifications)."""
    if not _global_connections:
        return
    payload = json.dumps(message)
    for ws in list(_global_connections):
        try:
            await ws.send_text(payload)
        except Exception:
            pass


def start_redis_listener():
    """Run in a background thread — listens to Redis pub/sub and forwards to WS clients.

    Gracefully skips if Redis is not available (no crash).
    """
    global _listener_started
    if _listener_started:
        return
    _listener_started = True

    def _run():
        try:
            import redis as redis_py
            r = redis_py.Redis(host="localhost", port=6379, db=1)
            # Test connection
            r.ping()
        except Exception:
            print("[ws-manager] Redis not available — progress streams via polling only.")
            return

        try:
            pubsub = r.pubsub()
            pubsub.psubscribe("job:*", "notifications:*")

            for message in pubsub.listen():
                if message["type"] != "pmessage":
                    continue
                channel = message["channel"]
                try:
                    data = json.loads(message["data"])
                except (json.JSONDecodeError, TypeError):
                    continue
                # Uses the loop captured at startup/first connect, not
                # get_event_loop() — that raises in this non-main thread.
                if channel.startswith("job:"):
                    job_id = data.get("job_id")
                    if job_id:
                        publish_job(job_id, data)
                elif channel.startswith("notifications:"):
                    publish_global(data)
        except Exception as exc:
            print(f"[ws-manager] Redis listener stopped: {exc}")

    t = threading.Thread(target=_run, daemon=True, name="redis-ws-bridge")
    t.start()