"""Backup management.

BACKUPS/ is created at app start (next to the tool). The original weapon
entry is snapshotted once as BACKUPS/LINKDATA-PATCH/{entry}.bin — never
overwritten, so it always holds the pre-modding state.
"""
import os

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_ROOT = os.path.join(TOOL_DIR, "BACKUPS")
PATCH_DIR = os.path.join(BACKUP_ROOT, "LINKDATA-PATCH")


def init_dirs():
    os.makedirs(PATCH_DIR, exist_ok=True)


def backup_path(entry_index):
    return os.path.join(PATCH_DIR, f"{entry_index}.bin")


def ensure_backup(entry_index, data):
    """Write backup only if it does not already exist. Returns True if created."""
    path = backup_path(entry_index)
    if os.path.exists(path):
        return False
    with open(path, "wb") as f:
        f.write(data)
    return True


def load_backup(entry_index):
    path = backup_path(entry_index)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read()
