"""The GUI's own folders inside Osdag's per-user folder.

Core decides where the per-user folder is (osdag_core.utils.user_paths.USER_DIR) and owns
the database, logs and image cache. The GUI adds:

    <USER_DIR>/projects/
        user_data.sqlite      recent projects / recent modules
        last_designs/         <Module>.osi, the last inputs used in each module
        reports/file_<id>/    report.tex + images of each recent project
"""
from importlib.resources import files
from pathlib import Path

from osdag_core.utils.user_paths import USER_DIR, IMAGES_DIR, migrate_once

PROJECTS_DIR = USER_DIR / "projects"
USER_DATABASE = PROJECTS_DIR / "user_data.sqlite"
LAST_DESIGNS_DIR = PROJECTS_DIR / "last_designs"
REPORTS_DIR = PROJECTS_DIR / "reports"


def _migrate_legacy_data():
    """Bring over data written by versions that kept it in the install folder and in
    ~/Documents/Osdag. Copies only; runs until user_data.sqlite exists in PROJECTS_DIR."""
    if USER_DATABASE.exists():
        return

    old_workdir = Path.home() / "Documents" / "Osdag"
    migrate_once(old_workdir / "ResourceFiles" / "last_designs", LAST_DESIGNS_DIR)

    if migrate_once(old_workdir / "osdag_gui" / "data" / "reports", REPORTS_DIR):
        # Each saved report.tex holds the absolute path of the image folder it was made with
        old_images = (old_workdir / "ResourceFiles" / "images").as_posix() + "/"
        new_images = IMAGES_DIR.as_posix() + "/"
        for tex in REPORTS_DIR.glob("file_*/report.tex"):
            try:
                text = tex.read_text(encoding="utf-8")
                if old_images in text:
                    tex.write_text(text.replace(old_images, new_images), encoding="utf-8")
            except (OSError, UnicodeError) as e:
                print(f"[WARNING] Could not update image paths in {tex}: {e}")

    # Last, because its presence marks the migration as done
    migrate_once(files("osdag_gui.data.database") / "user_data.sqlite", USER_DATABASE)


_migrate_legacy_data()

for _folder in (LAST_DESIGNS_DIR, REPORTS_DIR):
    _folder.mkdir(parents=True, exist_ok=True)
