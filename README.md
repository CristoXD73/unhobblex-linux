# UnhobbleX-Linux

A standalone, MIT-licensed Linux, SteamOS, and Proton compatibility distribution of [UnhobbleX](https://github.com/villevu/UnhobbleX) — enabling multithreaded CPU execution of legacy NVIDIA PhysX effects on AMD/Intel GPUs (Steam Deck, Steam Machine, and desktop Linux) without requiring an NVIDIA GPU or a Windows installer.

## What's Included

1. **Proton-Patched Loader (`loader/` + `scripts/build-loader-linux.sh`)**
   - Built on upstream `villevu/UnhobbleX` v0.0.2 (`7a83837`).
   - Includes **PR #53** (DXVK `Present` prologue & vtable hooking so the FPS counter and overlay work under DXVK).
   - Includes **PR #60** (Wine/Proton `/run/user/<uid>` fallback in `loader/par_live.c` and Steam Proton container discovery in `tools/unhobblex_live.py` — no manual `PXPAR_LIVE_DIR` required).
   - Includes a minimal 2-line register-clash fix (`k1`/`k2` → `kk1`/`kk2` in `loader/par_273_dyn.c`) for reproducible Linux cross-compilation with `clang-cl` + `lld-link` + `llvm-rc` + `xwin`.
2. **Native Linux Installer, CLI, and Live Control (`unhobblex_linux/`, `bin/unhobblex-linux`, `tools/unhobblex_live.py`)**
   - Incorporates **PR #61**'s Steam, Proton, Heroic, and Lutris discovery, Mirror's Edge extras, and Windows-compatible backups/rollback.
   - Supports both the Linux cross-compiled `artifacts/PhysXLoader.dll` and the official upstream v0.0.2 MSVC release DLL (with SHA-256 verification via `--fetch-official`).
3. **SteamOS Decky Loader Plugin (`decky-plugin/`)**
   - Quick Access Menu UI (`@decky/ui` / `@decky/api`) and Python backend (`main.py`) delegating directly to `unhobblex_linux` with zero duplicated logic.
   - Per-game enable/disable toggle, startup mode selector (`Original` / `UnhobbleX` / `UnhobbleX+`), CPU thread slider (1–32), live-session monitor & controls, and one-click rollback.
4. **Automated Wine 10 + GE-Proton Test Suite (`tests/`)**
   - 32-bit stub `PhysXCore.dll` + `test_loader.exe` host verifying all 18 exports, SDK creation/delegation, log output, and clean detach under both Wine 10 and GE-Proton11-20.
   - End-to-end Mirror's Edge (Steam AppID `17410`) CLI install & byte-exact rollback tests, PR #60 live-control `.shm` IPC tests, and Decky backend async tests.

---

## Quick Start (SteamOS / Linux)

### 1. Get `PhysXLoader.dll`

Choose either:
- **Linux cross-build (includes PR #53 + PR #60):**
  ```bash
  XWIN_SDK_DIR=/path/to/xwin-sdk ./scripts/build-loader-linux.sh
  # Outputs: artifacts/PhysXLoader.dll
  ```
- **Official upstream v0.0.2 MSVC release (SHA-256 verified):**
  ```bash
  ./bin/unhobblex-linux --fetch-official
  ```

### 2. CLI Usage

```bash
# Detect installed Steam / Proton / Heroic / Lutris PhysX games
./bin/unhobblex-linux --list

# Preview what will change for Mirror's Edge (AppID 17410)
./bin/unhobblex-linux --plan 17410

# Install UnhobbleX for Mirror's Edge (automatic backups & rollback manifest)
./bin/unhobblex-linux --install 17410

# Enable PhysX effects in TdEngine.ini (saves TdEngine.ini.unhobblex.bak)
./bin/unhobblex-linux --effects 17410

# Set startup CPU thread count (or 'off' for stock single-threaded PhysX)
./bin/unhobblex-linux --threads 17410 6

# Configure the in-game DXVK overlay (simple | full | off)
./bin/unhobblex-linux --overlay 17410 simple

# Complete rollback (add --restore-settings to also restore .unhobblex.bak)
./bin/unhobblex-linux --remove 17410 --restore-settings
```

You can also install the Python package locally:
```bash
pip install --no-build-isolation -e .
unhobblex-linux --list
```

### 3. Live Control While a Game Is Running

```bash
# Discover running Proton/Wine sessions (auto-discovers Steam runtime containers)
python3 tools/unhobblex_live.py list

# Switch mode and thread count live without restarting the game
python3 tools/unhobblex_live.py set <session-id> --mode plus --threads 6

# Or stream live FPS & parallel physics call counts
./bin/unhobblex-linux --live
```

---

## SteamOS Decky Loader Plugin

The Decky plugin lives in `decky-plugin/`:
- `plugin.json` — Decky manifest (`UnhobbleX-Linux`)
- `main.py` — Async Python backend calling `unhobblex_linux` directly
- `src/index.tsx` — Quick Access Menu React/TypeScript frontend

To build the frontend bundle on a machine with Node.js:
```bash
cd decky-plugin
npm install
npm run build
```
Then copy `decky-plugin/` (along with `unhobblex_linux/` and `tools/unhobblex_live.py` in `py_modules/`) into `~/homebrew/plugins/UnhobbleX-Linux/` on SteamOS.

---

## Building the Loader from Source on Linux

Requirements: `clang-cl` (LLVM 19+), `lld-link`, `llvm-rc`, and Microsoft CRT/SDK headers & x86 libs obtained via [`xwin`](https://github.com/Jake-Shadle/xwin):

```bash
xwin --accept-license --arch x86 splat --output ./xwin-sdk
XWIN_SDK_DIR=./xwin-sdk ./scripts/build-loader-linux.sh
```

> **Parity note:** Upstream has not yet audited `clang-cl` builds for bit-identical physics parity across every game. Use `--loader` or `--fetch-official` if you want to compare against the official MSVC v0.0.2 DLL.

---

## Running the Automated Test Suite

```bash
# Build the 32-bit stub PhysXCore.dll + test_loader.exe (requires i686-w64-mingw32-gcc)
./tests/harness/build_harness.sh

# Run all 24 tests (discovery, Wine 10, GE-Proton, live IPC, Mirror's Edge E2E, Decky backend)
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

---

## Attribution & License

MIT License — see `LICENSE` and `NOTICE`.
Built on [villevu/UnhobbleX](https://github.com/villevu/UnhobbleX) (v0.0.2, MIT) and upstream Linux/Proton PRs #53, #60, and #61 by `darknetcs`.
