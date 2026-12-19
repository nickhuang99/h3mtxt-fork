# 意外之喜 (Happy Surprises) 移植报告 — 3 张 XL(144x144) 经典图

- task: `01a28c8e-201c-7873-bf49-69047e21e586`；branch `master`（clone ground，cut point `9079975`）
- repo: `/home/nick/workspace/h3m-i18n/h3mtxt-fork`（deliverable.repo，commit 落在此仓；绝不进 `/home/nick/work/gopi`）
- h3mtxt: `/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt` md5 `4a77b5dc58bd9d33d338c6deff85716e`
- 私有门控环境：DISPLAY=`:91`（Xvfb 1200x800x24，pid 1455696），WINEPREFIX=`/home/nick/.wine32-h3m-gate91`（由 gate97 拷贝）；收尾已 `WINEPREFIX=/home/nick/.wine32-h3m-gate91 wineserver -k`，gate91 Maps 清空，未碰 :0 / :97 / .wine32-h3m-gate97

## 产物（3 张 h3m，原始备份图只读拷贝，未改动）

| 文件 | 源图 | 源图 md5 | 产物 md5 | bytes |
|---|---|---|---|---|
| `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586/modmaps/2026-12-19-surprise/Avalon-The-Holy-Grail-surprise.h3m` | `Avalon - The Holy Grail.h3m` | `37382ffc314e66e7ab5c125cf2746bc4` | `165b32897fab8448556668d5fc113e81` | 78005 |
| `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586/modmaps/2026-12-19-surprise/Battles-of-Arcana-surprise.h3m` | `Battles of Arcana.h3m` | `b66d77f2d250354190f42e88e398676c` | `02ca3a6bd902fb355ff3e8206bfc0fee` | 65977 |
| `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586/modmaps/2026-12-19-surprise/The-Lost-Treasure-surprise.h3m` | `The Lost Treasure.h3m` | `72329f1b3c7016d1e69f4e4544ec1c60` | `eefd2a6e603dee17e9e48aa0a1f39415` | 103655 |

## 每张新增（只增不改：旧 objects 前缀逐项 JSON 全等）

| 文件 | 旧 objects | 对象总数 | Pandora(class 6) +6 | EVENT(class 26) +8 | SIGN(class 91) +6 | timed_events +3 | rumors +3 | 旧前缀不变 | 往返 payload 一致 | main_town±1 撞位 |
|---|---|---|---|---|---|---|---|---|---|---|
| Avalon-The-Holy-Grail-surprise.h3m | 3428 | 3448 | 0→6 | 6→14 | 2→8 | 2→5 | 1→4 | True | True | 0 |
| Battles-of-Arcana-surprise.h3m | 3565 | 3585 | 0→6 | 15→23 | 2→8 | 4→7 | 3→6 | True | True | 0 |
| The-Lost-Treasure-surprise.h3m | 8523 | 8543 | 4→10 | 21→29 | 5→11 | 14→17 | 9→12 | True | True | 0 |

## 新增字段内容（每张相同配方）

### 6 个带守卫 Pandora 盒（经验 6000-12000、金 3000-6000、守卫各 2-3 队、盒内 1 队强兵、可选神器）

| # | exp | gold | 守卫 | 盒内强兵 | 神器 |
|---|---|---|---|---|---|
| 1 | 8000 | 4000 | 41×5, 27×6, 41×5 | 112×12 | [36] |
| 2 | 10000 | 5000 | 9×5, 37×5, 51×5 | 41×8 | [98] |
| 3 | 6000 | 3000 | 25×5, 25×3 | 114×10 | — |
| 4 | 12000 | 6000 | 79×5, 65×5 | 79×6 | [123] |
| 5 | 10000 | 5000 | 93×5, 103×5 | 95×8 | — |
| 6 | 8000 | 4000 | 37×4, 51×4 | 37×8 | [36] |

### 8 个奖励 EVENT（经验/属性/技能/兵/资源；affected_players 8 色、applies_to_computer=0、cancel_after_first_visit=1）

| # | 名称 | 资源 | exp | 技能 | 法术 | 兵 |
|---|---|---|---|---|---|---|
| 1 | Roadside offer | {"gold": 1500} | 0 | [] | [] | [] |
| 2 | Old battlefield | {"ore": 5, "wood": 5, "gold": 500} | 0 | [] | [] | [] |
| 3 | Mercenaries' bargain | {} | 0 | [] | [] | [[112, 6]] |
| 4 | Scroll of the watchtower | {} | 0 | [] | [41] | [] |
| 5 | Tactician's lesson | {} | 0 | [{"type": 7, "level": 2}] | [] | [] |
| 6 | Hidden shrine | {} | 4000 | [] | [] | [] |
| 7 | Grail's echo | {"gold": 2000} | 2000 | [] | [] | [] |
| 8 | Pilgrim's blessing | {} | 0 | [] | [] | [[27, 4]] |

### 6 个 SIGN 与 3 条 timed_events / 3 条 rumors

- SIGN 1: Guarded boxes on the roads hide experience, gold and relics. Break the guards to claim them.
- SIGN 2: Veteran seers give quests; their rewards are worth the detour.
- SIGN 3: Avalon The Holy Grail: the road forks toward the arcane towers. Scout before you commit.
- SIGN 4: The underground can be reached through the gates. Do not go alone.
- SIGN 5: Beware the fortresses held by the AI teams. Scouting first saves armies.
- SIGN 6: Every road leads somewhere: some to treasure, some to a fight. Pick wisely.

timed_events（仅 human 可玩色 red/blue/tan，人类+电脑关闭）：[{"name": "Alliance stipend I", "gold": 500, "day": 6, "repeat": 7}, {"name": "Alliance stipend II", "gold": 500, "day": 13, "repeat": 7}, {"name": "War chest", "gold": 2000, "day": 27, "repeat": 0}]

rumors: 3 条（"The old war" / "Stipends of the alliance" / "The guarded boxes"）

### 放置点与 main_town 避让

脚本 `scripts/build_mod.py` 的 `clearances()` 把全部旧 object 坐标 + 每个玩家 `main_town.coordinates` 的 ±1 膨胀标为占用；候选只取非水/岩（terrain_type<8）、road_type==0（不堵路）、3x3 无占用、且优先距路近的格子，彼此曼哈顿间距 ≥6。

**Avalon-The-Holy-Grail-surprise.h3m** — human 色 blue,green,orange,pink,purple,red,tan,teal，main_town: {"red": {"x": 78, "y": 117, "z": 0}, "blue": {"x": 133, "y": 24, "z": 0}, "tan": {"x": 114, "y": 107, "z": 0}, "green": {"x": 82, "y": 141, "z": 0}, "orange": {"x": 9, "y": 112, "z": 0}, "purple": {"x": 29, "y": 78, "z": 0}, "teal": {"x": 61, "y": 47, "z": 0}, "pink": {"x": 59, "y": 5, "z": 1}}
- pandora 坐标: [[125, 24, 0], [45, 62, 0], [54, 62, 0], [47, 66, 0], [66, 72, 0], [47, 73, 0]]
- event 坐标: [[62, 75, 0], [55, 76, 0], [56, 89, 0], [69, 100, 0], [56, 103, 0], [38, 105, 0], [57, 114, 0], [70, 115, 0]]
- sign 坐标: [[36, 116, 0], [60, 120, 0], [73, 121, 0], [109, 122, 0], [57, 123, 0], [53, 126, 0]]

**Battles-of-Arcana-surprise.h3m** — human 色 blue,red,tan，main_town: {"red": {"x": 137, "y": 7, "z": 0}, "blue": {"x": 111, "y": 101, "z": 0}, "tan": {"x": 32, "y": 6, "z": 0}}
- pandora 坐标: [[13, 39, 0], [16, 42, 0], [16, 48, 0], [23, 49, 0], [25, 54, 0], [26, 59, 0]]
- event 坐标: [[86, 16, 0], [126, 17, 0], [137, 18, 0], [87, 22, 0], [106, 23, 0], [95, 27, 0], [103, 27, 0], [34, 30, 0]]
- sign 坐标: [[9, 32, 0], [54, 33, 0], [4, 35, 0], [109, 39, 0], [4, 42, 0], [104, 45, 0]]

**The-Lost-Treasure-surprise.h3m** — human 色 ，main_town: {}
- pandora 坐标: [[45, 9, 0], [90, 66, 0], [37, 4, 1], [122, 10, 1], [118, 14, 1], [14, 15, 1]]
- event 坐标: [[94, 30, 1], [107, 34, 1], [23, 45, 1], [92, 48, 1], [48, 49, 1], [22, 52, 1], [44, 52, 1], [100, 61, 1]]
- sign 坐标: [[4, 77, 1], [111, 78, 1], [7, 83, 1], [126, 83, 1], [136, 86, 1], [50, 93, 1]]

## 验证证据

- h3mtxt 回读：每张 `h3mtxt <产物.h3m> <readback.json>` rc=0；再用 readback JSON 转回 h3m，gunzip 后 payload 逐字节相等（`roundtrip_md5_identical: true` ×3）。
- 旧 objects 前缀 JSON 全等 ×3（`old_objects_prefix_unchanged: true`）。
- 字段比对 JSON：`artifacts/build-report-surprise.json`（同见本目录 `build-report-surprise.json`）。
- 私有门控（`scripts/gate_mod.py`，DISPLAY=:91，WINEPREFIX=/home/nick/.wine32-h3m-gate91）：
  - 正控 `NEW_heroesportal_xied.h3m` → 列表阶段 CRASH，`Map file = NEW_heroesportal_xied.h3m`（HD_CRASH_LOG 9373 bytes），ctrl_ok=True
  - Avalon-The-Holy-Grail-surprise.h3m → 列表段无 crash (`list_crash: null`)，BEGIN 进图 (`begin_crash: null`, `begin2_crash: null`)，进程存活 `begin2_alive: True`；截图 `gate-shots/begin-Avalon-The-Holy-Grail-surprise.png`
  - Battles-of-Arcana-surprise.h3m → 列表段无 crash (`list_crash: null`)，BEGIN 进图 (`begin_crash: null`, `begin2_crash: null`)，进程存活 `begin2_alive: True`；截图 `gate-shots/begin-Battles-of-Arcana-surprise.png`
  - The-Lost-Treasure-surprise.h3m → 列表段无 crash (`list_crash: null`)，BEGIN 进图 (`begin_crash: null`, `begin2_crash: null`)，进程存活 `begin2_alive: True`；截图 `gate-shots/begin-The-Lost-Treasure-surprise.png`
  - 每次跑前清 gate91 Maps 与 HD_CRASH_LOG；结束后再次清空、wineserver -k。`all_ok: True`
  - 截图核对（vision）：`begin2-The-Lost-Treasure-surprise.png` = 地图内界面，弹出 “Finally, the campaign begins...” 提示窗、右下英雄面板 Rashka、Month 1 Week 1 Day 1，确认 BEGIN 已进图。
- 局限如实：游戏内 Pandora 盒守卫战斗/奖励数值与 EVENT 触发效果未逐一实玩验证；仅证明列表段与 BEGIN 进图不崩。

## 交付路径

- `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586/modmaps/2026-12-19-surprise/Avalon-The-Holy-Grail-surprise.h3m`（md5 `165b32897fab8448556668d5fc113e81`）；session 副本 `/home/nick/.gopi/sessions/01a28c8e-201c-7873-bf49-69047e21e586/artifacts/modmaps/Avalon-The-Holy-Grail-surprise.h3m`
- `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586/modmaps/2026-12-19-surprise/Battles-of-Arcana-surprise.h3m`（md5 `02ca3a6bd902fb355ff3e8206bfc0fee`）；session 副本 `/home/nick/.gopi/sessions/01a28c8e-201c-7873-bf49-69047e21e586/artifacts/modmaps/Battles-of-Arcana-surprise.h3m`
- `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586/modmaps/2026-12-19-surprise/The-Lost-Treasure-surprise.h3m`（md5 `eefd2a6e603dee17e9e48aa0a1f39415`）；session 副本 `/home/nick/.gopi/sessions/01a28c8e-201c-7873-bf49-69047e21e586/artifacts/modmaps/The-Lost-Treasure-surprise.h3m`
- 脚本: `modmaps/2026-12-19-surprise/scripts/build_mod.py`、`scripts/gate_mod.py`
- 报告 JSON: `modmaps/2026-12-19-surprise/build-report-surprise.json`、`gate-result-surprise.json`
- 截图/log: `modmaps/2026-12-19-surprise/gate-shots/`

## Completed

- 3 张 XL 经典地图「意外之喜」改图完成并提交（`aa9d250`）：每张 +6 guardian Pandora、+8 奖励 EVENT、+6 SIGN、+3 timed_events、+3 rumors，旧 objects 前缀逐项不变。
- 修复 clone 通道交付 build 门被挡的问题（commit `9012529`）：
  - 根因：delivery 的声明 build 命令是 `cmake -S . -B build-native && cmake --build build-native --target h3mtxt`，host 是 `/usr/bin/cmake` 3.22.1 / g++ 12.3；ground 的 master 与 `origin/master`（`9079975`）一致，其 `CMakeLists.txt:1` 为 `cmake_minimum_required(VERSION 4.0)`，且缺 GCC 12/13 兼容补丁（`static_assert(false)` 非依赖型、成员 `consteval` 先用后定义、成员特化顺序）。
  - 修法：把 fork 既有 GCC-13 提交 `4267fe2` + `69694f7` 的源码补丁原样应用到 ground 并提交（CMake 4.0→3.22；`ObjectPropertiesVariant.h` 移到命名空间级 `consteval`；`H3JsonReaderBase.h/.cpp`、`H3MJsonReader.h`、`H3MReader.h` 顺序/依赖断言；12 个 reader/writer 文件用新增的 `Map/Utils/DependentFalse.h`；并带入 `tools/edit_map.py`、`tests/native_roundtrip.sh`、`.gitignore`）。
  - ground 工作树中 `src/h3mtxt/thirdparty/{jsoncpp,zlib,zstr}` 已从 fork 工作树补齐（gitlink 路径，不提交内容）。
  - 验证：在 ground 实测 `cmake -S . -B build-native` 配置成功、`cmake --build build-native --target h3mtxt -j8` exit=0，产出 `build-native/src/h3mtxt/h3mtxt`（5297424 bytes）。

## Files

- `modmaps/2026-12-19-surprise/Avalon-The-Holy-Grail-surprise.h3m`
- `modmaps/2026-12-19-surprise/Battles-of-Arcana-surprise.h3m`
- `modmaps/2026-12-19-surprise/The-Lost-Treasure-surprise.h3m`
- `modmaps/2026-12-19-surprise/REPORT.md`、`build-report-surprise.json`、`gate-result-surprise.json`
- `modmaps/2026-12-19-surprise/scripts/build_mod.py`、`scripts/gate_mod.py`
- `modmaps/2026-12-19-surprise/gate-shots/`（列表与 BEGIN 截图、gwine/gate log）
- 构建修复（commit `9012529`）：`CMakeLists.txt`、`src/h3mtxt/Map/ObjectPropertiesVariant.h`、`src/h3mtxt/Map/Utils/DependentFalse.h`、`src/h3mtxt/H3JsonReader/...`（H3JsonReaderBase.h/.cpp、H3MJsonReader.h、readStartingBonus.cpp、readStartingOptions.cpp、readLossCondition.cpp、readQuest.cpp、readReward.cpp、readVictoryCondition.cpp）、`src/h3mtxt/H3JsonWriter/...`（writeStartingBonus.cpp、writeStartingOptions.cpp、writeLossCondition.cpp、writeQuest.cpp、writeReward.cpp、writeVictoryCondition.cpp）、`src/h3mtxt/H3Reader/H3MReader/H3MReader.h`、`src/h3mtxt/Medea/JsonWriterImpl.h`、`.gitignore`、`tools/edit_map.py`、`tools/README.md`、`tests/native_roundtrip.sh`

## Verification

- 3 张图 h3mtxt 回读 rc=0、往返 payload md5 一致 ×3；旧 objects 前缀 JSON 全等 ×3；main_town ±1 撞位 0。
- 私有门控（`:91` + `/home/nick/.wine32-h3m-gate91`）：3 张图列表段无 crash、BEGIN 进图不崩、进程存活；正控崩溃复现；收尾已清 maps、wineserver -k。
- 构建门实测（ground `/home/nick/workspace/01a28c8e-201c-7873-bf49-69047e21e586`，CMake 3.22.1 + g++ 12.3.0）：`cmake -S . -B build-native` → Configuring done / Generating done；`cmake --build build-native --target h3mtxt -j8` → exit 0；`build-native/src/h3mtxt/h3mtxt` 生成（5297424 bytes）。
- `git status --porcelain` 干净（build-native 已 gitignore）。

## Not Done

- 未在游戏内实玩验证 Pandora 盒守卫战斗/奖励数值与 EVENT 触发效果（只证明列表与 BEGIN 进图不崩）。
- thirdparty 子模块内容未提交进仓库（仍是 gitlink）；ground 工作树磁盘上已补齐，若交付换到不含这些内容的目录，build 仍需先补齐子模块。
- `tests/thirdparty/Catch2`、`examples/Minimap/src/thirdparty/lodepng` 未初始化（build 门只构建 `h3mtxt` 目标，不需要它们）。
