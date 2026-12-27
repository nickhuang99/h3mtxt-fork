# VCMI 1.7.5 local quick-combat patch

Local-only patch (GPL-2.0-or-later, derived from VCMI 1.7.5 server/client sources).
**Not distributed separately** — it lives here as a reproducible patch record against a
VCMI 1.7.5 source tree (`/tmp/vcmi_qb/vcmi-1.7.5-src` on this host, built at
`/tmp/vcmi_qb/build`).

## Files

| file | role |
|---|---|
| `vcmi-1.7.5-quickbattle.cpp` | standalone headless harness binary `quickbattle`: reads a `BattleOnlyModeStartInfo`-shaped JSON (or the compact `{"sideA":[[cid,count],...],"sideB":...}` form) → builds a `battleOnly` map in memory (port of `client/lobby/BattleOnlyModeTab.cpp:875-985` `startBattle`) → saves it as `QuickBattleMode.vmap` in the XDG user Maps dir → `StartInfo NEW_GAME` + `CGameHandler::init` + `CGameHandler::start` → `TurnOrderProcessor::onGameStarted` starts the battle → both sides run `CBattleAI` (spells disabled via `AutocombatPreferences.enableSpellsUsage=false` to match the Python port) → main loop feeds AI `MakeAction` requests into `CGameHandler::handleReceivedPack` → prints result JSON `{"winner","rounds","aliveA","aliveB"}` |

No VCMI source files are modified — the harness is an additional translation unit linked
against the existing build artifacts (`libvcmiservercommon.a`, `libvcmi.so`, BattleAI
object files).

## Build (on top of an existing VCMI 1.7.5 build)

```bash
SRC=/tmp/vcmi_qb/vcmi-1.7.5-src
B=/tmp/vcmi_qb/build
QB=/home/nick/workspace/01a2b7eb-d817-7de6-ba0c-6d0e1810dbbf/tools/vcmi_quickbattle/patches/vcmi-1.7.5-quickbattle.cpp
INCS="-I$SRC/server -I$SRC/lib -I$SRC -I$SRC/include -I$SRC/AI -I$SRC/client -I$SRC/AI/BattleAI"
DEFS='-DBOOST_ALL_NO_LIB -DBOOST_ATOMIC_DYN_LINK -DBOOST_CHRONO_DYN_LINK -DBOOST_DATE_TIME_DYN_LINK -DBOOST_FILESYSTEM_DYN_LINK -DBOOST_LOCALE_DYN_LINK -DBOOST_PROGRAM_OPTIONS_DYN_LINK -DBOOST_SYSTEM_DYN_LINK -DBOOST_THREAD_DYN_LINK -DENABLE_BATTLE_AI -DENABLE_NULLKILLER2_AI -DENABLE_NULLKILLER_AI -DENABLE_STUPID_AI'
/usr/bin/c++ -std=gnu++20 -O1 -DNDEBUG -w $DEFS $INCS \
  -include "$B/server/CMakeFiles/vcmiservercommon.dir/cmake_pch.hxx" \
  -c "$QB" -o /tmp/vcmi_qb/qb/quickbattle.o
cd "$B" && /usr/bin/c++ -o /tmp/vcmi_qb/qb/quickbattle /tmp/vcmi_qb/qb/quickbattle.o \
  AI/BattleAI/CMakeFiles/BattleAI.dir/*.o bin/libvcmiservercommon.a bin/libvcmi.so \
  /usr/lib/x86_64-linux-gnu/libminizip.so /usr/lib/x86_64-linux-gnu/libz.so -ldl \
  /usr/lib/x86_64-linux-gnu/libboost_filesystem.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_program_options.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_locale.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_chrono.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_system.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_thread.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_atomic.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libboost_date_time.so.1.74.0 \
  /usr/lib/x86_64-linux-gnu/libtbb.so.12.5
```

## Run

```bash
cd /tmp/vcmi_qb/build/bin
echo '{"sideA":[[13,10]],"sideB":[[1,100]]}' | \
  env XDG_DATA_HOME=/tmp/vcmi_qb/run XDG_CONFIG_HOME=/tmp/vcmi_qb/run/cfg \
      SDL_AUDIODRIVER=dummy LD_LIBRARY_PATH=/tmp/vcmi_qb/build/bin \
      /tmp/vcmi_qb/qb/quickbattle -
# => {"winner":"A","rounds":1,"aliveA":10,"aliveB":0}

# BattleOnlyModeStartInfo-shaped input:
echo '{"selectedTerrain":"dirt","selectedTown":"any","slots":[
  {"selectedHero":"orrin","selectedArmy":[{"amount":10,"type":"archangel"}]},
  {"selectedHero":"orrin","selectedArmy":[{"amount":100,"type":"halberdier"}]}]}' | \
  env XDG_DATA_HOME=/tmp/vcmi_qb/run XDG_CONFIG_HOME=/tmp/vcmi_qb/run/cfg \
      SDL_AUDIODRIVER=dummy LD_LIBRARY_PATH=/tmp/vcmi_qb/build/bin \
      /tmp/vcmi_qb/qb/quickbattle -
# => {"winner":"A","rounds":1,"aliveA":10,"aliveB":0}
```

`--seed N` (default 424242) fixes the randomizer seed; without it results still vary
because BattleAI's own evaluation has non-deterministic ordering (see REPORT residual gaps).

## Diff against the Python port

```bash
python3 tools/vcmi_quickbattle/tests/diff_vs_vcmi.py --vcmi-bin /tmp/vcmi_qb/qb/run.sh
```

(where `/tmp/vcmi_qb/qb/run.sh` wraps the env vars above; `--python-only` runs the Python
side only.)
