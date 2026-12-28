# UnhobbleX-Linux — Complete Guide

**Version:** based on UnhobbleX v0.0.2 · **Target:** SteamOS, Steam Deck, Steam Machine, desktop Linux (Proton / Wine) · **License:** MIT

This guide explains what UnhobbleX-Linux is, why it exists, how it works under Proton, and exactly how to install, test, compare, and undo it on a Steam Machine or Steam Deck. It is written for two audiences:

- **Players / SteamOS users:** start at [Section 1](#1-what-unhobblex-linux-is--why-it-matters) for the idea, then jump to [Section 3](#3-step-by-step-installation-on-steamos--steam-machine-mirrors-edge-first) for the install.
- **Developers:** [Section 2](#2-how-it-works-under-the-hood-architecture--proton-mechanics) (architecture) and [Section 6](#6-building-from-source--automated-verification) (building and tests).

> **Status in one sentence:** the loader cross-compiles on Linux, loads under Wine 10 and GE-Proton 11 in an automated harness, and the installer, live control, and rollback all pass 24/24 automated tests — but **real Mirror's Edge gameplay on a Steam Machine / Steam Deck has not been benchmarked yet**. That is the next step, and this guide tells you how to do it and how to undo everything if something goes wrong.

---

## Table of contents

1. [What UnhobbleX-Linux Is & Why It Matters](#1-what-unhobblex-linux-is--why-it-matters)
2. [How It Works Under the Hood (Architecture & Proton Mechanics)](#2-how-it-works-under-the-hood-architecture--proton-mechanics)
3. [Step-by-Step Installation on SteamOS / Steam Machine (Mirror's Edge First)](#3-step-by-step-installation-on-steamos--steam-machine-mirrors-edge-first)
4. [SteamOS Decky Loader Plugin](#4-steamos-decky-loader-plugin-decky-plugin)
5. [Safety, Backups, and Byte-Exact Rollback](#5-safety-backups-and-byte-exact-rollback)
6. [Building from Source & Automated Verification](#6-building-from-source--automated-verification)
7. [Troubleshooting](#7-troubleshooting)
8. [Attribution & License](#8-attribution--license)
9. [Quick Command Reference](#9-quick-command-reference)

---

## 1. What UnhobbleX-Linux Is & Why It Matters

### The problem in plain English

Around 2008–2012, many PC games shipped with **NVIDIA PhysX**: a physics engine that adds effects such as shattering glass, flying debris, smoke, cloth, and liquids. On a PC with an NVIDIA graphics card, some of that work could run on the GPU. On a PC with an **AMD or Intel GPU**, the same effects run on the **CPU** instead.

The catch: in many of these games the CPU version of PhysX does almost all of its work on **one CPU thread**. A modern CPU has many cores, but the physics is stuck on one of them. When a scene gets busy — a lot of glass breaking, a big debris pile, lots of particles — that single thread becomes the bottleneck and the whole game slows down, even though the other cores are mostly idle. The original UnhobbleX author calls this PhysX being "hobbled" on the CPU (a reference to David Kanter's 2010 article *PhysX87: Software Deficiency*).

This matters especially on **AMD-based handhelds and consoles like the Steam Deck and Steam Machine**: they have no NVIDIA GPU, so PhysX effects always run on the CPU, and they run Windows games through **Proton** (Valve's compatibility layer built on Wine). Turning PhysX effects *off* avoids the slowdown but loses the effects the games were designed with.

Games affected include:

| Game | PhysX effects involved |
| --- | --- |
| **Mirror's Edge** (first target) | glass, debris and particle collision |
| Metro 2033 / Metro: Last Light (original, not Redux) | debris, particles, fluids |
| Borderlands 2 | particles, fluids, cloth |
| Batman: Arkham Asylum / Arkham City | debris, particles, fluids, cloth, smoke |
| Mafia II (Classic) | particles and cloth |
| Alice: Madness Returns | ink and shards |
| Cryostasis (full game + Tech Demo) | water, icicles, sparks, debris |

### What UnhobbleX does

**UnhobbleX** (by [villevu](https://github.com/villevu/UnhobbleX), MIT license) is a Windows tool that fixes this. It replaces the game's small **PhysX loader DLL** (`PhysXLoader.dll`) with its own version. When the game starts, that loader loads the game's real PhysX engine (`PhysXCore.dll`) and then **patches it in memory** so that the heavy physics steps are split across several CPU threads. The game files on disk and the PhysX engine itself are not rewritten; the change happens while the game runs.

Upstream reports large frame-rate gains on Windows in effects-heavy scenes, for example Metro: Last Light going from about 16 fps to about 245 fps, and Metro 2033 from about 15 to about 133 fps. **Those are upstream's Windows numbers, not measurements on SteamOS.** Treat them as a sign of the potential, not a promise for your machine.

### What UnhobbleX-Linux adds

UnhobbleX ships as a Windows installer (`UnhobbleX.exe`, which needs .NET Framework and PowerShell). **UnhobbleX-Linux** takes the same open-source loader and makes it practical to use on SteamOS and Linux:

- A **native Linux command-line installer** that finds your Steam libraries, Proton prefixes, Heroic and Lutris games — no Windows GUI needed.
- A **loader built on Linux** that includes the community's Proton fixes (DXVK overlay/FPS fix, and live control that works when Wine hides Linux environment variables).
- **Automatic backups, verification and complete rollback**, compatible with the files the Windows version writes.
- A **SteamOS Decky Loader plugin** so you can manage it from Game Mode's Quick Access Menu.
- An **automated test suite** that runs the loader under Wine and GE-Proton.

**Mirror's Edge (Steam AppID 17410)** is the first target and proof of concept. Upstream itself labels Mirror's Edge support "experimental".

---

## 2. How It Works Under the Hood (Architecture & Proton Mechanics)

### 2.1 The drop-in loader

```
  MirrorsEdge.exe  (32-bit Windows game, running under Proton)
        │  loads
        ▼
  Binaries/PhysXLoader.dll      ← UnhobbleX's replacement loader (32-bit)
        │  loads and, in memory, patches
        ▼
  Binaries/PhysXCore.dll        ← the game's original PhysX 2.8.0 engine (unchanged on disk)
        │
        ▼
  physics steps split across several CPU worker threads
```

- `PhysXLoader.dll` is the standard NVIDIA loader name that PhysX games already look for, so the game loads our DLL the normal way. Mirror's Edge does **not** ship its own `PhysXLoader.dll` in `Binaries/`; it normally uses the PhysX loader installed system-wide in its Windows prefix. Setup therefore **adds** our loader next to `MirrorsEdge.exe`, and the game picks it up from its own folder.
- Upstream issue #12 reports that Mirror's Edge loads `PhysXLoader.dll` from `Binaries/` under Proton 11 on a Steam Deck OLED **without any `WINEDLLOVERRIDES`**. You should not need a launch option to make Proton use it.
- The loader is 32-bit (PE32, Intel i386) because these games are 32-bit. Proton runs 32-bit Windows programs fine.
- Upstream note: if Steam keeps an original loader in `Binaries\PhysXLocal`, leave it there; setup adds its own beside `MirrorsEdge.exe`.

### 2.2 Strict verification of the PhysX engine

Patching a physics engine in memory is only safe if the loader knows exactly which build it is patching (function addresses differ between builds). So the loader and installer identify the engine by **file size and checksum**, and **refuse to patch anything they do not recognise**. An unknown build simply runs as stock PhysX — no speed-up, but no broken physics either.

For Mirror's Edge the recognised builds are:

| PhysXCore.dll | Size (bytes) | CRC32 |
| --- | --- | --- |
| Mirror's Edge **bundled** 2.8.0.7 core (in the game folder) | 2,976,848 | `0xBC1603A1` |
| Installed PhysX 2.8.0 runtime (in the prefix, if the bundled one is absent) | 3,933,536 | `0x0BCF242A` |

The full setup for Mirror's Edge's extra effects also checks the game executable itself: `MirrorsEdge.exe` must have SHA-256 `A0F653B63B299D5D3899B8B4FA6E4D47EEB390BF26B1F020710482EABFE297F0`.

Other games have their own known sizes/CRCs in `unhobblex_linux/installer.py` and `loader/par.c`.

### 2.3 The modes and thread count

Upstream defines four modes. In files and logs they are named `off`, `exact`, `enhanced`/`plus`, and `promax`/`max`.

| Mode | Internal name | What it does |
| --- | --- | --- |
| **1 · Original PhysX** | `off` | Stock single-threaded PhysX, unmodified. Useful as the baseline for comparison. |
| **2 · UnhobbleX** | `exact` | Multithreaded CPU PhysX that aims to match the original physics. |
| **3 · UnhobbleX+** | `plus` / `enhanced` | Experimental and different per game: cheaper fluids, more optimised particles/cloth, higher frame-rate limits in some games (including Mirror's Edge). Can look different. |
| **4 · UnhobbleX Max** | `max` / `promax` | Only Borderlands 2 and Mirror's Edge. Mainly for testing: extra effects and flight (in Mirror's Edge, extra action effects and no-clip flight). |

**Threads:** you can choose from 1 to 32 threads (or as many as your CPU has, if fewer). Upstream's defaults: 12 threads on an 8-core/16-thread CPU and 8 on others; the Metro games, Mirror's Edge and Cryostasis start at 12 if the CPU has that many. The installer follows the same rule (`default_threads`).

**Where the startup setting lives:** `physx_par.txt` next to the loader. The first number is the thread count the game starts with; `0` means "start on Original PhysX". It only sets the *starting* mode — you can switch modes while playing.

**In-game keys (upstream defaults):** F5 / F6 = previous / next mode, F8 = show/hide overlay, F7 = overlay simple/full. Note the game also sees these keys (e.g. F5 is Quick Save in Metro 2033). An empty `par_nokeys.txt` next to the loader disables them.

### 2.4 Linux / Proton work integrated into this project

Three open upstream pull requests by **darknetcs**, plus a small build fix, are integrated:

**PR #53 — FPS counter and overlay under DXVK.**
Proton draws Direct3D through **DXVK**, which is built with GCC/MinGW. The original loader hooked the Direct3D `Present` function to count frames and draw its overlay, but it only recognised the function start ("prologue") that Microsoft's compiler produces. DXVK's `Present` starts differently (e.g. `push ebp; mov ebp, esp; ...`), so the hook failed and the FPS counter stayed at 0.0. PR #53 teaches the hook to understand GCC-style prologues, and adds a fallback that swaps the `Present` slot in the shared vtable when the prologue is still not understood. Result: the FPS counter and overlay work under DXVK.

**PR #60 — live control under Wine/Proton without manual settings.**
Live control lets a Linux program change the mode and thread count of a running game. The game-side loader and the Linux client talk through a small shared-memory file (`UnhobbleX-Live-v1-<pid>-<id>.shm`) in the user's runtime directory.
- Wine does not always pass `XDG_RUNTIME_DIR` to Windows programs. PR #60 makes the loader fall back to `/run/user/<uid>`, reading the uid from `Z:\proc\self\status` (Wine maps the Linux root as `Z:`).
- Steam runs Proton games inside its Linux runtime container, which has its own `/run/user/<uid>`. PR #60 makes the Linux client also look inside this user's containers through `/proc/<pid>/root`.
- `PXPAR_LIVE_DIR` still works as an explicit override.

**PR #61 — native Linux installer and CLI.**
A Python installer (`tools/linux` upstream, now the `unhobblex_linux/` package here) that:
- finds games installed by Steam (all libraries), Proton prefixes, Heroic, Lutris and Epic layouts;
- knows the Mirror's Edge extras (effects opt-ins and the private glass package);
- writes the **same backups and manifests as the Windows version**, so an install made on one side can be removed by the other.

**Linux cross-build with clang-cl.**
The loader uses Microsoft-only C features (`__try`/`__except`, `__declspec(naked)`, MSVC inline assembly), so plain `mingw-w64` cannot build it. It builds on Linux with **clang-cl** (clang in MSVC-compatible mode) + **lld-link** + **llvm-rc** and Microsoft's CRT/SDK headers obtained with **xwin**. One tiny source change was needed: two inline-assembly register names `k1`/`k2` in `loader/par_273_dyn.c` clashed with clang's register names and were renamed `kk1`/`kk2`.

> **Parity caveat:** upstream has not verified that a clang-built loader produces exactly the same physics behaviour as the official MSVC build. That is why the installer can also use the official MSVC v0.0.2 DLL (see [Section 3.5](#35-comparing-the-linux-built-loader-with-the-official-msvc-dll)).

### 2.5 What has and has not been tested

| Tested here (automated) | Not yet tested |
| --- | --- |
| Loader builds on Linux; all 18 exports present | Real Mirror's Edge gameplay under Proton on a Steam Machine / Steam Deck |
| Loader loads a 32-bit stub `PhysXCore.dll`, delegates SDK calls, writes its log and detaches cleanly under Wine 10.0 and GE-Proton11-20 | Frame-rate / performance gains on SteamOS |
| PR #60 live-control `.shm` round trip with `XDG_RUNTIME_DIR` unset | clang-built vs MSVC-built physics parity |
| Mirror's Edge CLI install → configure → byte-exact rollback (mock Steam library) | Decky plugin UI inside a real Decky Loader (backend tested; frontend not yet built/installed) |
| Game discovery (16 tests), official release verification (2), Decky backend (2) | Other games on Proton |

The build machine has no GPU and no KVM, so only software rendering and Wine/Proton harness tests were possible there.

---

## 3. Step-by-Step Installation on SteamOS / Steam Machine (Mirror's Edge First)

### 3.1 Before you start

- Install **Mirror's Edge** and **launch it once**, then quit. The first launch creates the Proton prefix and the game's settings file (`TdEngine.ini`), which the installer reads.
- **Close the game** before installing, changing settings, or removing. The installer refuses to change files while the game is running.
- You need **Python 3** (included on SteamOS) — nothing else for the installer.
- Work in **Desktop Mode** (Konsole terminal) or over **SSH**.

Find the game folder if you want to look at it yourself. Typical Steam paths:

```
~/.local/share/Steam/steamapps/common/mirrors edge/Binaries/
~/.steam/steam/steamapps/common/mirrors edge/Binaries/
```
(or on an SD card / second library, e.g. `/run/media/.../steamapps/common/mirrors edge/Binaries/`)

The installer finds these automatically; you do not have to type the path.

### 3.2 Get and extract the release

Copy `UnhobbleX-Linux-v0.0.2-steamos.tar.gz` to the Steam Machine (for example into `~/Downloads`), then:

```bash
cd ~/Downloads
tar -xzf UnhobbleX-Linux-v0.0.2-steamos.tar.gz
cd unhobblex-linux
ls
# GUIDE.md  README.md  LICENSE  NOTICE  artifacts/  bin/  decky-plugin/  loader/  scripts/  tests/  tools/  unhobblex_linux/
```

The archive already contains the prebuilt Linux `artifacts/PhysXLoader.dll`, so you do not need to compile anything to use it.

Optional integrity check (compare with the SHA-256 published alongside the archive):

```bash
sha256sum UnhobbleX-Linux-v0.0.2-steamos.tar.gz
sha256sum artifacts/PhysXLoader.dll
# expected for the bundled Linux build:
# c23a4bcfe3731f86f978808ff616e740de0eb1e8cecbe2b76c0996de7f1c2aa5
```

### 3.3 See what is detected

```bash
./bin/unhobblex-linux --list
```

This prints the loader it will use, the Steam libraries it found, and for each supported game: folder, Proton prefix, loader state (`original` or installed), whether the PhysX build is supported, whether PhysX effects are on, and the startup mode/threads. Check that Mirror's Edge shows `physx: supported`. If it says `NOT supported`, the game has a PhysX build UnhobbleX does not know and it will not be sped up (see [Troubleshooting](#7-troubleshooting)).

### 3.4 Preview, then install

Preview exactly what would change — nothing is written:

```bash
./bin/unhobblex-linux --plan 17410
```

Typical plan for Mirror's Edge:
- Add UnhobbleX's `PhysXLoader.dll` (the game uses the PhysX installed in its prefix; Remove deletes it again).
- Write `physx_par.txt`: start with UnhobbleX on, N threads.
- Add Mirror's Edge's effects opt-ins and its private glass package (backups and a manifest are kept for Remove).

Install:

```bash
./bin/unhobblex-linux --install 17410
```

`17410` is Mirror's Edge's Steam AppID. You can also use the exe name, part of the game name, or the game folder.

**Full vs basic Mirror's Edge setup.** The normal `--install 17410` does the *full* setup, which also enables the extra Mirror's Edge effects used by UnhobbleX+ / Max. It requires the known `MirrorsEdge.exe` (SHA-256 above) and the asset `TdGame/CookedPC/Effects/PX_ImpactEffects.upk`. If your executable is a different build, the full setup refuses. In that case you can do the basic setup, which installs the loader and an empty `par_allow280.txt` (this file enables the experimental collision hook for the 2.8.0 core):

```bash
./bin/unhobblex-linux --install 17410 --basic
```

Choose the overlay at install time if you like (`--overlay simple|full|off`; default `simple`):

```bash
./bin/unhobblex-linux --install 17410 --overlay simple
```

### 3.5 Turn on PhysX effects, choose threads and overlay

PhysX effects must be **on** in the game, otherwise there is nothing to speed up. For Mirror's Edge you can do it from the CLI (it sets `PhysXEnhanced=True` in `TdEngine.ini` and first saves the original as `TdEngine.ini.unhobblex.bak`):

```bash
./bin/unhobblex-linux --effects 17410
```

Or in the game: **Options → PhysX: on**.

Set how many threads the game starts with (2–32; a smaller number is raised to 2), or `off` to start on stock single-threaded PhysX:

```bash
./bin/unhobblex-linux --threads 17410 6
./bin/unhobblex-linux --threads 17410 off
```

Configure the in-game overlay:

```bash
./bin/unhobblex-linux --overlay 17410 simple   # small FPS/mode readout
./bin/unhobblex-linux --overlay 17410 full     # detailed readout
./bin/unhobblex-linux --overlay 17410 off      # no overlay
```

### 3.6 Comparing the Linux-built loader with the official MSVC DLL

The archive ships the **Linux cross-built** loader (clang-cl, with PR #53 and PR #60). The **official** upstream v0.0.2 loader was built with Microsoft's compiler (MSVC). Because clang/MSVC parity has not been verified by upstream, it is worth comparing both on your machine.

Download and verify the official DLL:

```bash
./bin/unhobblex-linux --fetch-official
```

This downloads `UnhobbleX-0.0.2-windows.zip` from the upstream GitHub releases, checks the ZIP's SHA-256 (`772da9bf75854325c076a888999e70394314de4e16c2b91cd79ea3c56379eb99`), extracts `PhysXLoader.dll`, and checks its SHA-256 (`a6233cbd708e2c0d4933d59349cbcdb2dbe70de90e351aca78cbbaf861234e54`). If either hash does not match, it refuses to use the file. The verified DLL is cached in the app's data folder.

Install with a specific loader using the global `--loader` option (it goes **before** the command):

```bash
# Remove the current install first (game closed)
./bin/unhobblex-linux --remove 17410

# Install using the official MSVC DLL (path printed by --fetch-official)
./bin/unhobblex-linux --loader /path/to/official/PhysXLoader.dll --install 17410

# Or explicitly use the bundled Linux build
./bin/unhobblex-linux --loader ./artifacts/PhysXLoader.dll --install 17410
```

**How to compare fairly:**
1. Pick one effects-heavy spot in the game and approach it the same way each time.
2. Run it with **Original PhysX** (baseline), then **UnhobbleX**, with the same thread count, resolution and settings.
3. Repeat a few times — frame rates vary a lot between runs.
4. Note FPS (overlay or Steam's performance overlay), and look for visual differences in glass, debris and particles.
5. Repeat with the other DLL.

If the Linux build behaves differently from the official one, use the official MSVC DLL for playing and report the difference.

### 3.7 Launch the game and check that it worked

Launch Mirror's Edge normally from Steam (Game Mode or Desktop Mode). Play a scene with PhysX effects (breaking glass, debris). Then quit and look in the game's `Binaries/` folder:

```bash
cd ~/.local/share/Steam/steamapps/common/"mirrors edge"/Binaries
ls -la
cat physx_loader.log
cat unhobblex_working.txt
```

- **`physx_loader.log`** — written by the loader every time it is loaded. It records that the loader attached, which PhysX core it recognised, whether hooks were installed, and FPS/overlay hook results. If the core is not recognised, the log says so.
- **`unhobblex_working.txt`** — written the first time a physics step actually ran on several threads. Its format is `<pid> <date> <time> game <id>`. If this file exists after playing, parallel physics was confirmed.

`./bin/unhobblex-linux --list` also reports "parallel physics confirmed" or "last run: no parallel physics seen".

### 3.8 Live control while playing

You can change mode and thread count **while the game is running**, without restarting. From Desktop Mode, SSH, or a second session:

```bash
# Find running UnhobbleX sessions (also looks inside Steam's Proton containers)
python3 tools/unhobblex_live.py list

# Show one session's current mode, threads, FPS and parallel call counts
python3 tools/unhobblex_live.py status <session-id>

# Change mode and/or threads live
python3 tools/unhobblex_live.py set <session-id> --mode exact --threads 6
python3 tools/unhobblex_live.py set <session-id> --mode off          # back to Original PhysX
python3 tools/unhobblex_live.py set <session-id> --mode plus
python3 tools/unhobblex_live.py set <session-id> --mode max

# Stream what the live monitor reads, once per second (optional duration in seconds)
./bin/unhobblex-linux --live
./bin/unhobblex-linux --live 30
```

Mode names for `set`: `off` (Original PhysX), `exact` (UnhobbleX), `plus` (UnhobbleX+), `max` (UnhobbleX Max).

Live switching between Original and UnhobbleX in the same scene is the easiest way to see the difference. You can also use the in-game keys F5/F6.

### 3.9 Undo everything

```bash
./bin/unhobblex-linux --remove 17410 --restore-settings
```

See [Section 5](#5-safety-backups-and-byte-exact-rollback) for exactly what this restores.

---

## 4. SteamOS Decky Loader Plugin (`decky-plugin/`)

[Decky Loader](https://decky.xyz/) adds plugins to SteamOS **Game Mode**'s Quick Access Menu (the "•••" button). The UnhobbleX-Linux plugin gives you the same controls as the CLI without leaving Game Mode.

### 4.1 What it provides

- **Detected PhysX Games** — every supported game found in your Steam libraries, with its store and state.
- **Enable/disable toggle per game** — turning it on for a game that is not set up installs UnhobbleX (using the basic Mirror's Edge setup if needed) and turns PhysX effects on; turning it off on an installed game makes it start on Original PhysX.
- **Startup Mode** picker — Original (single-threaded) / UnhobbleX (multithreaded) / UnhobbleX+ (enhanced).
- **CPU Threads** slider — 1 to 32.
- **Live Control** — shows running sessions, with a live mode dropdown and live thread slider.
- **Restore / Rollback Original Files** — removes UnhobbleX and restores settings backups.
- A warning if `PhysXLoader.dll` cannot be found.

The backend (`main.py`) calls the same `unhobblex_linux` Python package and `tools/unhobblex_live.py` as the CLI, so there is no duplicated logic. Controls are disabled while the game is running, except live control.

### 4.2 Files

| File | Purpose |
| --- | --- |
| `plugin.json` | Decky manifest (name `UnhobbleX-Linux`, api_version 1) |
| `main.py` | Async Python backend |
| `src/index.tsx` | Quick Access Menu UI (React / TypeScript, `@decky/ui`, `@decky/api`) |
| `package.json`, `rollup.config.js`, `tsconfig.json` | Frontend build configuration |

### 4.3 Build and install

The frontend must be compiled once on a computer with Node.js (SteamOS Desktop Mode may not have Node; any Linux/Mac/Windows PC works):

```bash
cd decky-plugin
npm install
npm run build        # produces dist/
```

Then on the SteamOS device, with Decky Loader installed, assemble the plugin folder:

```bash
mkdir -p ~/homebrew/plugins/UnhobbleX-Linux/py_modules
cd ~/Downloads/unhobblex-linux

cp decky-plugin/plugin.json decky-plugin/main.py ~/homebrew/plugins/UnhobbleX-Linux/
cp -r decky-plugin/dist ~/homebrew/plugins/UnhobbleX-Linux/
cp -r unhobblex_linux ~/homebrew/plugins/UnhobbleX-Linux/py_modules/
cp tools/unhobblex_live.py ~/homebrew/plugins/UnhobbleX-Linux/py_modules/

# The loader DLL: put it where the package looks (artifacts/ next to the plugin root)
mkdir -p ~/homebrew/plugins/UnhobbleX-Linux/artifacts
cp artifacts/PhysXLoader.dll ~/homebrew/plugins/UnhobbleX-Linux/artifacts/
```

Restart Decky Loader (or reboot into Game Mode). The plugin appears in the Quick Access Menu.

> The backend is covered by 2 automated tests. The plugin has **not yet been loaded inside a real Decky Loader on SteamOS**, so treat the Game Mode UI as untested until you try it. The CLI works without Decky.

---

## 5. Safety, Backups, and Byte-Exact Rollback

### 5.1 Principles

- Nothing is installed system-wide. All changes are files inside the game folder (and, for `--effects`, the game's settings file inside its Proton prefix).
- The game's original files are either left untouched (Mirror's Edge has no loader of its own, so ours is only *added*) or backed up before being replaced (other games: original kept as `PhysXLoader.dll.orig`).
- Unknown PhysX builds are left alone.
- The installer refuses to modify a running game.

### 5.2 Files created or touched for Mirror's Edge

All paths are relative to `.../mirrors edge/Binaries/` unless noted.

| File | Created by | Purpose |
| --- | --- | --- |
| `PhysXLoader.dll` | `--install` | UnhobbleX's loader (added; Mirror's Edge had none here). |
| `PhysXLoader.dll.fixphysx-added` | `--install` | Marker recording that the loader was *added* (the game used the system loader). Tells Remove to delete our loader rather than restore a backup. |
| `physx_par.txt` | `--install` | Startup setting: thread count, or `0` for Original PhysX. Changed by `--threads`. |
| `par_overlay.txt` | `--install` / `--overlay` | Overlay mode: `simple` or `full`. Removed for `off`. |
| `par_allow280.txt` | `--install` | Empty opt-in that enables the experimental collision hook for the 2.8.0 core. |
| `par_allow280.txt.unhobblex-added` | `--install --basic` | Marker so Remove deletes the `par_allow280.txt` that basic setup added. |
| `par_me_effects.txt`, `par_me_private_glass.txt` | full `--install` | Empty opt-ins for Mirror's Edge extra effects (UnhobbleX+ / Max). |
| `../TdGame/CookedPC/Effects/PXPar_ImpactEffects.upk` | full `--install` | Private copy of the glass effects package with larger particle capacity (MaxParticles/ParticleReserve 2300/300 → 3500/450). The original `PX_ImpactEffects.upk` is not modified. |
| `par_me_install.json` | full `--install` | Manifest of the extra-effects files, with hashes, used to verify and restore them. |
| `unhobblex_me_backup/` | full `--install` | Backups of any of those files that existed before. |
| `par_enhanced.txt` | Decky/startup mode plus or max | Marks UnhobbleX+ / Max as the startup effects mode. |
| `physx_loader.log`, `unhobblex_working.txt` | the game, while running | Diagnostics (see 3.7). |
| `TdEngine.ini` (in the prefix: `steamapps/compatdata/17410/pfx/drive_c/users/steamuser/Documents/EA Games/Mirror's Edge/TdGame/Config/`) | `--effects` | `PhysXEnhanced=True`. |
| `TdEngine.ini.unhobblex.bak` | `--effects` | Copy of `TdEngine.ini` before the change. |

### 5.3 Rollback

Close the game, then:

```bash
./bin/unhobblex-linux --remove 17410 --restore-settings
```

What it does:
1. If the full Mirror's Edge extra-effects setup is present, restores those files from `unhobblex_me_backup/` using `par_me_install.json` — but only if every installed file is still exactly the one UnhobbleX wrote (hash check). If something else changed them, it stops and reports instead of overwriting.
2. Deletes the added `PhysXLoader.dll` (because of the `fixphysx-added` marker) and the marker itself. For games that had their own loader, it copies `PhysXLoader.dll.orig` back.
3. Removes `physx_par.txt`, `par_overlay.txt`, logs, `unhobblex_working.txt` and other UnhobbleX runtime files.
4. With `--restore-settings`, copies `TdEngine.ini.unhobblex.bak` back over `TdEngine.ini` and removes the backup. Without it, PhysX effects that were turned on stay on.

The automated end-to-end test performs this cycle on a mock Mirror's Edge install and checks that afterwards `Binaries/` contains only the original `MirrorsEdge.exe` and `PhysXCore.dll`, byte-for-byte unchanged, and that `TdEngine.ini` is byte-for-byte the original.

`--remove <game> --force` is for the rare case where a game's original loader was replaced but no backup exists; the game is then left without a `PhysXLoader.dll` until Steam verifies its files. It is not needed for Mirror's Edge.

**Steam "Verify integrity of game files"** may replace or remove modded files. If that happens after you installed UnhobbleX, just run `--install` again.

---

## 6. Building from Source & Automated Verification

### 6.1 Repository layout

| Path | Contents |
| --- | --- |
| `loader/` | C/C++ source of the 32-bit `PhysXLoader.dll` (upstream v0.0.2 + PR #53 + PR #60 + clang fix) |
| `scripts/build-loader-linux.sh` | Linux cross-build of the loader |
| `artifacts/PhysXLoader.dll` | Prebuilt Linux loader |
| `bin/unhobblex-linux` | CLI entry point |
| `unhobblex_linux/` | Installer, discovery, prefix handling, release fetcher, live monitor (from PR #61) |
| `tools/unhobblex_live.py` | Live-control client (from PR #60) |
| `decky-plugin/` | SteamOS Decky Loader plugin |
| `tests/` | Automated tests and the 32-bit stub harness source |
| `assets/` | Upstream branding, readme images, audio and mini-game assets |
| `LICENSE`, `NOTICE` | MIT license and attribution |

### 6.2 Build the loader on Linux

Requirements:
- `clang-cl`, `lld-link`, `llvm-rc` (LLVM 19 or newer; the script also accepts `clang-cl-19` etc.)
- Microsoft CRT/SDK headers and x86 libraries from [`xwin`](https://github.com/Jake-Shadle/xwin)

```bash
xwin --accept-license --arch x86 splat --output ./xwin-sdk
XWIN_SDK_DIR=./xwin-sdk ./scripts/build-loader-linux.sh
```

The script compiles the resource file `par_sound.rc` with `llvm-rc`, builds all loader sources as 32-bit (`-m32 -msse4.1`, `/O2 /MT /LD`) with `clang-cl` and `lld`, writes `artifacts/PhysXLoader.dll`, prints its SHA-256, and checks with `llvm-readobj --coff-exports` that at least 18 exports are present. `OUT_DIR` changes the output folder.

Note: `.gitignore` excludes `artifacts/` and `*.dll`, so the prebuilt DLL is shipped in the release archive but not tracked in git.

### 6.3 Automated test suite

```bash
# Build the 32-bit stub PhysXCore.dll and test_loader.exe (needs i686-w64-mingw32-gcc)
./tests/harness/build_harness.sh

# Run everything
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

Last run on the build machine: **24 tests, all OK**.

| Group | Tests | What it checks |
| --- | --- | --- |
| Discovery (`test_discovery.py`) | 16 | Steam libraries, Steam + GOG copies, Lutris database and YAML, Epic/Heroic layouts, Alice's folder layout, Cryostasis full game vs Tech Demo, picked folders, live-monitor matching through prefixes |
| Wine / Proton loader (`test_wine_loader.py`) | 2 | `PhysXLoader.dll` loads the stub core under **Wine 10.0** and **GE-Proton11-20** (`wine-11.0 Staging`), with `XDG_RUNTIME_DIR` and `PXPAR_LIVE_DIR` unset; log shows attach and clean detach |
| Live control IPC | 1 | PR #60 `/run/user/<uid>` fallback and a full `.shm` round trip: discover session, read mode/threads, `set` mode `plus` and 6 threads, read back |
| Official release | 2 | Extract and SHA-256 verify the official v0.0.2 DLL; reject a mismatched hash |
| Mirror's Edge E2E | 1 | `--list`, `--plan`, `--install --basic`, `--effects`, `--threads`, `--overlay`, `--remove --restore-settings`, byte-exact rollback |
| Decky backend (`test_decky_backend.py`) | 2 | Async game lifecycle, mode/threads, live status and live control |

Tests that need Wine, GE-Proton, the built harness or the official ZIP skip themselves if those are missing. The Wine/Proton paths used on the build machine are `/workspace/unhobblex-linux/runtime/GE-Proton11-20-x86_64` and a Wine prefix under `scratch/`; adjust the constants at the top of `tests/test_wine_loader.py` for another machine.

---

## 7. Troubleshooting

| Problem | What to try |
| --- | --- |
| `--list` does not show Mirror's Edge | Launch the game once through Steam so it is installed and its prefix exists. Check the library is mounted (SD card). |
| `physx: NOT supported` | The game's `PhysXCore.dll` is not a recognised build. UnhobbleX leaves it untouched. Do not copy PhysX files from another game. |
| `--install 17410` refuses with "Unsupported Mirror's Edge executable" | Your `MirrorsEdge.exe` differs from the known build. Use `--install 17410 --basic`. |
| "Mirror's Edge is missing PX_ImpactEffects.upk" | Verify the game files in Steam, then retry; or use `--basic`. |
| "… is running. Close the game first." | Quit the game (and wait for Proton to exit), then retry. |
| "The PhysX loader that comes with UnhobbleX was not found." | Keep `artifacts/PhysXLoader.dll` in the extracted folder, build it, run `--fetch-official`, or pass `--loader <path>`. |
| No `physx_loader.log` after playing | The loader was not loaded. Check `Binaries/PhysXLoader.dll` exists (`--list` shows loader state). |
| Log exists but no `unhobblex_working.txt` | Parallel physics never ran: PhysX effects off, game started in Original mode (`physx_par.txt` = 0), unsupported core, or the scene used no PhysX effects. Check the log and `--list`. |
| FPS in the overlay stays 0.0 | Make sure you use the patched loader that includes PR #53 (the bundled Linux build does; the official v0.0.2 MSVC release predates PR #53). Check `physx_loader.log` for the `par/fps` hook lines. |
| `unhobblex_live.py list` shows nothing while the game runs | Make sure the game is running with the patched loader. Check `/run/user/<uid>` exists and is private to your user. `PXPAR_LIVE_DIR` can point both sides at a shared directory. |
| Game behaves oddly after installing | Switch to Original PhysX live (`--mode off`) or with `--threads 17410 off`. If it persists, roll back with `--remove 17410 --restore-settings`. |
| Mirror's Edge freezes when Alt+Tabbing out of fullscreen | Upstream lists this as a known issue that happens even without UnhobbleX. |

When reporting a problem, include the game and edition, Proton version, mode, thread count, which loader DLL (Linux build or official), the command output, and `physx_loader.log`. Remove personal paths before sharing, and do not upload saves or game files.

---

## 8. Attribution & License

- **Upstream:** [villevu/UnhobbleX](https://github.com/villevu/UnhobbleX), v0.0.2 (commit `7a838373bf45299affefcb4880268bedbca59bd9`), MIT License, Copyright (c) 2026 UnhobbleX authors. All of the multithreaded PhysX work is upstream's.
- **Linux/Proton pull requests by [darknetcs](https://github.com/darknetcs)** (open, unmerged upstream at the time of this build):
  - PR #53 — hook `Present` behind GCC prologues (DXVK) and fall back to the shared vtable slot (commits `910ce88`, `88ef9f1`).
  - PR #60 — live controls under Wine and Proton without settings (commit `4a87d1a`).
  - PR #61 — Linux panel (`tools/linux`) on the live interface (commit `13d3c96`).
- **UnhobbleX-Linux additions:** the `k1`/`k2` → `kk1`/`kk2` clang-cl fix, `scripts/build-loader-linux.sh`, the official-release fetcher/verifier, the Wine/GE-Proton test harness, and the Decky plugin.
- Third-party notices from upstream (overlay font, Stanford Bunny, Jolt Physics) are in `loader/par_overlay_font.LICENSE.txt` and `assets/licenses/`.
- UnhobbleX is not affiliated with NVIDIA or any game publisher. It patches your own installed PhysX in memory; no NVIDIA SDK or game files are included.

See `LICENSE` and `NOTICE`.

---

## 9. Quick Command Reference

```bash
./bin/unhobblex-linux --list                               # detected games and their state
./bin/unhobblex-linux --plan 17410                         # preview changes for Mirror's Edge
./bin/unhobblex-linux --install 17410                      # full install (backups + manifest)
./bin/unhobblex-linux --install 17410 --basic              # basic install if the full setup refuses
./bin/unhobblex-linux --install 17410 --overlay simple     # install and choose overlay
./bin/unhobblex-linux --effects 17410                      # turn PhysX effects on (backs up TdEngine.ini)
./bin/unhobblex-linux --threads 17410 6                    # startup thread count (1–32)
./bin/unhobblex-linux --threads 17410 off                  # start on Original PhysX
./bin/unhobblex-linux --overlay 17410 simple|full|off      # overlay
./bin/unhobblex-linux --fetch-official                     # download + SHA-256 verify official MSVC v0.0.2 DLL
./bin/unhobblex-linux --loader <path> --install 17410      # install using a specific loader DLL
./bin/unhobblex-linux --live [seconds]                     # stream live monitor readings
./bin/unhobblex-linux --remove 17410 --restore-settings    # full rollback, including settings

python3 tools/unhobblex_live.py list                       # running sessions
python3 tools/unhobblex_live.py status <session-id>        # one session
python3 tools/unhobblex_live.py set <session-id> --mode off|exact|plus|max --threads <n>
```
