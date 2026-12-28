# tools/build_explorer — H3 开局 Build Explorer v1

从本地数据抽 9 族建筑/兵种结构，再按「起始资源 + 矿场日收入 + 天数」求最早出某兵种的建造序列。

## 数据（`data/`）

| 文件 | 内容 |
|---|---|
| `h3_buildings.json` | 9 族 343 条建筑：`cost` / `requires` / `produce` / `wiki_page` / `kind` |
| `h3_buildings.tsv` | 同上，扁平 TSV（7 资源列 + 产物列） |
| `h3_creatures.json` | 9 族 126 条兵种：攻/防/伤/血/速/生长/造价/AI value/远程/飞行/特殊 |
| `h3_creatures.tsv` | 同上 TSV |
| `extract_meta.json` | 所有源文件的绝对路径 + md5 + 行号证据 |
| `verify_3factions.json` / `.md` | Castle / Tower / Necropolis 3 族 16 项人工核对记录（含 wiki 行号原文） |

重新生成：

```bash
python3 tools/build_explorer/extract.py          # -> data/
python3 tools/build_explorer/verify_3factions.py # -> data/verify_3factions.{json,md}
```

## 模拟器

```bash
# Castle 初始资源 -> 最早出 Angel
python3 tools/build_explorer/simulate.py --faction castle --target angel

# 木材充足 -> 最早出 Cavalier
python3 tools/build_explorer/simulate.py --faction castle --target cavalier \
    --resources "gold=20000,wood=80,ore=20,mercury=10,sulfur=10,crystal=10,gems=10"

# 无贵重资源 -> 射手线
python3 tools/build_explorer/simulate.py --faction castle --target archer \
    --resources "gold=20000,wood=20,ore=20,mercury=0,sulfur=0,crystal=0,gems=0"

# 9 族 generic 经验表
python3 tools/build_explorer/gen_experience_table.py

# 回归测试
python3 tools/build_explorer/tests/test_build_explorer.py
```

`--mines` 默认每类矿各 1 座（金/木/矿/水银/硫磺/水晶/宝石），可改
（`--mines "gold=1,wood=1,ore=1,mercury=0,sulfur=0,crystal=0,gems=0"`）。
`--no-economy` 关掉可选经济建筑（只看目标前提闭包）。

## 数据来源（只读）

- VCMI 配置：`/home/nick/workspace/vcmi-install/share/vcmi/config/`
  （`factions/*.json`、`creatures/*.json`、`buildingsLibrary.json`、
  `gameConfig.json`、`difficulty.json`；含 `//` 注释与尾随逗号，`extract.py`
  里 `strip_json_comments` + `_strip_trailing_commas` 容忍解析）
- wiki 离线镜像：`/home/nick/diabloforum/hero3/<Fac>_creature_dwellings` 等
  （建筑成本数字来自这里；`wiki-kb/pages/*.md` 是同一 wiki 的纯文本版，用于行号核对）
- 兵种数值：`tools/battlesim/creatures-by-id.json`（同源 wiki 抓取，id 与 VCMI index 对齐）

## 口径（诚实边界）

- 每日建造上限 1 座（VCMI `gameConfig.json` `settings.towns.buildingsPerTurnCap = 1`）。
- 第 1 天只有起始资源（`difficulty.json` 的 `human.knight` = Normal），第 2 天起每天
  开头先收日收入（最高等级大厅 + 资源塔 + 矿场）再建 1 座。
- 不建模：英雄拾取/事件/宝物/市场换资源/招募花销（「可建」≠「买得起兵」）；
  Capitol 全图唯一；外部住宅；地图地形/移动。
- 每类矿各 1 座是理想化假设；真实地图的开局矿常只有金矿 + 木矿。
- 可选经济建筑＝产资源/金币的建筑及其前提（Town Hall 链、Marketplace、
  Resource Silo、Tavern、Blacksmith、Mage Guild 1）；族特色建筑只有进了
  目标前提链才建模（Castle Stables / Tower Library / Necropolis Necromancy Amplifier）。
