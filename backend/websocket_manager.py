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
_listener_started = False


async def connect_job(job_id: int, ws: WebSocket):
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
            pubsub.psubscribe("job:*")

            for message in pubsub.listen():
                if message["type"] != "pmessage":
                    continue
                try:
                    data = json.loads(message["data"])
                    job_id = data.get("job_id")
                    if job_id:
                        try:
                            loop = asyncio.get_event_loop()
                            if loop.is_running():
                                asyncio.run_coroutine_threadsafe(
                                    broadcast_job_update(job_id, data), loop
                                )
                        except RuntimeError:
                            pass
                except (json.JSONDecodeError, KeyError):
                    pass
        except Exception as exc:
            print(f"[ws-manager] Redis listener stopped: {exc}")

    t = threading.Thread(target=_run, daemon=True, name="redis-ws-bridge")
    t.start()