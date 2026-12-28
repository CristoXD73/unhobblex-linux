#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOADER_DIR="${REPO_ROOT}/loader"
OUT_DIR="${OUT_DIR:-${REPO_ROOT}/artifacts}"
XWIN_SDK_DIR="${XWIN_SDK_DIR:-/workspace/unhobblex-linux/scratch/xwin-sdk}"

CLANG_CL="${CLANG_CL:-$(command -v clang-cl-19 || command -v clang-cl || true)}"
LLD_LINK="${LLD_LINK:-$(command -v lld-link-19 || command -v lld-link || true)}"
LLVM_RC="${LLVM_RC:-$(command -v llvm-rc-19 || command -v llvm-rc || true)}"

if [[ -z "${CLANG_CL}" || -z "${LLD_LINK}" || -z "${LLVM_RC}" ]]; then
  echo "ERROR: clang-cl, lld-link, and llvm-rc are required (install clang-19 lld-19 llvm-19)." >&2
  exit 1
fi

if [[ ! -d "${XWIN_SDK_DIR}/crt/include" || ! -d "${XWIN_SDK_DIR}/sdk/include" ]]; then
  echo "ERROR: xwin Windows SDK not found at ${XWIN_SDK_DIR}." >&2
  echo "Set XWIN_SDK_DIR or run xwin --arch x86 splat --output <dir>." >&2
  exit 1
fi

mkdir -p "${OUT_DIR}"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/unhobblex-build-XXXXXX")"
trap 'rm -rf "${WORK_DIR}"' EXIT

CRT_INC="${XWIN_SDK_DIR}/crt/include"
SDK_UCRT="${XWIN_SDK_DIR}/sdk/include/ucrt"
SDK_UM="${XWIN_SDK_DIR}/sdk/include/um"
SDK_SHARED="${XWIN_SDK_DIR}/sdk/include/shared"

CRT_LIB="${XWIN_SDK_DIR}/crt/lib/x86"
SDK_LIB_UCRT="${XWIN_SDK_DIR}/sdk/lib/ucrt/x86"
SDK_LIB_UM="${XWIN_SDK_DIR}/sdk/lib/um/x86"

echo "==> Compiling resources (par_sound.rc)..."
(
  cd "${LOADER_DIR}"
  "${LLVM_RC}" \
    /I "${CRT_INC}" /I "${SDK_UCRT}" /I "${SDK_UM}" /I "${SDK_SHARED}" \
    /FO "${WORK_DIR}/par_sound.res" \
    par_sound.rc
)

SOURCES=(
  physx_loader.c par.c par_bl2.c par_bl2_sph.c par_bl2_integ.c par_bl2_dense.c
  par_bl2_sptab.c par_bl2_liquid.cpp par_bl2_ownfluid.cpp par_ll_ownfluid.cpp
  par_bl2_ue3.c par_bl2_live.c par_bl2_live_liquid.c par_bl2_live_sparks.c
  par_bl2_live_embers.c par_bl2_live_player.c par_bl2_scene.c
  par_me_effects.cpp par_me_ownfluid.cpp par_280.c par_rigid.c par_273.c
  par_273_nbr.c par_273_dyn.c par_273_coll.c par_283_tri.c par_bg.c par_ctl.c
  par_live.c par_alice_rate.c par_calls.c par_sound.c par_fps.c par_prof.c
  mafia_particle_inventory.cpp mafia_debris_sleep.cpp par_census.cpp
  par_metro_take.c par_cloth.c par_bench.c par_overlay.c par_overlay_state.c
  par_overlay_gfx.c par_overlay_dxgi.c
)

echo "==> Cross-compiling 32-bit PhysXLoader.dll with ${CLANG_CL}..."
(
  cd "${LOADER_DIR}"
  "${CLANG_CL}" -m32 -msse4.1 -fuse-ld=lld \
    /nologo /O2 /MT /EHsc /LD /W3 \
    -Wno-unused-function -Wno-unused-variable -Wno-missing-braces \
    -Wno-microsoft-include -Wno-pragma-pack -Wno-nonportable-include-path \
    -Wno-deprecated-declarations -Wno-unused-but-set-variable \
    /imsvc "${CRT_INC}" /imsvc "${SDK_UCRT}" /imsvc "${SDK_UM}" /imsvc "${SDK_SHARED}" \
    "/Fo${WORK_DIR}/" \
    "${SOURCES[@]}" \
    "/Fe:${OUT_DIR}/PhysXLoader.dll" \
    /link /DLL /MACHINE:X86 \
    "/LIBPATH:${CRT_LIB}" "/LIBPATH:${SDK_LIB_UCRT}" "/LIBPATH:${SDK_LIB_UM}" \
    "/IMPLIB:${WORK_DIR}/PhysXLoader.lib" \
    advapi32.lib user32.lib winmm.lib dinput8.lib dxguid.lib \
    "${WORK_DIR}/par_sound.res"
)

echo "==> Verifying output..."
ls -lh "${OUT_DIR}/PhysXLoader.dll"
sha256sum "${OUT_DIR}/PhysXLoader.dll"

READOBJ="$(command -v llvm-readobj-19 || command -v llvm-readobj || true)"
if [[ -n "${READOBJ}" ]]; then
  EXPORTS="$("${READOBJ}" --coff-exports "${OUT_DIR}/PhysXLoader.dll" | awk '/Name:/ {print $2}')"
  EXPORT_COUNT="$(printf '%s
' "${EXPORTS}" | grep -c .)"
  echo "==> Verified ${EXPORT_COUNT} exports in ${OUT_DIR}/PhysXLoader.dll:"
  printf '%s
' "${EXPORTS}" | sed 's/^/  /'
  if [[ "${EXPORT_COUNT}" -lt 18 ]]; then
    echo "ERROR: Expected at least 18 exports, found ${EXPORT_COUNT}" >&2
    exit 1
  fi
fi
