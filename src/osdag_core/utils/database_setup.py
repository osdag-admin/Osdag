"""Builds and locates Intg_osdag.sqlite in the per-user folder.

Importing this module makes sure the database exists and matches the bundled
Intg_osdag.sql, so every entry point (GUI, CLI, plain `import osdag_core...`) gets a
ready database before its first query. Get PATH_TO_DATABASE from here, nowhere else.
"""
import os
import sqlite3
import zlib
from contextlib import closing
from importlib.resources import files

from .user_paths import DATABASE_DIR

PATH_TO_DATABASE = DATABASE_DIR / "Intg_osdag.sqlite"

_BUNDLED = files("osdag_core.data.ResourceFiles.Database")

# Tables the application lets the user add rows to -> the column that identifies a row.
# Rows whose key is not in the bundled .sql are the user's own and survive a rebuild.
_USER_TABLES = {
    "Material": "Grade",
    "Columns": "Designation",
    "Beams": "Designation",
    "Angles": "Designation",
    "Channels": "Designation",
    "RHS": "Designation",
    "SHS": "Designation",
    "CHS": "Designation",
}


def _carry_over_user_rows(conn, previous_db):
    """Copy rows the user added to previous_db into the freshly built database on conn."""
    conn.execute("ATTACH DATABASE ? AS previous", (str(previous_db),))
    try:
        for table, key in _USER_TABLES.items():
            try:
                new_cols = [row[1] for row in conn.execute(f'PRAGMA main.table_info("{table}")')]
                old_cols = {row[1] for row in conn.execute(f'PRAGMA previous.table_info("{table}")')}
                # "Id" is the auto-assigned primary key: let the new database number the rows
                cols = [c for c in new_cols if c in old_cols and c.lower() != "id"]
                if key not in cols:
                    continue  # table missing or reshaped: nothing we can safely copy
                col_sql = ", ".join(f'"{c}"' for c in cols)
                conn.execute(
                    f'INSERT INTO main."{table}" ({col_sql}) '
                    f'SELECT {col_sql} FROM previous."{table}" '
                    f'WHERE "{key}" NOT IN '
                    f'(SELECT "{key}" FROM main."{table}" WHERE "{key}" IS NOT NULL)'
                )
            except sqlite3.Error as e:
                print(f"[WARNING] Could not carry over user rows of table {table}: {e}")
        conn.commit()
    finally:
        conn.execute("DETACH DATABASE previous")


def ensure_database():
    """Create Intg_osdag.sqlite, or rebuild it when the bundled Intg_osdag.sql has changed.

    The checksum of the .sql is kept in the database itself (PRAGMA user_version), so a
    first launch, an update and a reinstall are all detected without comparing file dates.
    """
    try:
        sql = _BUNDLED.joinpath("Intg_osdag.sql").read_text(encoding="utf-8")
        version = (zlib.crc32(sql.encode("utf-8")) & 0x7FFFFFFF) or 1  # user_version: signed 32-bit

        previous = None
        if PATH_TO_DATABASE.exists():
            try:
                with closing(sqlite3.connect(PATH_TO_DATABASE)) as conn:
                    if conn.execute("PRAGMA user_version").fetchone()[0] == version:
                        return
                previous = PATH_TO_DATABASE
            except sqlite3.Error:
                pass  # unreadable file: rebuild from scratch
        else:
            # Before the per-user folder existed the database was built next to the .sql,
            # inside the install folder. Read the user's rows from it once.
            legacy = _BUNDLED.joinpath("Intg_osdag.sqlite")
            if legacy.is_file() and legacy.stat().st_size:
                previous = legacy

        # Build beside the target, then swap in: a failed build never leaves a broken database
        tmp = PATH_TO_DATABASE.with_name(f"Intg_osdag.{os.getpid()}.tmp")
        try:
            with closing(sqlite3.connect(tmp)) as conn:
                conn.executescript(sql)
                if previous is not None:
                    _carry_over_user_rows(conn, previous)
                conn.execute(f"PRAGMA user_version = {version}")
                conn.commit()
            os.replace(tmp, PATH_TO_DATABASE)
        finally:
            tmp.unlink(missing_ok=True)
        print(f"[INFO] Intg_osdag sqlite database built at {PATH_TO_DATABASE}")
    except Exception as e:
        print(f"[ERROR] Database setup failed ({PATH_TO_DATABASE}): {e}")


ensure_database()
