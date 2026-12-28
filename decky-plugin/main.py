"""SteamOS Decky Loader Python backend for UnhobbleX-Linux.

Delegates all Steam/Proton discovery, install/rollback, and live-control IPC
directly to the shared unhobblex_linux package and tools/unhobblex_live.py
so there is zero duplicated logic between the CLI and the Decky UI.
"""
import os
import sys

_PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_PLUGIN_DIR)
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "tools"), os.path.join(_PLUGIN_DIR, "py_modules")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from unhobblex_linux import installer as ins  # noqa: E402
from unhobblex_linux import livemon as lm  # noqa: E402
from unhobblex_linux import paths  # noqa: E402
import unhobblex_live as ul  # noqa: E402

MODE_ALIASES = {
    "original": "off",
    "off": "off",
    "unhobblex": "exact",
    "exact": "exact",
    "unhobblex+": "plus",
    "plus": "plus",
    "enhanced": "plus",
    "max": "max",
}


def _game_id(g):
    return g.dir or str(g.d.app_id)


def _read_overlay(g):
    if not g.dir:
        return "off"
    p = os.path.join(g.dir, ins.OVERLAY_FILE)
    if not os.path.isfile(p):
        return "off"
    try:
        with open(p, "r", encoding="ascii") as f:
            val = f.read().strip().lower()
            return val if val in ("simple", "full") else "simple"
    except OSError:
        return "off"


def _read_startup_mode(g):
    if g.state == ins.ORIGINAL or not g.start_enabled:
        return "off"
    if g.dir and os.path.isfile(os.path.join(g.dir, "par_enhanced.txt")):
        return "plus"
    return "exact"


def _serialize_game(g):
    return {
        "id": _game_id(g),
        "app_id": g.d.app_id,
        "name": g.d.name,
        "title": ins.title(g),
        "exe": g.d.exe,
        "dir": g.dir,
        "prefix": g.prefix.root if g.prefix else None,
        "store": g.store or "other",
        "installed": g.state != ins.ORIGINAL,
        "state": g.state,
        "start_enabled": bool(g.start_enabled),
        "start_threads": int(g.start_threads),
        "startup_mode": _read_startup_mode(g),
        "effects": g.effects,
        "core_ok": bool(g.core_ok),
        "core_text": g.core_text,
        "running": bool(g.running),
        "added": bool(g.added),
        "has_backup": bool(g.has_backup),
        "setup_incomplete": bool(g.setup_incomplete),
        "overlay": _read_overlay(g),
    }


def _resolve_game(game_id):
    key = str(game_id)
    if os.path.isdir(key):
        g = ins.identify(os.path.abspath(key))
        if g is not None:
            return g
    for g in ins.find_games():
        if not g.dir:
            continue
        if key in (g.dir, str(g.d.app_id), g.d.exe) or key.lower() == g.d.name.lower():
            return g
    raise ValueError(f"Game not found: {game_id}")


class Plugin:
    async def _main(self):
        pass

    async def _unload(self):
        pass

    async def list_games(self):
        games = [g for g in ins.find_games() if g.dir is not None]
        return {
            "ok": True,
            "loader_path": paths.loader_path(),
            "loader_ready": ins.our_loader() is not None,
            "games": [_serialize_game(g) for g in games],
        }

    async def install_game(
        self,
        game_id,
        allow_basic_me=False,
        overlay="simple",
        enable_effects=False,
    ):
        g = _resolve_game(game_id)
        ins.install(g, allow_basic_me=bool(allow_basic_me), overlay=overlay)
        if enable_effects and ins.reads_effects(g.d):
            try:
                ins.turn_on_physx_effects(g)
            except Exception:
                pass
            ins.inspect(g)
        return {"ok": True, "game": _serialize_game(g)}

    async def remove_game(self, game_id, force=False, restore_settings=False):
        g = _resolve_game(game_id)
        ins.remove(g, without_original=bool(force), restore_settings=bool(restore_settings))
        return {"ok": True, "game": _serialize_game(g)}

    async def set_threads(self, game_id, threads, enabled=True):
        g = _resolve_game(game_id)
        count = int(threads)
        if count < 1 or count > 32:
            raise ValueError("Thread count must be between 1 and 32.")
        ins.save_startup(g, bool(enabled), count)
        ins.inspect(g)
        return {"ok": True, "game": _serialize_game(g)}

    async def set_mode(self, game_id, mode):
        norm = MODE_ALIASES.get(str(mode).strip().lower())
        if norm is None:
            raise ValueError(f"Unsupported mode: {mode}")
        g = _resolve_game(game_id)
        enh_path = os.path.join(g.dir, "par_enhanced.txt")
        if norm == "off":
            ins.save_startup(g, False, g.start_threads)
            if os.path.isfile(enh_path):
                os.remove(enh_path)
        else:
            threads = max(2, int(g.start_threads) or ins.default_threads(g.d))
            ins.save_startup(g, True, threads)
            if norm in ("plus", "max"):
                with open(enh_path, "wb"):
                    pass
            elif os.path.isfile(enh_path):
                os.remove(enh_path)
        ins.inspect(g)
        return {"ok": True, "mode": norm, "game": _serialize_game(g)}

    async def get_live_status(self):
        active = []
        try:
            for s in ul.sessions():
                item = dict(s)
                item["game_name"] = lm.GAME_NAMES.get(s.get("game"), "PhysX game")
                item["modes"] = list(s.get("modes", ()))
                active.append(item)
        except Exception as ex:
            return {"ok": False, "error": str(ex), "sessions": []}
        return {"ok": True, "sessions": active}

    async def set_live_control(self, session, mode=None, threads=None):
        norm_mode = None
        if mode is not None:
            norm_mode = MODE_ALIASES.get(str(mode).strip().lower())
            if norm_mode is None:
                raise ValueError(f"Unsupported live mode: {mode}")
        t_val = int(threads) if threads is not None else None
        updated = ul.configure(session, mode=norm_mode, threads=t_val)
        result = dict(updated)
        result["game_name"] = lm.GAME_NAMES.get(updated.get("game"), "PhysX game")
        result["modes"] = list(updated.get("modes", ()))
        return {"ok": True, "session": result}
