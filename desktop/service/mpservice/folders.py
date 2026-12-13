"""
The person's folders, as Windows gives them: their Documents (which may be a
OneDrive folder that syncs), their local app data - and where runs go now,
said plainly. Reported only: nothing is moved and the runs root's default is
not changed here.
"""

import os
import sys

from . import core
from .texts import app

# KNOWNFOLDERID values (Windows SDK, KnownFolders.h)
FOLDERID_DOCUMENTS = "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"
FOLDERID_LOCAL_APPDATA = "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}"


def known_folder(folder_id):
    """SHGetKnownFolderPath through ctypes, or None off Windows or where it
    fails - the folder the Windows shell itself gives (a redirected
    Documents included)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    guid = GUID()
    try:
        ole32 = ctypes.windll.ole32
        shell32 = ctypes.windll.shell32
        if ole32.CLSIDFromString(ctypes.c_wchar_p(folder_id), ctypes.byref(guid)) != 0:
            return None
        path = ctypes.c_wchar_p()
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) != 0:
            return None
        try:
            return path.value
        finally:
            ole32.CoTaskMemFree(path)
    except (AttributeError, OSError):
        return None


def _sync_roots():
    roots = []
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(name)
        if value:
            roots.append(os.path.normcase(os.path.abspath(value)))
    return roots


def syncs(path):
    """Whether `path` is inside a OneDrive folder (the OneDrive environment
    variables Windows sets name its roots)."""
    if not path:
        return False
    here = os.path.normcase(os.path.abspath(path))
    return any(here == root or here.startswith(root + os.sep) for root in _sync_roots())


def documents():
    found = known_folder(FOLDERID_DOCUMENTS)
    home = os.path.join(os.path.expanduser("~"), "Documents")
    return {"path": found, "from": "SHGetKnownFolderPath(FOLDERID_Documents)" if found else None,
            "syncs": syncs(found), "home_documents": home,
            "same_as_home": bool(found) and os.path.normcase(found) == os.path.normcase(home)}


def runs_root_note():
    root = core.SETTINGS.get("runs_root") or core.default_runs_root()
    key = ("settings.runs_root_note.syncs" if syncs(root) else
           "settings.runs_root_note.local" if os.path.normcase(root) == os.path.normcase(core.default_runs_root())
           else "settings.runs_root_note")
    return {**app(key, runs_root=root), "runs_root": root, "runs_root_from": core.SETTINGS.get("runs_root_from"),
            "syncs": syncs(root), "exists": os.path.isdir(root)}


def local_data_root():
    """This computer's own data folder for an app: Windows' local app data
    (FOLDERID_LocalAppData, else LOCALAPPDATA), macOS's Application Support,
    elsewhere XDG_DATA_HOME or ~/.local/share."""
    if sys.platform == "win32":
        found = known_folder(FOLDERID_LOCAL_APPDATA) or os.environ.get("LOCALAPPDATA")
        if found:
            return found
        return os.path.join(os.path.expanduser("~"), "AppData", "Local")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    return os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")


def proposal():
    """Kept for callers of the batch before: the default is now applied."""
    path = core.default_runs_root()
    return {"path": path, "syncs": syncs(path), "applied": True}


def legacy_root():
    """The folder runs went to before (~/Documents/Multiphysics/runs), read
    only: whether it exists and how many runs it holds (folders with a
    status.json)."""
    path = core.legacy_runs_root()
    runs = 0
    if os.path.isdir(path):
        for name in os.listdir(path):
            if os.path.isfile(os.path.join(path, name, "status.json")):
                runs += 1
    return {"path": path, "exists": os.path.isdir(path), "runs": runs}
