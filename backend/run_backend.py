#!/usr/bin/env python
"""
One-command backend launcher — works from anywhere.

Usage
-----
    cd backend/
    python run_backend.py              # with Cloudflare tunnel
    python run_backend.py --no-tunnel  # localhost only

You can zip this ``backend/`` folder, upload it to any server, and this
command will Just Work.
"""
import os
import sys

# ── Prepare environment ─────────────────────────────────────────────────────
# This script lives inside the backend/ package directory.
# Add the *parent* to sys.path so ``import backend.xxx`` resolves correctly.
_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _parent not in sys.path:
    sys.path.insert(0, _parent)

# Change to the parent directory so relative paths
# (uploads/, .cloudflare_url) land alongside backend/.
os.chdir(_parent)

# ── Launch ──────────────────────────────────────────────────────────────────
from backend.run import main

if __name__ == "__main__":
    main()