#!/usr/bin/env python
"""
Single-command entry point for the entire backend.

Usage
-----
    python -m backend.run          # with Cloudflare tunnel
    python -m backend.run --no-tunnel  # localhost only

What it does
------------
1. Starts the FastAPI / uvicorn server in a background thread.
2. Waits for the server to be healthy.
3. Starts a Cloudflare ``trycloudflare.com`` tunnel (unless ``--no-tunnel``).
4. Runs Celery tasks **inline** (eager mode — no separate worker needed).
5. Writes the public tunnel URL to ``.cloudflare_url`` for tooling.
6. Stops everything gracefully on Ctrl+C.

Environment variables (see ``.env``)
-------------------------------------
- ``CLOUDFLARE_TUNNEL`` — set to ``false`` to skip the tunnel.
- ``CLOUDFLARE_BINARY`` — path to the ``cloudflared`` binary.
- ``CELERY_EAGER`` — ``1`` (default) runs tasks inline; ``0`` spawns a worker.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time

import requests
import uvicorn

# ── Patch asyncio so we can run uvicorn in a background thread ──────────────
import nest_asyncio
import types

nest_asyncio.apply()

# Alias this folder as 'backend' in sys.modules so all 'from backend.xxx import ...' resolve
_this_dir = os.path.dirname(os.path.abspath(__file__))
_parent = os.path.dirname(_this_dir)
for p in [_this_dir, _parent]:
    if p not in sys.path:
        sys.path.insert(0, p)

if "backend" not in sys.modules:
    backend_pkg = types.ModuleType("backend")
    backend_pkg.__path__ = [_this_dir]
    backend_pkg.__file__ = os.path.join(_this_dir, "__init__.py")
    sys.modules["backend"] = backend_pkg

from backend.main import app
from backend.config import CLOUDFLARE_TUNNEL, SERVER_PORT, resolve_public_ip
from backend.cloudflare import start_tunnel, stop_tunnel

_SHUTDOWN = threading.Event()
_PORT = SERVER_PORT  # May be bumped if the configured port is busy


# ── Helpers ──────────────────────────────────────────────────────────────────

def _find_free_port(start: int, max_attempts: int = 20) -> int:
    """Return the first free port starting from *start*."""
    for port in range(start, start + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError(f"No free port found between {start}-{start + max_attempts - 1}")


def _run_uvicorn() -> None:
    """Start uvicorn (blocking, runs in background thread)."""
    global _PORT
    _PORT = _find_free_port(SERVER_PORT)
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=_PORT,
        log_level="info",
        reload=False,  # reload + thread + tunnel == bad idea
    )


def _wait_for_server(timeout: int = 15) -> bool:
    """Poll ``/health`` until the server responds."""
    url = f"http://127.0.0.1:{_PORT}/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=2)
            if resp.status_code == 200:
                return True
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(0.5)
    return False


def _start_celery_worker() -> subprocess.Popen | None:
    """Start a real Celery worker subprocess (used when ``CELERY_EAGER=0``)."""
    worker = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "backend.celery_app",
            "worker",
            "--pool=solo",
            "--loglevel=info",
        ],
    )
    return worker


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    # Parse CLI flags
    no_tunnel = "--no-tunnel" in sys.argv

    # ── 1. Start server ──────────────────────────────────────────────────────
    server_thread = threading.Thread(target=_run_uvicorn, daemon=True)
    server_thread.start()

    local_url = f"http://127.0.0.1:{_PORT}"
    print(f"⏳ Waiting for server at {local_url} …")
    if not _wait_for_server():
        print("❌ Server failed to start. Check for port conflicts or import errors.")
        sys.exit(1)
    print(f"✅ FastAPI server is up at {local_url}")

    # ── 2. Start Cloudflare tunnel ──────────────────────────────────────────
    tunnel_url: str | None = None
    if not no_tunnel and CLOUDFLARE_TUNNEL:
        print("🌐 Starting Cloudflare tunnel …")
        try:
            tunnel_url = start_tunnel(_PORT)
        except (FileNotFoundError, RuntimeError) as exc:
            print(f"⚠️  {exc}")
            print("   The server is still running on localhost without a tunnel.")
    else:
        print("🔒 Cloudflare tunnel disabled (--no-tunnel or CLOUDFLARE_TUNNEL=false).")

    # ── 3. Persist the tunnel URL ──────────────────────────────────────────
    if tunnel_url:
        url_path = os.path.join(
            os.path.dirname(__file__), "..", ".cloudflare_url"
        )
        with open(os.path.normpath(url_path), "w") as f:
            f.write(tunnel_url + "\n")
        print(f"📝 Tunnel URL written to .cloudflare_url")

    # ── 4. Celery ──────────────────────────────────────────────────────────
    celery_eager = os.environ.get("CELERY_EAGER", "1")
    celery_proc: subprocess.Popen | None = None
    if celery_eager == "0":
        print("🧑‍🌾 Starting Celery worker (CELERY_EAGER=0) …")
        celery_proc = _start_celery_worker()
        celery_mode = "separate worker"
    else:
        celery_mode = "eager (inline — tasks run in-process)"

    # ── 5. Check Redis availability ────────────────────────────────────────
    redis_available = False
    redis_msg = ""
    try:
        import redis as redis_py
        r = redis_py.Redis(host="localhost", port=6379, db=0, socket_connect_timeout=2)
        r.ping()
        redis_available = True
    except Exception as exc:
        redis_available = False
        redis_msg = str(exc)

    if redis_available:
        print(f"✅ Redis is available at localhost:6379 — real-time WebSocket progress will stream.")
    else:
        print(f"⚠️  Redis is NOT available at localhost:6379.")
        print(f"   ({redis_msg})")
        print(f"   Progress updates still reach the frontend live — in eager mode")
        print(f"   (the default) tasks run in-process, so the server broadcasts")
        print(f"   WebSocket updates directly without needing Redis.")

    # ── 6. Summary ──────────────────────────────────────────────────────────
    public_ip = resolve_public_ip()
    public_url = tunnel_url if tunnel_url else f"http://{public_ip}:{_PORT}"
    ws_url = tunnel_url.replace("https://", "wss://").replace("http://", "ws://") if tunnel_url else f"ws://{public_ip}:{_PORT}"

    print()
    print("=" * 64)
    print(f"  🚀  Server Port:      {_PORT}")
    print(f"  🔗  Local URL:        {local_url}")
    if tunnel_url:
        print(f"  🌐  Public Tunnel:    {tunnel_url}")
        print(f"  📡  WebSocket URL:    {ws_url}/ws")
    else:
        print(f"  🌐  Public URL:       {public_url}")
        print(f"  📡  WebSocket URL:    {ws_url}/ws")
        print(f"  ℹ️   Note: JarvisLabs NAT blocks direct port {_PORT} from the internet.")
    print(f"  🧑‍🌾  Celery:          {celery_mode}")
    if redis_available:
        print(f"  ✅  Redis:           available at localhost:6379 (live WebSocket progress)")
    else:
        print(f"  ⚠️   Redis:           NOT available — WebSocket progress streams in-process")
    print(f"  📦  Chunk size:       {os.environ.get('CHUNK_SIZE_MB', '10')} MB (parallel upload enabled)")
    print(f"  📁  Upload dir:       {os.environ.get('UPLOAD_DIR', 'uploads')}")
    print(f"  ⚡  Concurrency:      OCR={os.environ.get('OCR_CONCURRENCY', '360')} | Grading={os.environ.get('GRADING_CONCURRENCY', '360')}")
    print("-" * 64)
    print(f"  💡 For Frontend2: Paste into Frontend2/.env:")
    print(f"     VITE_API_URL={public_url}")
    print(f"     VITE_WS_URL={ws_url}")
    print(f"     VITE_CHUNK_SIZE_MB={os.environ.get('CHUNK_SIZE_MB', '10')}")
    print("-" * 64)
    print(f"  Press Ctrl+C to stop everything")
    print("=" * 64)
    print()

    # ── 7. Idle until Ctrl+C ────────────────────────────────────────────────
    try:
        while not _SHUTDOWN.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        pass

    # ── 7. Graceful shutdown ────────────────────────────────────────────────
    print("\n🛑 Shutting down …")
    stop_tunnel()
    if celery_proc:
        celery_proc.terminate()
        try:
            celery_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            celery_proc.kill()
    print("👋 Done. Goodbye.")


if __name__ == "__main__":
    main()