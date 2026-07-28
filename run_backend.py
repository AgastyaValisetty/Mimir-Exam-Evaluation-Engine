#!/usr/bin/env python
"""
Convenience runner (root level) — delegates to ``backend/run_backend.py``.

You can also ``cd backend && python run_backend.py`` directly.

Usage
-----
    python run_backend.py               # with Cloudflare tunnel
    python run_backend.py --no-tunnel   # localhost only

Requires
--------
    pip install -r backend/requirements.txt
    cloudflared binary on PATH (or set CLOUDFLARE_BINARY=... in .env)
"""
import subprocess
import sys

if __name__ == "__main__":
    # Re-launch via the self-contained entry point in backend/
    cmd = [sys.executable, "backend/run_backend.py"] + sys.argv[1:]
    sys.exit(subprocess.call(cmd))