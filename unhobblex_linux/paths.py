"""Where things are on Linux: case-insensitive lookup of Windows-style paths, UnhobbleX's own data folder, and the files that come with it."""
import os


def home():
    return os.environ.get("HOME") or os.path.expanduser("~")


def _child(directory, name):
    exact = os.path.join(directory, name)
    if os.path.lexists(exact):
        return exact
    try:
        low = name.lower()
        with os.scandir(directory) as it:
            for e in it:
                if e.name.lower() == low:
                    return e.path
    except OSError:
        pass
    return exact


def ci_join(root, *parts):
    """Joins Windows-style relative parts (either separator, '..' allowed) onto root, matching each name case-insensitively when the exact
    name is missing: game folders come from Windows, where "Binaries\\Win32" may be "binaries/win32" on disk.  Names that don't exist keep
    the case given, so the result also works for a file about to be created."""
    path = root.rstrip("/") or "/"
    for part in parts:
        for raw in (part or "").replace("\\", "/").split("/"):
            if raw in ("", "."):
                continue
            if raw == "..":
                path = os.path.dirname(path) or "/"
                continue
            path = _child(path, raw)
    return path


def data_root():
    """UnhobbleX's own settings (keyboard shortcuts, the custom game folder list): $UNHOBBLEX_DATA, else $XDG_DATA_HOME/UnhobbleX."""
    v = os.environ.get("UNHOBBLEX_DATA")
    if v and os.path.isabs(v):
        return os.path.abspath(v)
    xdg = os.environ.get("XDG_DATA_HOME")
    base = xdg if xdg and os.path.isabs(xdg) else os.path.join(home(), ".local", "share")
    return os.path.join(base, "UnhobbleX")


def data_in(*parts):
    return os.path.join(data_root(), *parts)


APP_FILES = "UnhobbleX-files"
_files_root = None
_files_searched = False
_loader_override = None


def reset_files_root():
    global _files_root, _files_searched, _loader_override
    _files_root = None
    _files_searched = False
    _loader_override = None


def set_loader_override(path):
    global _loader_override
    _loader_override = os.path.abspath(path) if path else None


def files_root():
    """The files that come with the program: the Windows PhysX loader the games load.  $UNHOBBLEX_FILES, an UnhobbleX-files folder next to
    the program (the release layout), or the source checkout the program runs from (its loader/ or artifacts/ folder)."""
    global _files_root, _files_searched
    if _files_searched:
        return _files_root
    _files_searched = True

    def holds(folder):
        return (
            os.path.isfile(os.path.join(folder, "loader", "PhysXLoader.dll"))
            or os.path.isfile(os.path.join(folder, "artifacts", "PhysXLoader.dll"))
        )

    v = os.environ.get("UNHOBBLEX_FILES")
    if v and (holds(v) or os.path.isfile(os.path.join(v, "PhysXLoader.dll"))):
        _files_root = os.path.abspath(v)
        return _files_root
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # repo or install root
    for c in (os.path.join(here, APP_FILES), here):
        if holds(c):
            _files_root = c
            return c
    up = here
    for _ in range(4):
        up = os.path.dirname(up)
        if os.path.isfile(os.path.join(up, "loader", "build.bat")) and holds(up):
            _files_root = up
            return up
    return None


def loader_path():
    if _loader_override and os.path.isfile(_loader_override):
        return _loader_override
    env_loader = os.environ.get("UNHOBBLEX_LOADER")
    if env_loader and os.path.isfile(env_loader):
        return os.path.abspath(env_loader)
    r = files_root()
    if r:
        for rel in (
            os.path.join("artifacts", "PhysXLoader.dll"),
            os.path.join("loader", "PhysXLoader.dll"),
            "PhysXLoader.dll",
        ):
            p = os.path.join(r, rel)
            if os.path.isfile(p):
                return p
    cached = data_in("releases", "v0.0.2", "PhysXLoader.dll")
    if os.path.isfile(cached):
        return cached
    return None
