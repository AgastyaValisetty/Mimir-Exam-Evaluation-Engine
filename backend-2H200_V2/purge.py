#!/usr/bin/env python
"""
purge.py — Master terminate key for Mimir.

Wipes all job records, uploads, and outputs while keeping user accounts intact.
Use this to clear test jobs and reset to a clean slate.
"""

import shutil
import sys
from pathlib import Path

# Ensure we're running from the repo root or backend dir
import types
_script_dir = Path(__file__).parent.resolve()
for p in [str(_script_dir), str(_script_dir.parent)]:
    if p not in sys.path:
        sys.path.insert(0, p)

if "backend" not in sys.modules:
    backend_pkg = types.ModuleType("backend")
    backend_pkg.__path__ = [str(_script_dir)]
    backend_pkg.__file__ = str(_script_dir / "__init__.py")
    sys.modules["backend"] = backend_pkg

from backend.database import get_db, DB_PATH
from backend.config import UPLOAD_DIR


def confirm():
    """Ask for explicit confirmation before nuking everything."""
    print()
    print("╔══════════════════════════════════════════════════╗")
    print("║  ⚠  PURGE — This will delete ALL jobs data     ║")
    print("║     • All job records from the database         ║")
    print("║     • All uploaded files (uploads/)             ║")
    print("║     • All graded outputs (outputs/)             ║")
    print("║     • User accounts will NOT be touched         ║")
    print("╚══════════════════════════════════════════════════╝")
    print()
    answer = input("Type 'yes' to confirm: ").strip().lower()
    if answer != "yes":
        print("❌ Aborted.")
        sys.exit(1)
    print()


def purge_jobs():
    """Delete every row from the jobs table."""
    conn = get_db()
    cursor = conn.execute("SELECT COUNT(*) as cnt FROM jobs")
    count = cursor.fetchone()["cnt"]

    conn.execute("DELETE FROM jobs")
    conn.commit()
    conn.close()
    print(f"  🗑  Jobs deleted:     {count}")
    return count


def purge_uploads():
    """Remove all files inside the uploads directory (keep the dir itself)."""
    upload_dir = Path(UPLOAD_DIR).resolve()
    if not upload_dir.is_dir():
        print(f"  📁  Uploads dir:      {upload_dir} — does not exist, skipped")
        return 0

    total = 0
    for item in upload_dir.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
            total += 1
        else:
            item.unlink()
            total += 1
    print(f"  🗑  Uploads cleared:  {total} file(s)/folder(s) in {upload_dir}")
    return total


def purge_outputs():
    """Remove every subdirectory inside the outputs directory."""
    outputs_dir = (Path(UPLOAD_DIR).resolve().parent / "outputs")
    if not outputs_dir.is_dir():
        print(f"  📁  Outputs dir:      {outputs_dir} — does not exist, skipped")
        return 0

    total = 0
    for item in outputs_dir.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
            total += 1
        elif item.is_file():
            item.unlink()
            total += 1
    print(f"  🗑  Outputs cleared:  {total} folder(s) in {outputs_dir}")
    return total


def main():
    print()
    print("🔴  Mimir Purge Tool")
    print("━" * 40)

    confirm()

    print("\nCleaning up...\n")

    jobs_count = purge_jobs()
    uploads_count = purge_uploads()
    outputs_count = purge_outputs()

    print("\n" + "━" * 40)
    print(f"✅  Purge complete!")
    print(f"   • {jobs_count} job(s) wiped from database")
    print(f"   • {uploads_count} upload(s) removed")
    print(f"   • {outputs_count} output(s) removed")
    print(f"   • User accounts: untouched")
    print(f"   • DB file:        {DB_PATH}")
    print()


if __name__ == "__main__":
    main()