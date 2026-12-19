# tools/edit_map.py — programmatic .h3m editing through h3mtxt's JSON layer

`edit_map.py` edits a Heroes of Might and Magic III `.h3m` map by going through
h3mtxt's JSON representation and back:

```
input.h3m  --h3mtxt-->  map.json  --edit-->  map.json'  --h3mtxt-->  output.h3m
                                       |
                                       +--> h3mtxt re-read --> assert every change
```

It runs the **natively built h3mtxt binary** (no wine). Build it first:

```bash
cd /home/nick/workspace/h3m-i18n/h3mtxt-fork
cmake -S . -B build-native -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=g++-13
cmake --build build-native -j8
file build-native/src/h3mtxt/h3mtxt   # ELF 64-bit LSB pie executable, x86-64
```

## Usage

```bash
python3 tools/edit_map.py INPUT.h3m OUTPUT.h3m \
    --name "新的地图名" \
    --description "新的地图描述" \
    --option basic_info.difficulty=2
```

| flag | meaning |
|---|---|
| `--name TEXT` | shorthand for `--option basic_info.name=TEXT` |
| `--description TEXT` | shorthand for `--option basic_info.description=TEXT` |
| `--option PATH=VALUE` | change any dotted JSON path. Repeatable. |
| `--h3mtxt PATH` | the binary (default: `$H3MTXT`, else `build-native/src/h3mtxt/h3mtxt`) |
| `--keep-json PATH` | keep the edited JSON for inspection |

`--option` values are typed: `true`/`false` → bool, all digits (or a leading `-`)
→ int, anything else → string. Quote to force a string: `--option basic_info.name="007"`.

### Where the fields live

h3mtxt's JSON is a plain document whose top-level keys are
`format`, `basic_info`, `players`, `additional_info`, `tiles`,
`objects_templates`, `objects`, `timed_events`, `padding`. Useful paths:

```
basic_info.name                 地图名
basic_info.description          地图描述
basic_info.difficulty           难度（0 Easy … 4 Impossible）
basic_info.max_hero_level       英雄等级上限（0 = 无限制）
basic_info.map_size             地图尺寸（36/72/108/144）
additional_info.victory_condition.condition
additional_info.loss_condition.condition
players.red.behavior            电脑玩家性格
timed_events.0.message          第 1 个定时事件的文本
```

A path that does not exist is refused with the list of top-level keys, never
silently ignored.

### Exit codes

| code | meaning |
|---|---|
| 0 | all changes applied **and** verified by re-reading the produced `.h3m` |
| 1 | h3mtxt failed, or a path/flag problem (nothing written) |
| 2 | the write-back succeeded but a change did not survive the round trip |

## Why spans instead of `json.load` / `json.dump`

h3mtxt's JSON writer emits `// EnumName` trailing comments:

```json
"basic_info": {
    "difficulty": 1, // Normal
```

That document is **not** strict JSON, so `json.load` cannot read it — and a
load-and-redump would destroy every comment, key order and number spelling the
writer produced. `edit_map.py` therefore scans the original text with a
comment-aware scanner, records the **byte span** of every value reachable by a
dotted path, and splices only the spans that are being changed. Everything the
edit did not name survives byte for byte.

## Verified behaviour (measured, not claimed)

Run on the two maps whose payloads this build was checked against:

| map | format | payload | round trip (no edit) | edit + verify |
|---|---|---|---|---|
| `Egen Heroe.h3m` | 0x1c SoD | 344293 B | `cmp` identical | 3/3 changes verified |
| `1 + 1 = War!.h3m` | 0x15 AB | 132361 B | `cmp` identical | 4/4 changes verified |

The no-edit round trip is byte-identical **after gunzip**: h3mtxt writes `.h3m`
as a gzip member, while the map files shipped in a game `Maps/` directory are
sometimes stored uncompressed. Compare payloads, not containers.

```bash
# the round-trip gate
B=build-native/src/h3mtxt/h3mtxt
$B in.h3m rt.json && $B rt.json rt.h3m
gunzip -c rt.h3m > rt.raw
cmp in.h3m rt.raw        # map was uncompressed -> identical
```

## End-to-end

```bash
python3 tools/edit_map.py tests/tmp/ab_orig.h3m tests/tmp/ab_edited.h3m \
    --name "Проверка edit_map 测试" \
    --description "由 edit_map.py 写回：名字+描述+难度" \
    --option basic_info.difficulty=2 \
    --option basic_info.max_hero_level=7
# [edit_map] APPLIED basic_info.name = 'Проверка edit_map 测试'
# ...
# [edit_map] 4/4 change(s) verified in the re-read JSON
```

Copy the result into `~/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps/` and
open it with the original `h3maped.exe` under wine: it loads with no error
dialog, the terrain and minimap render normally, and the title bar names the
file. That is the acceptance condition — the map is a real original-format
`.h3m`, not something only h3mtxt can read.
