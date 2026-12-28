"""Automated Wine 10 + GE-Proton loader, release verifier, and PR #60 live-control IPC tests."""
import mmap
import os
import shutil
import struct
import subprocess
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
from unhobblex_linux import release  # noqa: E402

LOADER_DLL = os.path.join(REPO_ROOT, "artifacts", "PhysXLoader.dll")
HARNESS_DIR = os.path.join(REPO_ROOT, "artifacts", "harness")
STUB_CORE = os.path.join(HARNESS_DIR, "PhysXCore.dll")
TEST_HOST = os.path.join(HARNESS_DIR, "test_loader.exe")

WINE10_BIN = shutil.which("wine")
WINE10_PREFIX = "/workspace/unhobblex-linux/scratch/wineprefix"
GE_PROTON_WINE = "/workspace/unhobblex-linux/runtime/GE-Proton11-20-x86_64/files/bin/wine"
GE_PROTON_PREFIX = "/workspace/unhobblex-linux/runtime/ge-proton-pfx"
OFFICIAL_ZIP = "/workspace/unhobblex-linux/scratch/UnhobbleX-0.0.2-windows.zip"


def _run_loader_test(wine_bin, prefix_dir):
    with tempfile.TemporaryDirectory(prefix="ux-wine-test-") as tmp:
        shutil.copyfile(LOADER_DLL, os.path.join(tmp, "PhysXLoader.dll"))
        shutil.copyfile(STUB_CORE, os.path.join(tmp, "PhysXCore.dll"))
        shutil.copyfile(TEST_HOST, os.path.join(tmp, "test_loader.exe"))
        with open(os.path.join(tmp, "physx_par.txt"), "w", encoding="ascii") as f:
            f.write("4\n")
        env = os.environ.copy()
        env["WINEPREFIX"] = prefix_dir
        env["WINEDEBUG"] = "-all"
        # Exercise PR #60 fallback when XDG_RUNTIME_DIR and PXPAR_LIVE_DIR are unset
        env.pop("XDG_RUNTIME_DIR", None)
        env.pop("PXPAR_LIVE_DIR", None)
        os.makedirs(prefix_dir, exist_ok=True)
        proc = subprocess.run(
            [wine_bin, "test_loader.exe"],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        log_path = os.path.join(tmp, "physx_loader.log")
        log_text = ""
        if os.path.isfile(log_path):
            with open(log_path, "r", encoding="latin-1") as lf:
                log_text = lf.read()
        return proc, log_text


class WineLoaderTests(unittest.TestCase):
    @unittest.skipUnless(
        WINE10_BIN and os.path.isfile(LOADER_DLL) and os.path.isfile(TEST_HOST),
        "Wine 10 or built loader/harness not available",
    )
    def test_loader_under_wine10(self):
        proc, log_text = _run_loader_test(WINE10_BIN, WINE10_PREFIX)
        self.assertEqual(proc.returncode, 0, f"Wine 10 failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("LOAD_OK=1", proc.stdout)
        self.assertIn("EXPORTS_VERIFIED=18/18", proc.stdout)
        self.assertIn("[stub PhysXCore.dll] NpCreatePhysicsSDK(ver=0x02080300)", proc.stdout)
        self.assertIn("ERR=0", proc.stdout)
        self.assertIn("RELEASE_OK=1", proc.stdout)
        self.assertIn("FREE_OK=1", proc.stdout)
        self.assertIn("physx_loader attach", log_text)
        self.assertIn("PhysXCore.dll (local)", log_text)
        self.assertIn("PhysX processor: CPU", log_text)
        self.assertIn("physx_loader detach", log_text)

    @unittest.skipUnless(
        os.path.isfile(GE_PROTON_WINE) and os.path.isfile(LOADER_DLL) and os.path.isfile(TEST_HOST),
        "GE-Proton11-20 wine binary or built loader/harness not available",
    )
    def test_loader_under_ge_proton(self):
        proc, log_text = _run_loader_test(GE_PROTON_WINE, GE_PROTON_PREFIX)
        self.assertEqual(proc.returncode, 0, f"GE-Proton failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("RUNTIME_WINE=11.", proc.stdout)
        self.assertIn("LOAD_OK=1", proc.stdout)
        self.assertIn("EXPORTS_VERIFIED=18/18", proc.stdout)
        self.assertIn("[stub PhysXCore.dll] NpCreatePhysicsSDK(ver=0x02080300)", proc.stdout)
        self.assertIn("ERR=0", proc.stdout)
        self.assertIn("RELEASE_OK=1", proc.stdout)
        self.assertIn("FREE_OK=1", proc.stdout)
        self.assertIn("physx_loader attach", log_text)
        self.assertIn("PhysXCore.dll (local)", log_text)
        self.assertIn("physx_loader detach", log_text)


class LiveControlIPCTests(unittest.TestCase):
    def test_pr60_runtime_dir_fallback_and_ipc_roundtrip(self):
        """Verify PR #60's /run/user/<uid> fallback when XDG_RUNTIME_DIR is unset and full .shm IPC."""
        uid_dir = f"/run/user/{os.getuid()}"
        if not os.path.isdir(uid_dir):
            self.skipTest(f"{uid_dir} does not exist on this host")

        pid = os.getpid()
        hi, lo = 0x1234ABCD, 0x5678EF90
        session = f"{pid}-{hi:08x}{lo:08x}"
        shm_path = os.path.join(uid_dir, f"{ul.PREFIX}{session}.shm")

        stop = threading.Event()
        state = {"mode": 1, "threads": 4, "frames": 120, "calls": 500, "echoed": 0, "result": 0}

        fd = os.open(shm_path, os.O_CREAT | os.O_TRUNC | os.O_RDWR, 0o600)
        os.ftruncate(fd, ul.WIRE.size)
        mm = mmap.mmap(fd, ul.WIRE.size, access=mmap.ACCESS_WRITE)

        def pump():
            seq = 0
            while not stop.is_set():
                pending = struct.unpack_from("<I", mm, ul.WIRE.size - 4)[0]
                if pending:
                    req_mode = (pending >> 8) & 0xFF
                    req_threads = pending & 0xFF
                    if req_mode:
                        state["mode"] = req_mode - 1
                    if req_threads:
                        state["threads"] = req_threads
                    state["echoed"] = pending
                    state["result"] = 0
                    struct.pack_into("<I", mm, ul.WIRE.size - 4, 0)
                state["frames"] += 6
                state["calls"] += 25
                seq += 2
                # Write odd seq (updating), payload, then even seq (stable)
                struct.pack_into("<I", mm, 0, seq - 1)
                ul.WIRE.pack_into(
                    mm, 0,
                    seq, 0x564C5855, 1, ul.WIRE.size, pid, hi, lo,
                    4,          # GAME_MIRRORS
                    1,          # hook active
                    0x100,      # CPU processor
                    0,          # not locked
                    state["mode"],
                    3,          # highest mode = max
                    state["threads"],
                    16,         # thread limit
                    state["frames"],
                    state["calls"],
                    state["echoed"],
                    state["result"],
                    0,          # pending cleared
                )
                time.sleep(0.03)

        worker = threading.Thread(target=pump, daemon=True)
        worker.start()

        old_xdg = os.environ.pop("XDG_RUNTIME_DIR", None)
        old_px = os.environ.pop("PXPAR_LIVE_DIR", None)
        try:
            time.sleep(0.1)
            found = list(ul.sessions())
            sessions_by_id = {s["session"]: s for s in found}
            self.assertIn(session, sessions_by_id)
            self.assertEqual(sessions_by_id[session]["game"], 4)
            self.assertEqual(sessions_by_id[session]["mode"], "exact")
            self.assertEqual(sessions_by_id[session]["threads"], 4)

            updated = ul.configure(session, mode="plus", threads=6)
            self.assertEqual(updated["mode"], "plus")
            self.assertEqual(updated["threads"], 6)

            st = ul.status(session)
            self.assertEqual(st["mode"], "plus")
            self.assertEqual(st["threads"], 6)
        finally:
            stop.set()
            worker.join(timeout=2)
            mm.close()
            os.close(fd)
            if os.path.exists(shm_path):
                os.remove(shm_path)
            if old_xdg is not None:
                os.environ["XDG_RUNTIME_DIR"] = old_xdg
            if old_px is not None:
                os.environ["PXPAR_LIVE_DIR"] = old_px


class OfficialReleaseVerificationTests(unittest.TestCase):
    @unittest.skipUnless(os.path.isfile(OFFICIAL_ZIP), "Local v0.0.2 official zip not present")
    def test_extract_and_verify_official_v002_dll(self):
        with tempfile.TemporaryDirectory(prefix="ux-rel-") as tmp:
            dest = os.path.join(tmp, "PhysXLoader.dll")
            out = release.extract_official_dll(OFFICIAL_ZIP, dest_path=dest, verify=True)
            self.assertEqual(out, dest)
            self.assertEqual(release.sha256_file(dest), release.OFFICIAL_DLL_SHA256)

    def test_verify_sha256_rejects_mismatch(self):
        with tempfile.TemporaryDirectory(prefix="ux-rel-bad-") as tmp:
            bad = os.path.join(tmp, "bad.bin")
            with open(bad, "wb") as f:
                f.write(b"corrupted")
            with self.assertRaises(ValueError):
                release.verify_sha256(bad, release.OFFICIAL_DLL_SHA256)


if __name__ == "__main__":
    unittest.main()
