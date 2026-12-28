# H3 开局经验预搜索 v1 — 报告（Build Explorer + 数据底座）

工作树：`/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943`（clone 通道，分支 `master`）

## 1. 交付物与 md5

| 文件（绝对路径） | bytes | md5 |
|---|---:|---|
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/extract.py` | 28750 | `2ecb13469387da7d701af407fc88181b` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/simulate.py` | 14386 | `4138a2995c66abbf188d39e2e0a8cd7e` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/gen_experience_table.py` | 8964 | `3acc0f9bd7b61f14b3cc76a1c3b83765` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/verify_3factions.py` | 9923 | `1158d2a3d1be98dc9b1ba8b3758a976f` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/tests/test_build_explorer.py` | 4338 | `4927aee5bd837a62f6e8cbd9c3ca6b44` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/README.md` | 3373 | `d607fefb21eb8efd9b71866daaa8ba05` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/h3_buildings.json` | 178710 | `0376a355e5b7374ddc781fd1e41d2310` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/h3_buildings.tsv` | 34359 | `720312dae549b1b66c486bcde827590d` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/h3_creatures.json` | 57131 | `e99a5648eba705b0733b3cf1d5ba73f9` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/h3_creatures.tsv` | 14293 | `5c407dc3f681ae2746f6920476769794` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/extract_meta.json` | 4506 | `ceabd00157b138df7e597f3018436658` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/verify_3factions.json` | 12858 | `b81d0e1562bde479b7745c69578f9146` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/tools/build_explorer/data/verify_3factions.md` | 7745 | `45da0d8fb13c8342b0cf96d1384f0b58` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/reports/2026-12-28-h3-opening-experience-table.md` | 4618 | `d6f74a1c216966f61bd45f1905cc1dcd` |
| `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/reports/2026-12-28-h3-opening-experience-table.tsv` | 4259 | `e8e72fea92e3c567ef25cf3e5ed58cf9` |

（本报告自身：`/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943/reports/2026-12-28-h3-opening-build-explorer-report.md`，提交后的 md5 见下文「交付」段与会话记录。）

数据规模：9 族 343 条建筑（每族 14 条住宅 = 7 级 × 基础/升级，另有通用/特色建筑），
9 族 126 条兵种（14×9）。

## 2. 数据源（全部只读）

- VCMI 配置：`/home/nick/workspace/vcmi-install/share/vcmi/config/` 下的
  `factions/*.json`、`creatures/*.json`、`buildingsLibrary.json`、`gameConfig.json`、
  `difficulty.json`（含 `//` 注释与尾随逗号 —— `extract.py` 里
  `strip_json_comments()` + `_strip_trailing_commas()` 容忍解析）。
- wiki 离线镜像：`/home/nick/diabloforum/hero3/<Fac>_creature_dwellings`（住宅成本表，
  资源图标+数字）、`Fort`、`Village_Hall`、`Mage_Guild`、`Tavern`、`Blacksmith`、
  `Marketplace`、`Resource_Silo`、`Library`、`Necromancy_Amplifier`、`Stables`、`Mine`。
- wiki-kb 纯文本：`/home/nick/workspace/h3m-i18n/wiki-kb/pages/*.md`（行号核对用）。
- 兵种数值：`tools/battlesim/creatures-by-id.json`（同源 wiki 抓取，id 与 VCMI index 对齐）。

每个源文件的绝对路径 + md5 + 字节数记录在
`tools/build_explorer/data/extract_meta.json` 的 `sources` 字段。

## 3. 实跑输出

### 3.1 抽数据 + 3 族核对 + 回归测试

```
$ cd /home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943
$ python3 tools/build_explorer/extract.py
buildings.json: 343 buildings, 9 factions
creatures.json: 126 creatures
common cost check errors: 0

$ python3 tools/build_explorer/verify_3factions.py
checks 16  match 16  mismatch 0

$ python3 tools/build_explorer/tests/test_build_explorer.py
test_archer_nomagic_day8 (__main__.TestBuildExplorer) ... ok
test_cavalier_woodrich_day10 (__main__.TestBuildExplorer) ... ok
test_data_integrity (__main__.TestBuildExplorer) ... ok
test_dwelling_needs_fort_chain (__main__.TestBuildExplorer) ... ok
test_economy_never_slower (__main__.TestBuildExplorer) ... ok
test_one_build_per_day (__main__.TestBuildExplorer) ... ok
----------------------------------------------------------------------
Ran 6 tests in 0.074s
OK
```

### 3.2 Castle 三条验收情景（真实命令 + 真实输出）

```
$ python3 tools/build_explorer/simulate.py --faction castle --target angel
faction=castle target=angel dwelling=dwellingLvl7
start: wood=20 ore=20 mercury=10 sulfur=10 crystal=10 gems=10 gold=20000
mines: wood=1 ore=1 mercury=1 sulfur=1 crystal=1 gems=1 gold=1  -> /day wood=2 ore=2 mercury=1 sulfur=1 crystal=1 gems=1 gold=1000
EARLIEST DAY: 13   (11 buildings, 1/day cap)
  day  1  tavern            cost[wood=5 gold=500]
  day  2  townHall          cost[gold=2500]
  day  3  marketplace       cost[wood=5 gold=500]
  day  4  resourceSilo      cost[ore=5 gold=5000]
  day  7  blacksmith        cost[wood=5 gold=1000]
  day  8  mageGuild1        cost[wood=5 ore=5 gold=2000]
  day  9  fort              cost[wood=20 ore=20 gold=5000]
  day 10  dwellingLvl1      cost[ore=10 gold=500]
  day 11  dwellingLvl4      cost[ore=5 gold=2000]
  day 12  dwellingLvl5      cost[wood=5 ore=5 mercury=2 sulfur=2 crystal=2 gems=2 gold=3000]
  day 13  dwellingLvl7      cost[mercury=10 sulfur=10 crystal=10 gems=10 gold=20000]
  left after build: wood=8 ore=3 mercury=10 sulfur=10 crystal=10 gems=10 gold=1500
```

```
$ python3 tools/build_explorer/simulate.py --faction castle --target cavalier \
    --resources "gold=20000,wood=80,ore=20,mercury=10,sulfur=10,crystal=10,gems=10"
faction=castle target=cavalier dwelling=dwellingLvl6
start: wood=80 ore=20 mercury=10 sulfur=10 crystal=10 gems=10 gold=20000
mines: wood=1 ore=1 mercury=1 sulfur=1 crystal=1 gems=1 gold=1  -> /day wood=2 ore=2 mercury=1 sulfur=1 crystal=1 gems=1 gold=1000
EARLIEST DAY: 10   (8 buildings, 1/day cap)
  day  1  marketplace       cost[wood=5 gold=500]
  day  2  resourceSilo      cost[ore=5 gold=5000]
  day  5  blacksmith        cost[wood=5 gold=1000]
  day  6  fort              cost[wood=20 ore=20 gold=5000]
  day  7  dwellingLvl1      cost[ore=10 gold=500]
  day  8  dwellingLvl4      cost[ore=5 gold=2000]
  day  9  special2          cost[wood=10 gold=2000]
  day 10  dwellingLvl6      cost[wood=20 gold=5000]
  left after build: wood=46 ore=6 mercury=19 sulfur=19 crystal=19 gems=19 gold=12500
```

```
$ python3 tools/build_explorer/simulate.py --faction castle --target archer \
    --resources "gold=20000,wood=20,ore=20,mercury=0,sulfur=0,crystal=0,gems=0"
faction=castle target=archer dwelling=dwellingLvl2
start: wood=20 ore=20 mercury=0 sulfur=0 crystal=0 gems=0 gold=20000
mines: wood=1 ore=1 mercury=1 sulfur=1 crystal=1 gems=1 gold=1  -> /day wood=2 ore=2 mercury=1 sulfur=1 crystal=1 gems=1 gold=1000
EARLIEST DAY: 8   (5 buildings, 1/day cap)
  day  1  marketplace       cost[wood=5 gold=500]
  day  2  resourceSilo      cost[ore=5 gold=5000]
  day  6  fort              cost[wood=20 ore=20 gold=5000]
  day  7  dwellingLvl1      cost[ore=10 gold=500]
  day  8  dwellingLvl2      cost[wood=5 ore=5 gold=1000]
  left after build: wood=10 ore=0 mercury=7 sulfur=7 crystal=7 gems=7 gold=18500
```

### 3.3 9 族「资源情景 → 推荐路线」经验表（生成命令的输出摘要）

`python3 tools/build_explorer/gen_experience_table.py` 生成
`reports/2026-12-28-h3-opening-experience-table.md`（人读）+ `.tsv`（13 行：表头 + 3 条
Castle 情景 + 9 族 generic + 1 条 Castle generic）。

| 情景 | 族 | 目标 7 级兵 | 最早天数 | 建造数 |
|---|---|---|---:|---:|
| castle_angel_initial | Castle | angel | 13 | 11 |
| castle_cavalier_woodrich | Castle | cavalier | 10 | 8 |
| castle_archer_nomagic | Castle | archer | 8 | 5 |
| castle_generic_l7 | Castle | angel | 13 | 11 |
| rampart_generic_l7 | Rampart | greenDragon | 25 | 9 |
| tower_generic_l7 | Tower | giant | 26 | 9 |
| inferno_generic_l7 | Inferno | devil | 21 | 8 |
| necropolis_generic_l7 | Necropolis | boneDragon | 18 | 10 |
| dungeon_generic_l7 | Dungeon | redDragon | 27 | 10 |
| stronghold_generic_l7 | Stronghold | behemoth | 13 | 7 |
| fortress_generic_l7 | Fortress | hydra | 20 | 9 |
| conflux_generic_l7 | Conflux | firebird | 26 | 9 |

## 4. 抽查 3 条与 wiki 原文一致

全量核对（16 项，Castle / Tower / Necropolis）见
`tools/build_explorer/data/verify_3factions.md`（删了导航区首现，取表体行号）。
摘 3 条：

| 项 | 抽出值 | wiki-kb 行号 + 原文 |
|---|---|---|
| Castle `dwellingLvl7` (Portal of Glory) 成本 | `{mercury:10, sulfur:10, crystal:10, gems:10, gold:20000}` | `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Castle_creature_dwellings.md` L126-134：`126: Portal of Glory` / `127: 10` / `128: 10` / `129: 10` / `130: 10` / `131: 20000` / `132: • Monastery` / `133: Angel` / `134: 1` |
| Tower `dwellingUpLvl7` (Upg. Cloud Temple) 成本 | `{wood:5, ore:5, gems:30, gold:25000}` | `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Tower_creature_dwellings.md` L141-147：`141: Upg. Cloud Temple` / `142: 5` / `143: 5` / `144: 30` / `145: 25000` / `146: • Cloud Temple` / `147: Titan` |
| Necropolis `dwellingLvl7` (Dragon Vault) 成本 | `{wood:5, ore:5, mercury:5, sulfur:5, crystal:5, gems:5, gold:10000}` | `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Necropolis_creature_dwellings.md` L129-139：`129: Dragon Vault`、`130-135: 5 5 5 5 5 5`、`136: 10000`、`137: • Hall of Darkness`、`138: Bone Dragon`、`139: 1` |

（Castle_creature_dwellings.md 是 table 转行文本；资源顺序由 HTML 里 `<img alt="Wood">`
等图标标签决定 —— 核对脚本同时记录了 HTML 行号，如 Castle Portal of Glory 在
`/home/nick/diabloforum/hero3/Castle_creature_dwellings` L156。）

## 5. 恢复路径（可复现）

```bash
cd /home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943
python3 tools/build_explorer/extract.py
python3 tools/build_explorer/verify_3factions.py
python3 tools/build_explorer/tests/test_build_explorer.py
python3 tools/build_explorer/gen_experience_table.py
```

## 6. 诚实边界（未做项）

1. **只建模「建筑 + 资源」**：不含英雄拾取、事件、宝物、市场换资源、招募花销
   （「住宅建成」= 可建，不等于买得起兵）。
2. **矿场假设理想化**：默认每类矿各 1 座（`--mines` 可改）。真实地图开局通常只有
   金矿/木矿，且矿场需要占（战斗）。
3. **每日 1 座上限按 VCMI 默认**（`gameConfig.json` `buildingsPerTurnCap = 1`）；
   未建模 Capitol 全图唯一、外部住宅、地图地形/移动/英雄行动。
4. **族特色建筑只在进入目标前提链时建模**（Castle Stables / Tower Library /
   Necropolis Necromancy Amplifier / Fortress Resource Silo 等）；其余特色建筑
   （Lighthouse、Shipyard、horde 建筑、grail 等）未纳入经济搜索。
5. **兵种特殊能力**字段来自 `tools/battlesim/creatures-by-id.json`（字符串数组），
   未做规则化（如「攻击力/防御力/伤害」已结构化，但『Hates devils』只是文本）。
6. **残差**：`tower` 的 `special2`、`castle` 的 `special3`、`inferno` 的 `special3`
   等无成本记录的特色建筑在 `h3_buildings.json` 里 `cost` 为空 `{}`（VCMI 也不含
   成本；wiki 无独立页面成本），未参与搜索。
7. **9 族 generic 的最早天数**里部分族出现大量「空转日」（如 Rampart d17 才动工）：
   这是模型只买「可买的最便宜经济建筑」、把金币留到后面买 fort 的结果，是「最早
   天数」这个目标函数下的合法解，不一定是最自然的打法（未做「最小空转日」的
   备选排序；simulate.py 里候选路径排序是「步骤最少 → 余量最大」）。
8. **不碰 gopi 仓、不改 tools/battlesim 与 tools/vcmi_quickbattle 的测试、不推 gh**：
   全部写入只在 `/home/nick/workspace/01a2ba32-8a44-72a5-b9e2-0daac06c1943`。
