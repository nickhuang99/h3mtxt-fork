#!/usr/bin/env bash
# Reproducible RoE probe: build an UNPATCHED baseline and a PATCHED copy in a
# throw-away session directory, then run the same 4 RoE samples through both.
#
# Nothing here writes to the shared checkout or to the branch source tree: the
# C++ sources are tar-copied into the session directory and patched there.
#
# Paths are pinned to this host (as in the original measurement).  To rerun
# elsewhere, edit BRANCH_TREE / SESSION_DIR / SAMPLES_DIR below.
set -uo pipefail

BRANCH_TREE="/home/nick/workspace/01a248f4-4cee-7e29-9b88-c81ee6fc26d5"
SESSION_DIR="/home/nick/.gopi/sessions/01a248f4-4cee-7e29-9b88-c81ee6fc26d5"
SAMPLES_DIR="/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205"
SHARED_TREE="/home/nick/workspace/h3m-i18n/h3mtxt-fork"
WORK="$SESSION_DIR/probe-work"
CMAKE=/snap/bin/cmake          # 4.5.1; project requires cmake_minimum_required(VERSION 4.0)
CXX=g++-13

# git submodules are NOT initialized in the CLONE; copy them from the shared
# checkout READ-ONLY (cp only reads the source, never writes to it).
SUBMODULES=(
  src/h3mtxt/thirdparty/jsoncpp
  src/h3mtxt/thirdparty/zlib
  src/h3mtxt/thirdparty/zstr
)

SAMPLES=(
  "Peasant Rebellion.h3m"
  "Flowerpower.h3m"
  "Quest for Glory.h3m"
  "0 shibby map!!!.h3m"
)

RESULT="$SESSION_DIR/probe-results.txt"

# The probe copy is tarred READ-ONLY from the shared checkout, which is at commit
# 4267fe2 (gcc13 build fix + initialised submodules).  This CLONE is cut at
# bf3d55b and cannot compile under GCC 13; the fix is NOT a RoE change, so using
# the shared tree as the build base keeps the probe honest while giving build=0.
# Nothing writes into the shared checkout.
copy_src() {
  local dst="$1"
  mkdir -p "$dst"
  tar -C "$SHARED_TREE" -cf - \
      --exclude=.git --exclude=roe-probe --exclude=build --exclude=tools \
      CMakeLists.txt cmake src | tar -C "$dst" -xf -
}

build_tree() {
  local dir="$1"
  "$CMAKE" -S "$dir" -B "$dir/build" \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER="$CXX" \
      > "$dir/configure.log" 2>&1 || return 1
  "$CMAKE" --build "$dir/build" -j4 --target h3mtxt \
      > "$dir/build.log" 2>&1 || return 1
  return 0
}

run_samples() {
  local mode="$1" bin="$2" s out err rc
  for s in "${SAMPLES[@]}"; do
    out="$WORK/${mode}-out.json"
    err=$( "$bin" "$SAMPLES_DIR/$s" "$out" 2>&1 )
    rc=$?
    printf '%s | %s | exit=%s | %s\n' "$mode" "$s" "$rc" "$err" | tee -a "$RESULT"
  done
}

main() {
  mkdir -p "$WORK"
  : > "$RESULT"

  echo "[run-probe] sample sha256:" | tee -a "$RESULT"
  ( cd "$SAMPLES_DIR" && sha256sum "${SAMPLES[@]}" ) | tee -a "$RESULT"

  # ---- baseline: pristine sources, must report invalid MapFormat ----
  echo "[run-probe] building baseline ..."
  copy_src "$WORK/baseline" || exit 1
  if ! build_tree "$WORK/baseline"; then
    echo "[run-probe] BASELINE BUILD FAILED"; tail -40 "$WORK/baseline/build.log"; exit 1
  fi
  echo "[run-probe] baseline build=0" | tee -a "$RESULT"
  run_samples baseline "$WORK/baseline/build/src/h3mtxt/h3mtxt"

  # ---- patched: whitelist + byte counter ----
  echo "[run-probe] building patched (probe A + B) ..."
  copy_src "$WORK/patched" || exit 1
  if ! python3 "$BRANCH_TREE/roe-probe/scripts/apply-probes.py" "$WORK/patched"; then
    echo "[run-probe] APPLY PROBES FAILED"; exit 1
  fi
  if ! build_tree "$WORK/patched"; then
    echo "[run-probe] PATCHED BUILD FAILED"; tail -40 "$WORK/patched/build.log"; exit 1
  fi
  echo "[run-probe] patched build=0" | tee -a "$RESULT"
  run_samples patched "$WORK/patched/build/src/h3mtxt/h3mtxt"

  echo "[run-probe] RESULTS in $RESULT"
}

main "$@"
