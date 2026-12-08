# h3mtxt-fork

Fork of [alexanderbelous/h3mtxt](https://github.com/alexanderbelous/h3mtxt) (v1.0.10), the `.h3m` (Heroes of Might and Magic III map) ⇄ JSON converter. This fork carries the patches developed for the HOMM3 map translation / tooling work. Upstream is kept as the `upstream` remote and can be fetched to merge future upstream changes.

## Branches

There are two independent, each self-consistent lines of work. They are kept as separate branches rather than force-merged, because both touch the reader/writer files and each has its own full-regression evidence.

- **`main`** ( = `utf8-carrier`) — native GCC 13 build + UTF-8 code-page carrier + `tools/edit_map.py`.
  - `build(gcc13)`: makes h3mtxt compile natively under GCC 13 (fixes the upstream `consteval used-before-definition` issue in `ObjectPropertiesVariant.h` that MSVC tolerates).
  - `fix(json)`: carries a map's raw code-page bytes through JSON as `\udcNN` escapes instead of inventing UTF-8 — round-trips non-UTF-8 (GBK / cp1251 / cp1252) map text losslessly.
  - `test(json)`: pins the carrier boundary (genuine UTF-8 passes through; each escape lands as its own byte).
  - `tools/edit_map.py`: programmatic field-level edit of a map's JSON (rename / text edit) and write-back.
  - Verified: round-trip byte-identical on SoD/AB maps; `\udcNN` restore yields consistent per-string counts across binaries.

- **`roe-support`** — read/write support for the RoE (0x0E) map format, on top of upstream `bf3d55b`.
  - Restores the `bf3c63f` RoE read/write patches; fixes the `readPlayerSpecs` field offset and the write-side symmetry (`writeArtifactId` uint8 for RoE etc.).
  - Full regression: 682/694 backup maps + 2600/2602 installed maps read/write round-trip with `byte_identical == read1_ok`.
  - Known upstream limitation (not a regression of this branch): some maps fail at `offset83 readBytes` (tracked upstream), which is a different issue from RoE support.

## Why two branches

Both branches patch the same H3JsonReader / H3JsonWriter files. The UTF-8 carrier work and the RoE format work were developed and validated independently. Keeping them as separate branches preserves each one's complete regression evidence; merging them is a deliberate step that needs a combined regression run, not a blind cherry-pick.

## Build

Native GCC 13+ (or clang) with CMake:

```bash
cmake -S . -B build-native && cmake --build build-native -j
# CLI: build-native/src/h3mtxt/h3mtxt <input.h3m> <output.json>  (and the reverse)
```

Note: the third-party submodules (zlib, zstr, jsoncpp, Catch2, lodepng) are referenced by gitlink; init with `git submodule update --init --recursive` if you need to rebuild from a fresh clone.

## Origin of the data work

This fork supports the HOMM3 map translation project. The related data/tool repos are `nickhuang99/h3m-tools` (census + translation tooling) and `nickhuang99/homm3-maps` (the published map set).
