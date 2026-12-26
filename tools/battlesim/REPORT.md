# battlesim — demo 报告（4 张地图的第 1 天平衡估算）

工具：`tools/battlesim/battlesim.py`（quick battle）+ `tools/battlesim/day1sim.py`
（h3mtxt JSON → 第 1 天可达/战斗/实力）。口径与局限见 `tools/battlesim/README.md`。
本报告里的数字全部可由 `demo/*.day1.json` 复算。

## 0. 数据与复现

| 地图 | 来源 h3m | md5 | h3mtxt JSON（证据目录） | day1 输出 |
|---|---|---|---|---|
| The Unnamed | `/home/nick/diabloforum/maps/2026-12-15/The Unnamed.h3m`（RoE 0x0E，gzip） | `4f5fd1e0d92d0d1fb0ea347bd939deb0` | `evidence/maps/The Unnamed.json` | `tools/battlesim/demo/The_Unnamed.day1.json` |
| Unnamed dispute | `/home/nick/diabloforum/maps/2026-12-17/Unnamed dispute.h3m`（SoD 0x1C） | `77b9f00a5d407206a2b5473bd418aa60` | `evidence/maps/Unnamed dispute.json` | `tools/battlesim/demo/Unnamed_dispute.day1.json` |
| Illuminati (= map_3957) | `/home/nick/diabloforum/maps/2026-12-21/Illuminati.h3m`（SoD 0x1C） | `3dea617ec63d7eb690a00706678d8fa0` | `evidence/maps/Illuminati.json` | `tools/battlesim/demo/Illuminati.day1.json` |
| Ocean Lands | `~/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps/Ocean Lands.h3m`（RoE 0x0E，gzip） | `25f926422894541ddf7692a7417cb4cf` | `evidence/maps/Ocean Lands.json` | `tools/battlesim/demo/Ocean_Lands.day1.json` |

- 证据目录：`/home/nick/.gopi/sessions/01a2b3d5-5aee-75db-89d6-4e99c54790d8/evidence/maps/`
- 导出用的 h3mtxt 1.0.10 二进制：`/home/nick/workspace/h3m-i18n/CRASH-DEBUG-PROJECT/tools/h3mtxt`。
  **工具链注意**：本 ground 的 `h3mtxt-fork/build-native/src/h3mtxt/h3mtxt` 对两
  张 RoE (0x0E) 图报 `H3MReader: invalid MapFormat`（该构建早于 RoE 支持），
  而带 RoE 支持的 1.0.10 构建能正常导出；`The Unnamed` / `Ocean Lands` 两张
  是 gzip 压缩包，需先 `gzip -dc` 解出一层再喂给 h3mtxt。
- 重新生成 demo：
  ```bash
  cd /home/nick/workspace/01a2b3d5-5aee-75db-89d6-4e99c54790d8
  for m in "The Unnamed" "Unnamed dispute" "Illuminati" "Ocean Lands"; do
    python3 tools/battlesim/day1sim.py "/home/nick/.gopi/sessions/01a2b3d5-5aee-75db-89d6-4e99c54790d8/evidence/maps/$m.json" \
      --out "tools/battlesim/demo/$(echo $m | tr ' ' '_').day1.json"
  done
  python3 tools/battlesim/build_demo_summary.py
  ```
- 自检：
  ```bash
  python3 tools/battlesim/battlesim.py                     # 3 个手算样例
  python3 tools/battlesim/tests/test_battlesim.py          # 13 tests
  python3 tools/battlesim/tests/test_day1sim.py            # 4 tests
  ```
  实测：`battlesim.py` 输出
  `10 Archangel vs 100 Halberdier rounds=1 winner=A A=10 B=0 OK`、
  `10 Archer vs 40 Pikeman rounds=5 winner=B A=0 B=30 OK`、
  `20 Titan vs 20 Black Dragon rounds=10 winner=A A=1 B=0 OK`；
  test_battlesim 13 tests OK；test_day1sim 4 tests OK。

## 1. 手算样例（验收）

| 样例 | 手算 | 实测输出 |
|---|---|---|
| 10 Archangel vs 100 Halberdier | `10×50=500`; `ADD=30−5=25` → `1+0.05×25=2.25`; `500×2.25=1125 ≥ 100×10=1000` → 一轮全灭 | `winner=A, rounds=1, aliveA=10, aliveB=0` |
| 10 Archer vs 40 Pikeman | 射手边射边退；射程>10 减半；Pikeman 近战后 Archer 近战惩罚 0.5 最终 B 胜剩 30 | `winner=B, rounds=5, aliveA=0, aliveB=30` |
| 20 Titan vs 20 Black Dragon | 双方速度 11/15，近战对打 10 轮，A 剩 1（`use_hate=False`） | `winner=A, rounds=10, aliveA=1, aliveB=0` |

补充：`use_hate=True`（维基 I5 hate +0.50）下 Titan vs Black Dragon 变为
`winner=B, aliveA=0`（tests 里有断言）——说明 hate 已做成可切换接口。

## 2. 四张地图第 1 天结果（`demo/summary.json`）

| 地图 | 玩家（英雄 / 等级 / 攻防） | 起始部队（期望） | 移动点 | 可达格 | 可达城 | 可达奖励物 | 首日战斗（胜/负/未知） | 实力 |
|---|---|---|---|---|---|---|---|---|
| **The Unnamed**（144×144，双层，Normal） | green（人类）The Unnamed L3 A1 D0 | Angel×1 | 2000 | 291 | 1 | 37 | 9（0/1/8） | 5142.9 |
| | red Dormo L11 A2 D2 | Devil×1 | 2000 | 317 | 1 | 24 | 17（0/0/17） | 5611.1 |
| | tan Gurits L3 A1 D1 | Horned Demon×10 | 1700 | 254 | 1 | 29 | 3（0/0/3） | 5040.0 |
| | orange Arok L3 A1 D1 | Efreet×5 | 1900 | 315 | 1 | 20 | 4（0/0/4） | 8767.5 |
| | teal Crag Hack L6 A6 D1 | Ogre×1 | 1560 | 255 | 1 | 35 | 3（0/1/2） | 486.0 |
| | pink Sandro L1 A1 D0 | Skeleton×25 + Walking Dead×4 + Wight×1 | 1500 | 193 | 1 | 20 | 1（0/1/0） | 2196.9 |
| | blue / purple（AI，`starting_hero.type=255`） | 地图无英雄对象 → RandomHero 占位（0 兵） | 1500 | 206 / 258 | 1 / 1 | 37 / 29 | 1 / 3（全 unknown） | 0 |
| **Unnamed dispute**（36×36，双层，Hard） | blue（人类）Valeska L1 A2 D2 | Archer×6+×4+×1 | 1560 | 240 | 1 | 15 | 0 | 1524.6 |
| | purple（AI）Orrin L1 A2 D2 | Pikeman×15 + Archer×4 + Griffin×1 | 1560 | 223 | 1 | 18 | 0 | 2260.5 |
| **Illuminati**（144×144，双层，Impossible） | blue（人类）Bernard L4 A3 D3 | Nomad×5 + Cavalier×2 + Champion×1 + Cavalier×2 + Nomad×5 | 1760 | 500 | 4 | 43 | 4（1/1/2） | 15334 |
| | orange（人类）Min Ding Ya Ju L3 A1 D1 | Halfling×20 + Nomad×5 + Giant×1 + Nomad×5 + Halfling×20 | 1630 | 299 | 2 | 23 | 11（1/2/8） | 10676 |
| | green（AI）Sui Zha Ge Cheng L5 A3 D3 | Angel×10 + Marksman×100 + Crusader×20 | 1700 | 303 | 1 | 37 | 4（2/1/1） | 92402 |
| | teal（AI）Sui Zha Li Kao L3 A0 D0 | Gremlin×40 + Gargoyle×15 + Golem×5 | 1500 | 152 | 1 | 57 | 10（1/6/3） | 5485 |
| | red / purple / pink（`type=255`） | 占位 RandomHero（0 兵） | 1500 | 201 / 322 / 175 | 2 / 1 / 1 | 14 / 52 / 41 | 0 / 17 / 0（全 unknown） | 0 |
| **Ocean Lands**（144×144，双层，Normal） | red（人类）Darkstorm L1 A0 D0 | Troglodyte×35 + Harpy×4 + Beholder×1 | 1560 | 154 | 1 | 14 | 0 | 3017.0 |
| | blue / green（AI，`type=255`） | 占位 RandomHero（0 兵） | 1500 | 136 / 125 | 1 / 1 | 2 / 0 | 0 | 0 |

说明：
- `未知` = 该怪物 `quantity=0`（h3m 里表示随机数量，游戏里以
  `quantity MOD 4096` 初始化），或英雄没有部队（`RandomHero` 占位）→ 标
  `winner="unknown"`，不硬编胜负。
- 首日战斗示例（`winner=A` 表示英雄方胜）：
  - Illuminati blue（Bernard，Nomad×5 + Cavalier×2 + Champion×1 + Cavalier×2 +
    Nomad×5）：5 轮胜 `creature=16 (Dwarf)`×40（`aliveA=8, aliveB=0`）；
    3 轮负 `creature=133 (Crystal Dragon)`×15（`aliveA=0, aliveB=15`）。
  - Illuminati green（Sui Zha Ge Cheng，10 大天使 + 100 神射手 + 20 十字军）
    1 轮胜 `creature=15 (Centaur Captain)`×90（`aliveA=130, aliveB=0`）和
    `creature=16 (Dwarf)`×40（`aliveA=129`）；2 轮负
    `creature=133 (Crystal Dragon)`×15（`aliveA=0, aliveB=15`）。
  - Illuminati orange（Min Ding Ya Ju，Halfling×20 + Nomad×5 + Giant×1 +
    Nomad×5 + Halfling×20）：2 轮胜 `creature=139 (Peasant)`×200（`aliveA=27`）；
    对 Peasant×600 / ×400 分别 3 轮 / 4 轮负（`aliveB=320 / 67`）。
  - Illuminati teal（Sui Zha Li Kao，Gremlin×40 + Gargoyle×15 + Golem×5）：
    3 轮胜 `creature=29 (Master Gremlin)`×49（`aliveA=33`）；负于
    `creature=41 (Titan)`×1（4 轮）、`creature=143 (Rogue)`×100（2 轮，
    `aliveB=87`）、`creature=82 (Red Dragon)`×10（2 轮）、
    `creature=141 (Mummy)`×60（3 轮，`aliveB=56`）、
    `creature=81 (Scorpicore)`×20（2 轮，`aliveB=19`）、
    `creature=116 (Gold Golem)`×30（2 轮，`aliveB=29`）。
  - The Unnamed green（The Unnamed，Angel×1）vs `creature=116 (Gold Golem)`×30：
    1 轮负（`aliveA=0, aliveB=30`）。
  - The Unnamed teal（Crag Hack，Ogre×1）vs `creature=82 (Red Dragon)`×20：
    1 轮负（`aliveA=0, aliveB=20`）。
  - The Unnamed pink（Sandro，骷髅 25+行尸 4+鬼魂 1）vs
    `creature=117 (Diamond Golem)`×15：2 轮负（`aliveA=0, aliveB=15`）。
- **Ocean Lands 结论**：red 第 1 天只能到达 154 格，且没有任何可达首日战斗；
  两个 AI 玩家没有英雄对象（`starting_hero.type=255`），可达奖励 2 / 0 — 与
  此前的 mapcheck 结论（起点被水隔死、扩张空间极小）一致。

## 3. 公式与来源（逐条，与 README 同）

维基镜像：`/home/nick/diabloforum/hero3/<页名>`；VCMI 源码：
`/home/nick/workspace/vcmi/`。

| 规则 | 取值 | 来源 |
|---|---|---|
| 主伤害公式 | `DMG_f = DMG_b × (1 + I1 + I2 + I3 + I4 + I5) × (1−R1) × (1−R2−R3) × (1−R4) × (1−R5) × (1−R6) × (1−R7) × (1−R8)`（本工具只实现 I1/I5/R1/R5，其余项为 0） | 维基 `Damage` Table 1；VCMI `lib/battle/DamageCalculator.cpp:556` `calculateDmgRange()` |
| I1 攻击差 | `0.05 × (A−D)`，A≥D | 维基 `Damage` Table 1 行 I1；VCMI `DamageCalculator.cpp:210` `getAttackSkillFactor()`；`config/gameConfig.json:606` `attackPointDamageFactor: 0.05` |
| I1 上限 | cap 4.0（+300%，ADD +60） | 维基 `Damage` §"Attack-Defense difference"；VCMI `gameConfig.json:608` `attackPointDamageFactorCap: 4.0` |
| R1 防御差 | `0.025 × (D−A)`，D≥A | 维基 `Damage` Table 1 行 R1；VCMI `DamageCalculator.cpp:322` `getDefenseSkillFactor()`；`gameConfig.json:610` `defensePointDamageFactor: 0.025` |
| R1 上限 | cap 0.70（−70%，ADD −28） | 维基 `Damage` §"Attack-Defense difference"；VCMI `gameConfig.json:612` `defensePointDamageFactorCap: 0.7` |
| I5 hate | +0.50 | 维基 `Damage` Table 1 行 I5；VCMI `DamageCalculator.cpp:288` `getAttackHateCreatureFactor()`；`config/creatures/tower.json:496` `hateBlackDragons`（val 50）、`dungeon.json:531` `hateTitans`（val 50） |
| 射程惩罚（>10 hex） | ×0.5 | 维基 `Range_penalty`；VCMI `DamageCalculator.cpp:362` `getDefenseRangePenaltiesFactor()` |
| 近战惩罚（射手） | ×0.5（除 no melee penalty） | 维基 `Melee_penalty`；VCMI 同函数 |
| no melee penalty | 兵种标志 | 维基 `Melee_penalty`（Beholder/Evil Eye、Mage/Arch Mage、Medusa/Medusa Queen、Titan、Zealot、Enchanter、Pirate/Corsair/Sea Dog）；`creatures-by-id.json` 的 `no_melee` |
| 双击 | Marksman/Grand Elf 射击两次；Crusader/Wolf Raider 近战两次（第二击在反击后） | 维基 `Double_attack`；VCMI `lib/bonuses/BonusEnum.h:52` `ADDITIONAL_ATTACK`；`config/creatures/castle.json:104`（Marksman 射击，`effectRange: ONLY_DISTANCE_FIGHT`）、`castle.json:225`（Crusader 近战）、`rampart.json:152`（Grand Elf 射击）、`stronghold.json:78`（Wolf Raider 近战） |
| 反击 | 每轮 1 次；Griffin 2 次、Royal Griffin 无限；no enemy retaliation 不吃反击 | 维基 `Retaliation`；VCMI `config/creatures/castle.json:143` `ADDITIONAL_RETALIATION` val 1（Griffin）、`:177` `UNLIMITED_RETALIATIONS`（Royal Griffin）；`BonusEnum.h:53`/`:102`/`:72` |
| 伤害基准 | `(dmg_min+dmg_max)/2` | 维基 `Damage`（取期望，非 RNG） |
| Bless | basic 最大；adv/exp 最大+1 | 维基 `Bless`；VCMI `config/spells/timed.json:351`（bless 条目起）`:366/:376/:384` `alwaysMaximumDamage` val 0/1（`ALWAYS_MAXIMUM_DAMAGE`，`BonusEnum.h:105`） |
| Curse | basic 最小；adv/exp `floor(min×0.8)−1`（下限 1） | 维基 `Curse`；VCMI `timed.json:403`（curse 条目起）`:418/:428/:436` `alwaysMinimumDamage` val 0/1（`ALWAYS_MINIMUM_DAMAGE`，`BonusEnum.h:104`）；`DamageCalculator.cpp:79` `getBaseDamageBlessCurse()` |
| Haste | basic +3 速度；adv/exp +5 | 维基 `Haste`；VCMI `timed.json:957`（haste 条目起）`:973` `STACKS_SPEED` val 3/5 |
| Slow | basic ×75%；adv/exp ×50%，向下取整 | 维基 `Slow`；VCMI `timed.json:1007`（slow 条目起）`:1023` `STACKS_SPEED` val −25/−50 `PERCENT_TO_ALL` |
| 英雄攻防 | 加到每支部队攻击/防御（进 ADD） | 维基 `Primary_skill`；`Damage` §ADD |
| 移动点基础 | 最慢速度 3→1500、4→1560、5→1630、6→1700、7→1760、8→1830、9→1900、10→1960、11+→2000 | 维基 `Movement` 表 0 |
| 地形/道路消耗 | 直 100×地形%，斜 141×地形%；Rough 125% / Sand,Snow 150% / Swamp 175%；Dirt road 75% / Gravel 65% / Cobble 50% | 维基 `Movement` 表 2 |
| Pathfinding | basic −25% / adv −50% / exp −75% 地形惩罚 | 维基 `Pathfinding` |
| 实力（Army strength） | `ΣAI × sqrt((A×0.05+1)(D×0.05+1))` | 维基 `Army_strength` |
| 阻挡位图 | `passability` 6×8，坐标=右下角格；不可走且不可交互=阻挡；`is_ground=1` 不阻挡；Water/Rock 不可走 | 本仓 `agentA-workspace/mapcheck.py` 实测口径；`doc/h3m_specification.MD` |

## 4. 口径与局限（摘要）

1. **不是游戏引擎**：不建模战术走位、阵型、地形攻防、魔法全书、士气运气、
   死亡凝视/石化/失明/吸血/复活/龙息/传送/恐惧/抗魔等特技。
2. **回合模型简化**：每轮每堆行动一次按速度排序；距离是单一标量（默认 13）；
   目标恒为最前方存活敌军；不模拟 ATB 多动、不模拟选靶 AI。
3. **伤害取期望**（`(min+max)/2`），不模拟骰子 RNG 的输赢分布。
4. **hate 默认关**（`use_hate=False`）以匹配手算样例；打开后部分对局会翻转。
5. **英雄主技能**：地图 JSON 通常无 `primary_skills`（本 4 张图均无），按职业
   初始主技能 + 等级期望加成推算；真实值是游戏随机升级结果。
6. **移动点 BFS**：不是真实寻路（无 A*/船/飞行/后勤宝物），只算"移动点够到
   哪些格"；`tiles` 不等于一次点击可达的最远路径。
7. **`quantity=0` 的怪物**：随机数量，无法算胜负，输出 `unknown`。
8. **无英雄对象的玩家**（`starting_hero.type=255`）：`RandomHero` 是 0 兵占位，
   不是可玩估算。
9. **每个玩家只算 `starting_hero` 那一位英雄**；其余英雄不参与第 1 天计算。
10. **数据来源**：离线维基 2018-2019 快照；不含 HotA 兵种/数值。
