"""
Cloudflare tunnel helper.

Spawns a cloudflared subprocess to create a public HTTPS tunnel to the local
FastAPI server.  Handles startup, URL capture, and graceful teardown.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Optional


_cloudflared_process: Optional[subprocess.Popen] = None
_current_tunnel_url: Optional[str] = None


def _find_cloudflared() -> str:
    """Locate the cloudflared binary.

    Resolution order:
      1. ``CLOUDFLARE_BINARY`` env var (absolute or relative path)
      2. ``PATH`` lookup
      3. Common local files (``./cloudflared``, ``./cloudflared.exe``,
         ``./cloudflared-windows-amd64.exe``)
      4. Windows ``%LOCALAPPDATA%\\cloudflared``
    """
    env_path = os.environ.get("CLOUDFLARE_BINARY", "")
    if env_path and os.path.isfile(env_path):
        return env_path

    resolved = shutil.which("cloudflared")
    if resolved:
        return resolved

    # Try a broader set of names / locations
    candidates = [
        "./cloudflared",
        "./cloudflared.exe",
        "./cloudflared-windows-amd64.exe",
    ]
    if sys.platform == "win32":
        localappdata = os.environ.get("LOCALAPPDATA", "")
        if localappdata:
            candidates.append(os.path.join(localappdata, "cloudflared", "cloudflared.exe"))
        candidates.append(os.path.expanduser("~/cloudflared.exe"))

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.abspath(candidate)

    # Fallback — will almost certainly fail, but gives a clear error message.
    return env_path or "cloudflared"


def start_tunnel(port: int, timeout: int = 30) -> str:
    """Start a cloudflared tunnel to ``http://127.0.0.1:{port}``.

    Blocks until the public ``*.trycloudflare.com`` URL is captured from
    cloudflared's stdout (or *timeout* seconds elapse).

    Returns the public URL.

    Raises
    ------
    RuntimeError
        If the tunnel URL could not be obtained within *timeout* seconds.
    FileNotFoundError
        If the ``cloudflared`` binary cannot be found on the system.
    """
    global _cloudflared_process, _current_tunnel_url

    binary = _find_cloudflared()
    if not os.path.isfile(binary) and shutil.which(binary) is None:
        if sys.platform == "win32":
            msg = (
                f"cloudflared binary not found.\n"
                f"  Tried: {binary}\n\n"
                f"  Option A — Download the EXE directly (easiest):\n"
                f"    1. Go to: https://github.com/cloudflare/cloudflared/releases/latest\n"
                f"    2. Download cloudflared-windows-amd64.exe\n"
                f"    3. Rename to cloudflared.exe and place it in this folder\n\n"
                f"  Option B — Install via winget (if you have winget):\n"
                f"    winget install Cloudflare.cloudflared\n\n"
                f"  Option C — Use MSI:\n"
                f"    https://developers.cloudflare.com/cloudflare-one/connections/"
                f"connect-networks/downloads/\n"
            )
        else:
            msg = (
                f"cloudflared binary not found.\n"
                f"  Tried: {binary}\n"
                f"  Install: https://developers.cloudflare.com/cloudflare-one/connections/"
                f"connect-networks/downloads/\n"
                f"  Or place the binary in this directory and set CLOUDFLARE_BINARY=<path>"
            )
        raise FileNotFoundError(msg)

    print(f"[cloudflare] Starting tunnel via: {binary}")
    _cloudflared_process = subprocess.Popen(
        [binary, "tunnel", "--url", f"http://127.0.0.1:{port}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    public_url: Optional[str] = None
    deadline = time.time() + timeout

    # Read stdout line-by-line until we spot the try.cloudflare.com URL
    assert _cloudflared_process.stdout is not None
    for line in iter(_cloudflared_process.stdout.readline, ""):
        stripped = line.rstrip()
        if stripped:
            print(f"[cloudflared] {stripped}")

        match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", stripped)
        if match:
            public_url = match.group(0)
            break

        if time.time() > deadline:
            break

    if public_url:
        _current_tunnel_url = public_url
        print(f"[cloudflare] ✅ Tunnel URL: {public_url}")
        return public_url
    else:
        # Cleanup the hung process
        stop_tunnel()
        raise RuntimeError(
            f"Failed to obtain Cloudflare tunnel URL within {timeout}s.\n"
            f"  Check that cloudflared can connect to the internet."
        )


def stop_tunnel() -> None:
    """Gracefully terminate the cloudflared subprocess."""
    global _cloudflared_process
    proc = _cloudflared_process
    if proc is None:
        return

    print("[cloudflare] Stopping tunnel …")
    if sys.platform == "win32":
        proc.send_signal(signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
    else:
        proc.terminate()

    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)

    _cloudflared_process = None
    print("[cloudflare] Tunnel stopped.")


def get_tunnel_url() -> Optional[str]:
    """Return the current tunnel URL, or ``None`` if not running."""
    return _current_tunnel_url