#!/usr/bin/env python
"""
One-command backend launcher — works from anywhere.

Usage
-----
    python run_backend.py              # starts FastAPI server (port in env.conf)
    python run_backend.py --no-tunnel  # skip Cloudflare tunnel
"""
import os
import sys
import types

# ── Prepare environment & alias 'backend' ──────────────────────────────────
_this_dir = os.path.dirname(os.path.abspath(__file__))
_parent = os.path.dirname(_this_dir)

for p in [_this_dir, _parent]:
    if p not in sys.path:
        sys.path.insert(0, p)

os.chdir(_this_dir)

# 1. Alias this folder as 'backend' in sys.modules so all 'from backend.xxx import ...' resolve!
if "backend" not in sys.modules:
    backend_pkg = types.ModuleType("backend")
    backend_pkg.__path__ = [_this_dir]
    backend_pkg.__file__ = os.path.join(_this_dir, "__init__.py")
    sys.modules["backend"] = backend_pkg

# 2. Automatically create symlink ../backend -> this folder if it doesn't exist
if os.path.basename(_this_dir) != "backend":
    symlink_path = os.path.join(_parent, "backend")
    if not os.path.exists(symlink_path):
        try:
            os.symlink(_this_dir, symlink_path)
            print(f"[setup] Created symlink {symlink_path} -> {_this_dir}")
        except Exception:
            pass

# ── Launch ──────────────────────────────────────────────────────────────────
try:
    from backend.run import main
except ImportError:
    from run import main

if __name__ == "__main__":
    main()
