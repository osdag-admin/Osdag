"""Per-user folder for everything Osdag writes at runtime.

The install folder can be read-only for the user (e.g. an all-users install under
ProgramData), so nothing is written there. Core decides the root folder and owns the
folders below; the GUI adds its own inside USER_DIR (see osdag_gui/ui/utils/user_paths.py).

    <USER_DIR>/
        database/        Intg_osdag.sqlite (see database_setup.py)
        logs/modules/    per-design-module logs
        logs/app/        uncaught-exception logs
        logs/crashes/    CrashLogger dumps
        cache/images/    3d/top/front/side.png rendered for design reports

Standard library only: this module must stay importable before anything else in Osdag.
"""
import os
import shutil
import sys
from pathlib import Path


def _user_dir():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(base) / ".osdag"
    return Path.home() / ".osdag"


USER_DIR = _user_dir()
DATABASE_DIR = USER_DIR / "database"
LOGS_DIR = USER_DIR / "logs"
MODULE_LOGS_DIR = LOGS_DIR / "modules"
APP_LOGS_DIR = LOGS_DIR / "app"
CRASH_DIR = LOGS_DIR / "crashes"
IMAGES_DIR = USER_DIR / "cache" / "images"

for _folder in (DATABASE_DIR, MODULE_LOGS_DIR, APP_LOGS_DIR, CRASH_DIR, IMAGES_DIR):
    _folder.mkdir(parents=True, exist_ok=True)


def migrate_once(src, dst):
    """Copy a file or folder from an old location to its new one, unless dst already exists.

    Copy only: src is never modified or removed. Returns True if something was copied.
    """
    src, dst = Path(src), Path(dst)
    if dst.exists() or not src.exists():
        return False
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
        return True
    except OSError as e:
        print(f"[WARNING] Could not migrate {src} -> {dst}: {e}")
        return False
