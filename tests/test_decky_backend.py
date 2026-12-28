"""Unit & integration tests for the SteamOS Decky Loader Python backend (decky-plugin/main.py)."""
import importlib.util
import mmap
import os
import struct
import sys
import tempfile
import threading
import time
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import unhobblex_live as ul  # noqa: E402
from unhobblex_linux import paths  # noqa: E402

LOADER_DLL = os.path.join(REPO_ROOT, "artifacts", "PhysXLoader.dll")


def _load_decky_plugin():
    spec = importlib.util.spec_from_file_location(
        "decky_unhobblex_main",
        os.path.join(REPO_ROOT, "decky-plugin", "main.py"),
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Plugin()


class DeckyBackendTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(os.path.isfile(LOADER_DLL), "artifacts/PhysXLoader.dll not built")
    async def test_decky_game_lifecycle_and_live_control(self):
        plugin = _load_decky_plugin()

        with tempfile.TemporaryDirectory(prefix="ux-decky-") as root:
            home = os.path.join(root, "home")
            steam_root = os.path.join(home, ".local", "share", "Steam")
            steamapps = os.path.join(steam_root, "steamapps")
            binaries = os.path.join(steamapps, "common", "mirrors edge", "Binaries")
            ini_dir = os.path.join(
                steamapps, "compatdata", "17410", "pfx", "drive_c",
                "users", "steamuser", "Documents", "EA Games",
                "Mirror's Edge", "TdGame", "Config",
            )
            os.makedirs(binaries, exist_ok=True)
            os.makedirs(ini_dir, exist_ok=True)

            with open(os.path.join(steamapps, "libraryfolders.vdf"), "w", encoding="utf-8") as f:
                f.write('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % steam_root)
            with open(os.path.join(steamapps, "appmanifest_17410.acf"), "w", encoding="utf-8") as f:
                f.write(
                    '"AppState"\n{\n'
                    '\t"appid"\t\t"17410"\n'
                    "\t\"name\"\t\t\"Mirror's Edge\"\n"
                    '\t"installdir"\t\t"mirrors edge"\n'
                    '}\n'
                )
            with open(os.path.join(binaries, "MirrorsEdge.exe"), "wb") as f:
                f.write(b"MZ" + b"\x00" * 64)
            with open(os.path.join(binaries, "PhysXCore.dll"), "wb") as f:
                f.write(b"MZ" + b"CORE" + b"\x00" * 60)

            orig_ini = b"[SystemSettings]\r\nPhysXEnhanced=False\r\n"
            ini_path = os.path.join(ini_dir, "TdEngine.ini")
            with open(ini_path, "wb") as f:
                f.write(orig_ini)

            old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "UNHOBBLEX_LOADER")}
            os.environ["HOME"] = home
            os.environ["XDG_DATA_HOME"] = os.path.join(home, ".local", "share")
            os.environ["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
            os.environ["UNHOBBLEX_LOADER"] = LOADER_DLL
            paths.reset_files_root()

            try:
                # 1. list_games
                listed = await plugin.list_games()
                self.assertTrue(listed["ok"])
                self.assertTrue(listed["loader_ready"])
                self.assertEqual(len(listed["games"]), 1)
                me = listed["games"][0]
                self.assertEqual(me["app_id"], 17410)
                self.assertFalse(me["installed"])

                # 2. install_game
                inst = await plugin.install_game("17410", allow_basic_me=True, overlay="simple", enable_effects=True)
                self.assertTrue(inst["ok"])
                self.assertTrue(inst["game"]["installed"])
                self.assertEqual(inst["game"]["effects"], 1)
                self.assertEqual(inst["game"]["overlay"], "simple")

                # 3. set_threads
                th = await plugin.set_threads("17410", 8, enabled=True)
                self.assertEqual(th["game"]["start_threads"], 8)
                self.assertTrue(th["game"]["start_enabled"])

                # 4. set_mode (plus -> off)
                m_plus = await plugin.set_mode("17410", "plus")
                self.assertEqual(m_plus["mode"], "plus")
                self.assertEqual(m_plus["game"]["startup_mode"], "plus")
                self.assertTrue(os.path.isfile(os.path.join(binaries, "par_enhanced.txt")))

                m_off = await plugin.set_mode("17410", "off")
                self.assertFalse(m_off["game"]["start_enabled"])
                self.assertFalse(os.path.isfile(os.path.join(binaries, "par_enhanced.txt")))

                # 5. remove_game with full rollback
                rem = await plugin.remove_game("17410", force=False, restore_settings=True)
                self.assertFalse(rem["game"]["installed"])
                self.assertEqual(sorted(os.listdir(binaries)), ["MirrorsEdge.exe", "PhysXCore.dll"])
                with open(ini_path, "rb") as f:
                    self.assertEqual(f.read(), orig_ini)
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                paths.reset_files_root()

    async def test_decky_live_status_and_control(self):
        uid_dir = f"/run/user/{os.getuid()}"
        if not os.path.isdir(uid_dir):
            self.skipTest(f"{uid_dir} not available")

        plugin = _load_decky_plugin()
        pid = os.getpid()
        hi, lo = 0xDEADBEEF, 0xCAFEBABE
        session = f"{pid}-{hi:08x}{lo:08x}"
        shm_path = os.path.join(uid_dir, f"{ul.PREFIX}{session}.shm")

        stop = threading.Event()
        st = {"mode": 1, "threads": 4, "echoed": 0}
        fd = os.open(shm_path, os.O_CREAT | os.O_TRUNC | os.O_RDWR, 0o600)
        os.ftruncate(fd, ul.WIRE.size)
        mm = mmap.mmap(fd, ul.WIRE.size, access=mmap.ACCESS_WRITE)

        def pump():
            seq = 0
            while not stop.is_set():
                pending = struct.unpack_from("<I", mm, ul.WIRE.size - 4)[0]
                if pending:
                    if (pending >> 8) & 0xFF:
                        st["mode"] = ((pending >> 8) & 0xFF) - 1
                    if pending & 0xFF:
                        st["threads"] = pending & 0xFF
                    st["echoed"] = pending
                    struct.pack_into("<I", mm, ul.WIRE.size - 4, 0)
                seq += 2
                struct.pack_into("<I", mm, 0, seq - 1)
                ul.WIRE.pack_into(
                    mm, 0,
                    seq, 0x564C5855, 1, ul.WIRE.size, pid, hi, lo,
                    4, 1, 0x100, 0, st["mode"], 3, st["threads"], 16,
                    240, 1000, st["echoed"], 0, 0,
                )
                time.sleep(0.03)

        t = threading.Thread(target=pump, daemon=True)
        t.start()
        old_xdg = os.environ.pop("XDG_RUNTIME_DIR", None)
        old_px = os.environ.pop("PXPAR_LIVE_DIR", None)
        try:
            time.sleep(0.1)
            live = await plugin.get_live_status()
            self.assertTrue(live["ok"])
            by_id = {s["session"]: s for s in live["sessions"]}
            self.assertIn(session, by_id)
            self.assertEqual(by_id[session]["game_name"], "Mirror's Edge")

            upd = await plugin.set_live_control(session, mode="UnhobbleX+", threads=8)
            self.assertTrue(upd["ok"])
            self.assertEqual(upd["session"]["mode"], "plus")
            self.assertEqual(upd["session"]["threads"], 8)
        finally:
            stop.set()
            t.join(timeout=2)
            mm.close()
            os.close(fd)
            if os.path.exists(shm_path):
                os.remove(shm_path)
            if old_xdg is not None:
                os.environ["XDG_RUNTIME_DIR"] = old_xdg
            if old_px is not None:
                os.environ["PXPAR_LIVE_DIR"] = old_px


if __name__ == "__main__":
    unittest.main()
