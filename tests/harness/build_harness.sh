#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${1:-${DIR}/../../artifacts/harness}"
mkdir -p "${OUT_DIR}"

CC="${MINGW_CC:-i686-w64-mingw32-gcc}"
"${CC}" -O2 -Wall -Wextra -shared -o "${OUT_DIR}/PhysXCore.dll" "${DIR}/stub_physxcore.c"
"${CC}" -O2 -Wall -Wextra -o "${OUT_DIR}/test_loader.exe" "${DIR}/test_loader.c"
echo "Built harness in ${OUT_DIR}:"
ls -lh "${OUT_DIR}/PhysXCore.dll" "${OUT_DIR}/test_loader.exe"
