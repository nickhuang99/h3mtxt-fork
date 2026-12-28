# H3 开局经验表：资源情景 → 推荐路线（Build Explorer v1）

生成：`python3 tools/build_explorer/gen_experience_table.py` · 数据：`tools/build_explorer/data/h3_buildings.json` + `h3_creatures.json` · 模拟器：`tools/build_explorer/simulate.py`

**口径**：每日建造上限 1 座（VCMI `gameConfig.json` `settings.towns.buildingsPerTurnCap = 1`）；第 1 天只有起始资源，第 2 天起每天开头先收日收入（大厅/资源塔 + 矿场）再建；起始资源取自 VCMI `difficulty.json` 的 `human.knight`（Normal：金 20000，木/矿各 20，水银/硫磺/水晶/宝石各 10）；矿场日收入取自 wiki `Mine` 页（金 1000、木 2、矿 2、四魔各 1）。

## 一、Castle 三条路（验收情景）

| # | 情景 | 目标兵种 | 最早天数 | 建造序列 |
|---|---|---|---|---|
| castle_angel_initial | Castle 初始资源（Normal/knight，20000 金 / 木20 / 矿20 / 四魔各10；每类矿各1座） | angel | **第 13 天** | d1:tavern → d2:townHall → d3:marketplace → d4:resourceSilo → d7:blacksmith → d8:mageGuild1 → d9:fort → d10:Guardhouse → d11:Barracks → d12:Monastery → d13:Portal of Glory |
| castle_cavalier_woodrich | Castle 木材充足（木 80，其余同 Normal；每类矿各1座） | cavalier | **第 10 天** | d1:marketplace → d2:resourceSilo → d5:blacksmith → d6:fort → d7:Guardhouse → d8:Barracks → d9:Stables → d10:Training Grounds |
| castle_archer_nomagic | Castle 无贵重资源（金20000 / 木20 / 矿20；四魔=0；每类矿各1座） | archer | **第 8 天** | d1:marketplace → d2:resourceSilo → d6:fort → d7:Guardhouse → d8:Archers' Tower |

## 二、9 族 generic（初始资源 + 每类矿各 1 座 → 7 级基础兵）

| 族 | 目标 7 级兵 | 最早天数 | 建造数 | 建造序列 |
|---|---|---|---|---|
| Castle | angel | **第 13 天** | 11 | d1:tavern → d2:townHall → d3:marketplace → d4:resourceSilo → d7:blacksmith → d8:mageGuild1 → d9:fort → d10:Guardhouse → d11:Barracks → d12:Monastery → d13:Portal of Glory |
| Rampart | greenDragon | **第 25 天** | 9 | d17:fort → d18:Centaur Stables → d19:Homestead → d20:Enchanted Spring → d21:Dendroid Arches → d22:Unicorn Glade → d23:mageGuild1 → d24:mageGuild2 → d25:Dragon Cliffs |
| Tower | giant | **第 26 天** | 9 | d18:fort → d19:Workshop → d20:Parapet → d21:Golem Factory → d22:mageGuild1 → d23:Mage Tower → d24:Altar of Wishes → d25:Golden Pavilion → d26:Cloud Temple |
| Inferno | devil | **第 21 天** | 8 | d14:fort → d15:Imp Crucible → d16:Hall of Sins → d17:Demon Gate → d18:Hell Hole → d19:mageGuild1 → d20:Fire Lake → d21:Forsaken Palace |
| Necropolis | boneDragon | **第 18 天** | 10 | d1:marketplace → d2:resourceSilo → d11:fort → d12:Cursed Temple → d13:Graveyard → d14:Estate → d15:mageGuild1 → d16:Mausoleum → d17:Hall of Darkness → d18:Dragon Vault |
| Dungeon | redDragon | **第 27 天** | 10 | d18:fort → d19:Warren → d20:Harpy Loft → d21:Pillar of Eyes → d22:Chapel of Stilled Voices → d23:Labyrinth → d24:Manticore Lair → d25:mageGuild1 → d26:mageGuild2 → d27:Dragon Cave |
| Stronghold | behemoth | **第 13 天** | 7 | d1:marketplace → d2:resourceSilo → d9:fort → d10:Goblin Barracks → d11:Wolf Pen → d12:Cliff Nest → d13:Behemoth Lair |
| Fortress | hydra | **第 20 天** | 9 | d1:marketplace → d2:resourceSilo → d14:fort → d15:Gnoll Hut → d16:Lizard Den → d17:Serpent Fly Hive → d18:Basilisk Pit → d19:Wyvern Nest → d20:Hydra Pond |
| Conflux | firebird | **第 26 天** | 9 | d18:fort → d19:Magic Lantern → d20:mageGuild1 → d21:Altar of Air → d22:Altar of Water → d23:Altar of Fire → d24:Altar of Earth → d25:Altar of Thought → d26:Pyre |

## 三、TSV

`reports/2026-12-28-h3-opening-experience-table.tsv`（列：scenario_id, faction, target_creature, target_dwelling, start_gold, start_wood, start_ore, start_mercury, start_sulfur, start_crystal, start_gems, mines, earliest_day, buildings_count, route, scenario）

## 四、诚实边界

- 只建模「建筑 + 资源」：不含英雄拾取、事件、宝物、市场换资源、招募花销（出 7 级兵『可建』≠ 买得起兵）。
- 每类矿各 1 座是理想化假设（真实地图不保证开局有全部 7 类矿）。
- 每日 1 座上限按 VCMI 默认；部分 H3 规则/Town 特例（如 Capitol 全图唯一）未建模。
- 特殊建筑（如 Castle 的 Stables、Tower 的 Library）进了前提链时才建模；其余特色建筑未纳入经济搜索。
