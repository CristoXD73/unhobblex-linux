"""End-to-end CLI lifecycle test for Mirror's Edge (Steam AppID 17410) install & byte-exact rollback."""
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI_BIN = os.path.join(REPO_ROOT, "bin", "unhobblex-linux")
LOADER_DLL = os.path.join(REPO_ROOT, "artifacts", "PhysXLoader.dll")

ORIGINAL_TD_ENGINE_INI = (
    "[Engine.Engine]\r\n"
    "bStaticDecalsEnabled=True\r\n"
    "\r\n"
    "[SystemSettings]\r\n"
    "PhysXEnhanced=False\r\n"
    "ResX=1920\r\n"
    "ResY=1080\r\n"
).encode("latin-1")


class MirrorsEdgeE2ETest(unittest.TestCase):
    @unittest.skipUnless(os.path.isfile(LOADER_DLL), "artifacts/PhysXLoader.dll not built")
    def test_full_cli_lifecycle_and_byte_exact_rollback(self):
        with tempfile.TemporaryDirectory(prefix="ux-me-e2e-") as root:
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

            # libraryfolders.vdf + appmanifest_17410.acf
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

            # Game executable & PhysXCore.dll (Mirror's Edge has no local PhysXLoader.dll originally)
            exe_bytes = b"MZ" + b"\x00" * 126
            core_bytes = b"MZ" + b"CORE" + b"\x00" * 122
            with open(os.path.join(binaries, "MirrorsEdge.exe"), "wb") as f:
                f.write(exe_bytes)
            with open(os.path.join(binaries, "PhysXCore.dll"), "wb") as f:
                f.write(core_bytes)

            ini_path = os.path.join(ini_dir, "TdEngine.ini")
            with open(ini_path, "wb") as f:
                f.write(ORIGINAL_TD_ENGINE_INI)

            env = os.environ.copy()
            env["HOME"] = home
            env["XDG_DATA_HOME"] = os.path.join(home, ".local", "share")
            env["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
            env["UNHOBBLEX_LOADER"] = LOADER_DLL

            def run_cli(*args):
                return subprocess.run(
                    [sys.executable, CLI_BIN, *args],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )

            # 1. --list
            r = run_cli("--list")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Mirror's Edge", r.stdout)
            self.assertIn("effects: off", r.stdout)
            self.assertIn("loader:  original", r.stdout)

            # 2. --plan 17410
            r = run_cli("--plan", "17410")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("PhysXLoader.dll", r.stdout)
            self.assertIn("physx_par.txt", r.stdout)

            # 3. --install 17410 --basic
            r = run_cli("--install", "17410", "--basic")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.isfile(os.path.join(binaries, "PhysXLoader.dll")))
            self.assertTrue(os.path.isfile(os.path.join(binaries, "PhysXLoader.dll.fixphysx-added")))
            self.assertTrue(os.path.isfile(os.path.join(binaries, "par_allow280.txt")))
            self.assertTrue(os.path.isfile(os.path.join(binaries, "physx_par.txt")))
            self.assertTrue(os.path.isfile(os.path.join(binaries, "par_overlay.txt")))
            with open(os.path.join(binaries, "par_overlay.txt"), "r", encoding="ascii") as f:
                self.assertEqual(f.read().strip(), "simple")

            # 4. --effects 17410 -> TdEngine.ini PhysXEnhanced=True + .unhobblex.bak
            r = run_cli("--effects", "17410")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("PhysX effects on", r.stdout)
            bak_path = ini_path + ".unhobblex.bak"
            self.assertTrue(os.path.isfile(bak_path))
            with open(bak_path, "rb") as f:
                self.assertEqual(f.read(), ORIGINAL_TD_ENGINE_INI)
            with open(ini_path, "r", encoding="latin-1") as f:
                self.assertIn("PhysXEnhanced=True", f.read())

            # 5. --threads 17410 6 and --overlay 17410 full
            r = run_cli("--threads", "17410", "6")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(binaries, "physx_par.txt"), "r", encoding="latin-1") as f:
                self.assertTrue(f.read().strip().startswith("6"))

            r = run_cli("--overlay", "17410", "full")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(binaries, "par_overlay.txt"), "r", encoding="ascii") as f:
                self.assertEqual(f.read().strip(), "full")

            # 6. --remove 17410 --restore-settings -> complete, byte-exact rollback!
            r = run_cli("--remove", "17410", "--restore-settings")
            self.assertEqual(r.returncode, 0, r.stderr)

            remaining_files = sorted(os.listdir(binaries))
            self.assertEqual(remaining_files, ["MirrorsEdge.exe", "PhysXCore.dll"])
            with open(os.path.join(binaries, "MirrorsEdge.exe"), "rb") as f:
                self.assertEqual(f.read(), exe_bytes)
            with open(os.path.join(binaries, "PhysXCore.dll"), "rb") as f:
                self.assertEqual(f.read(), core_bytes)

            self.assertFalse(os.path.exists(bak_path))
            with open(ini_path, "rb") as f:
                self.assertEqual(f.read(), ORIGINAL_TD_ENGINE_INI)


if __name__ == "__main__":
    unittest.main()
