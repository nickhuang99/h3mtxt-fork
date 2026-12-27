# tools/battlesim — quick battle + day-1 strength estimator (zero dependency, pure Python)

用于 h3m 地图（改图 / 翻译交付）的**平衡测算**：给定参战部队，按
《Heroes of Might and Magic III》维基数值与规则做一场"快速战斗"（quick
battle）的确定性估算；再读 h3mtxt 导出的地图 JSON，给出每个玩家第 1 天的
移动点可达范围、可拿资源 / 可占城 / 可发起战斗的清单，并对首日每场
"英雄部队 vs 怪物 / 守军"调 `quick_battle` 出胜负与残兵。

> 这是**平衡参考模型的估算**，不是游戏引擎。口径与局限见文末，必读。

## 文件

| 文件 | 作用 |
|---|---|
| `battlesim.py` | `quick_battle()` —— 伤害公式、远近战/射程惩罚、反击、双击、英雄攻防、可选 Haste/Slow/Bless/Curse |
| `day1sim.py` | h3mtxt 地图 JSON → 移动点 BFS 第 1 天可达 + 资源/城/战斗列表 + 每场 quick_battle + 各玩家实力 |
| `extract_creatures.py` | 从本地 H3 维基 HTML 镜像 + `CreatureType.h` 抽取 `creatures-by-id.json`（141 个 CreatureType 0..144） |
| `extract_heroes.py` | 从维基英雄页 + `Hero_class` 页抽取 `heroes-by-id.json`（155 个 HeroType：初始主技能、默认起始部队） |
| `creatures-by-id.json` | 兵种表（数值来自维基各兵种页 "Statistics" 框） |
| `heroes-by-id.json` | 英雄表（初始主技能来自维基 `Hero_class`；起始部队范围来自各英雄页） |
| `demo/*.day1.json` | 4 张地图的 `day1sim.py` 完整输出（见 `demo/summary.json` 摘要） |
| `tests/test_battlesim.py` | 手算样例 + 规则单元测试 |
| `tests/test_day1sim.py` | 合成小图 + demo 文件存在性测试 |
| `aisim.py` | **AI 玩家层**：读 h3mtxt JSON，按玩家（人类/AI）做 N 天粗粒度推进（多英雄、builder/explorer/fighter 三角色、难度雇佣上限），战斗走 `quick_battle`，出每日实力/事件与 `dead_end` / `likely_human_loss` / `balanced_unknown` 判定 |
| `scan_xl.py` | 批量跑 h3m（自动解 gzip 的 RoE 图）→ aisim → 判定 TSV（列见 `reports/2026-12-27-balance-scan.tsv`） |
| `compare_feedback.py` | 判定 TSV vs 玩家反馈 CSV 的对比（agree/disagree/missing） |
| `feedback/` | `README.md`（对比机制与调参流程）、`feedback.csv`（待填）、`feedback-template.csv`、`TODO-feedback.md` |
| `tests/test_aisim.py` | aisim / compare_feedback 单元测试 |

## 运行

```bash
cd /home/nick/workspace/01a2b3d5-5aee-75db-89d6-4e99c54790d8

# 1) 重建兵种表 / 英雄表（需要本地维基镜像）
python3 tools/battlesim/extract_creatures.py
python3 tools/battlesim/extract_heroes.py

# 2) 自检（含 3 个手算样例）
python3 tools/battlesim/battlesim.py
python3 tools/battlesim/tests/test_battlesim.py
python3 tools/battlesim/tests/test_day1sim.py

# 3) 导出地图 JSON（h3mtxt 1.0.10），再跑 day1sim
#    注：本机 h3mtxt 的二进制造于「支持 RoE(0x0E) 的 roe-support 分支之前」的构建
#    或 RoE 分支的构建均可读 0x0E；若报 `H3MReader: invalid MapFormat`，
#    用带 RoE 支持的二进制（见报告 §工具链）。
H3MTXT=/path/to/h3mtxt
$H3MTXT "map.h3m" /tmp/map.json
python3 tools/battlesim/day1sim.py /tmp/map.json --out out.json
python3 tools/battlesim/day1sim.py /tmp/map.json --json
```

`day1sim.py` 直接读 h3mtxt 的 JSON（含 `// 注释`，读时剥离；剥离器是
字符级状态机，不会破坏字符串里的 `//`）。

## quick_battle API

```python
import battlesim
r = battlesim.quick_battle(
    [(13, 10)],            # side A: [(creature_id_or_name, quantity)]
    [(1, 100)],            # side B
    dist=13,               # 起始六角距离（默认 13）
    rounds=50,             # 轮数上限
    heroA={"attack": 2, "defense": 2},   # 英雄主技能加成
    heroB=None,
    spellsA={"haste": "basic", "bless": "expert"},  # 可选
    spellsB={"slow": "advanced", "curse": "basic"},
    use_hate=False,        # 是否启用维基 I5 的 hate +50%
    verbose=False,
)
# -> {'winner': 'A'|'B'|'mutual'|'timeout', 'rounds': int,
#     'aliveA': int, 'aliveB': int, 'stacksA': [{"id": int, "name": str, "qty": int, "hp": float}], 'stacksB': [{"id": int, "name": str, "qty": int, "hp": float}]}
```

- `creature_id` 是 h3mtxt `CreatureType` 枚举值（0..144，见
  `src/h3mtxt/Map/Constants/CreatureType.h`）；也接受维基兵种名。
- 3 个手算样例（epic 验收）：
  - `10 Archangel vs 100 Halberdier` → 1 轮，A 全存活，B 全灭（`winner='A', aliveA=10, aliveB=0`）
  - `10 Archer vs 40 Pikeman` → B 胜，B 剩 30（`winner='B', aliveA=0, aliveB=30`）
  - `20 Titan vs 20 Black Dragon` → 10 轮，A 剩 1（`winner='A', rounds=10, aliveA=1, aliveB=0`，`use_hate=False`）
- `use_hate=True` 会把 `20 Titan vs 20 Black Dragon` 翻成 B 胜（见 tests）。

## 公式与来源（逐条）

维基镜像路径 `/home/nick/diabloforum/hero3/<页名>`；VCMI 源码路径
`/home/nick/workspace/vcmi/`。

| 规则 | 取值 | 来源 |
|---|---|---|
| 伤害公式 | `DMG_f = DMG_b × (1 + I1 + I2 + I3 + I4 + I5) × (1−R1) × (1−R2−R3) × (1−R4) × (1−R5) × (1−R6) × (1−R7) × (1−R8)`（本工具只实现 I1/I5/R1/R5，其余项为 0） | 维基 `Damage` Table 1 / VCMI `lib/battle/DamageCalculator.cpp:556` `calculateDmgRange()` |
| I1（攻击差） | `0.05 × (A − D)`，A ≥ D | 维基 `Damage` Table 1 行 I1；VCMI `DamageCalculator.cpp:210` `getAttackSkillFactor()`，常量 `config/gameConfig.json:606` `attackPointDamageFactor: 0.05` |
| I1 上限 | `+300%`（cap 4.0，ADD +60） | 维基 `Damage` §"Attack-Defense difference"；VCMI `gameConfig.json:608` `attackPointDamageFactorCap: 4.0` |
| R1（防御差） | `0.025 × (D − A)`，D ≥ A | 维基 `Damage` Table 1 行 R1；VCMI `DamageCalculator.cpp:322` `getDefenseSkillFactor()`，常量 `gameConfig.json:610` `defensePointDamageFactor: 0.025` |
| R1 上限 | `−70%`（cap 0.70，ADD −28） | 维基 `Damage` §"Attack-Defense difference"；VCMI `gameConfig.json:612` `defensePointDamageFactorCap: 0.7` |
| I5 hate | `+0.50`（hate 时） | 维基 `Damage` Table 1 行 I5；VCMI `DamageCalculator.cpp:288` `getAttackHateCreatureFactor()`；`config/creatures/tower.json:496` `hateBlackDragons` val 50，`dungeon.json:531` `hateTitans` val 50 |
| R5 射程惩罚 | 目标 > 10 六角 → `×0.5` | 维基 `Range_penalty`；VCMI `DamageCalculator.cpp:362` `getDefenseRangePenaltiesFactor()` |
| R5 近战惩罚 | 射手近战 `×0.5`（除非 no melee penalty） | 维基 `Melee_penalty`；VCMI 同函数 |
| no melee penalty | 兵种标志 | 维基 `Melee_penalty` 列出的 Beholder/Evil Eye、Mage/Arch Mage、Medusa/Medusa Queen、Titan、Zealot、Enchanter、Pirate/Corsair/Sea Dog；`creatures-by-id.json` 的 `no_melee` |
| 双击 | Marksman、Grand Elf（射击两次）、Crusader、Wolf Raider（近战两次；第二击在反击后） | 维基 `Double_attack`；VCMI `lib/bonuses/BonusEnum.h:52` `ADDITIONAL_ATTACK`（val 1 = 多打一次）；`config/creatures/castle.json:104` Marksman、`rampart.json:152` Grand Elf 的 `effectRange: ONLY_DISTANCE_FIGHT`（只射击双击），`castle.json:225` Crusader、`stronghold.json:78` Wolf Raider（近战双击） |
| 反击 | 每轮 1 次；Griffin 2 次，Royal Griffin 无限；"no enemy retaliation" 不让对方反击且不消耗反击 | 维基 `Retaliation`；VCMI `config/creatures/castle.json:143` `ADDITIONAL_RETALIATION` val 1（Griffin）、`:177` `UNLIMITED_RETALIATIONS`（Royal Griffin）；`lib/bonuses/BonusEnum.h:72` `BLOCKS_RETALIATION` |
| 伤害基准（期望） | `(dmg_min + dmg_max) / 2` | 维基 `Damage`（骰子范围取期望；不是引擎的 RNG） |
| Bless | basic=最大伤害；advanced/expert=最大+1 | 维基 `Bless`；VCMI `config/spells/timed.json:351`（bless）`:366/:376/:384` `alwaysMaximumDamage` val 0/1（`ALWAYS_MAXIMUM_DAMAGE`） |
| Curse | basic=最小伤害；advanced/expert=`floor(min×0.8)−1`（下限 1） | 维基 `Curse`；VCMI `timed.json:403`（curse）`:418/:428/:436` `alwaysMinimumDamage` val 0/1（`ALWAYS_MINIMUM_DAMAGE`）；维基 `DamageCalculator.cpp:79` `getBaseDamageBlessCurse()` 的注释/实现（`ALWAYS_MINIMUM_DAMAGE` 的附加惩罚 = 伤害百分比） |
| Haste | basic +3 速度；advanced/expert +5 | 维基 `Haste`；VCMI `timed.json:957`（haste）`:973` `STACKS_SPEED` val 3 / 5 |
| Slow | basic ×75%；advanced/expert ×50%，向下取整 | 维基 `Slow`；VCMI `timed.json:1007`（slow）`:1023` `STACKS_SPEED` val −25 / −50 `PERCENT_TO_ALL` |
| 英雄攻防 | 加到每支部队的攻击/防御（即进 ADD） | 维基 `Primary_skill`（"A hero's attack skill value is added to each of the stack's attack rating"）；`Damage` §ADD |
| 逃跑/格挡等 | 不建模 | 见下"局限" |

## day1sim 口径

**移动点**（维基 `Movement` 页）：
- 基础移动点由最慢兵种速度决定（表 0）：3→1500，4→1560，5→1630，6→1700，
  7→1760，8→1830，9→1900，10→1960，11+→2000。
- 每步消耗：直走 `100 × 地形%`，斜走 `141 × 地形%`（√2）；地形
  Dirt/Grass/Lava/Subterranean=100%，Rough=125%，Sand/Snow=150%，Swamp=175%；
  道路 Dirt=75%，Gravel=65%，Cobblestone=50%（表 2）。
- Pathfinding 副技能按维基 `Pathfinding` 折减：basic −25%，advanced −50%，
  expert −75%（作用于 Rough/Sand/Snow/Swamp 的地形惩罚增量）。
- 不含后勤（Logistics）、航海、宝物、海洋/船、飞行/寻路技能对移动点的其它影响。

**阻挡**（沿用本仓另一工具 `agentA-workspace/mapcheck.py` 实测口径）：
- `objects_templates[].passability` 是 6×8 位图（对象 `coordinates` = 右下角格；
  占格 `(x−7+j, y−5+i)`）；
- `is_ground=1` 的地面装饰不阻挡；
- 「阻挡」= 不可走 **且** 不可交互（怪物/守卫等 `actionability=1` 视为
  「打过去就通」）；
- 城镇/英雄本体占格算可达；`terrain_type` 8=Water、9=Rock 不可走。

**起始英雄 / 部队**：
- 地图 JSON 的 `objects` 中 `object_class==34`（英雄）按 `properties.owner`
  匹配玩家颜色；
- 若玩家没有英雄对象（`starting_hero.type=255` 随机，或开局才刷在城里），
  退回到该玩家拥有的城镇位置、按 `starting_hero.type` 从 `heroes-by-id.json`
  取默认起始部队；随机英雄（255）只能给空部队占位（`RandomHero`）。这会在
  输出里用 `notes` 标明；
- 英雄若在图上有自定义 `creatures`，用自定义部队；否则用维基该英雄页的
  "Starting troops" 期望值（区间取中点 × 概率，如 `3/4`=`0.75`）；
- 英雄等级：按维基 `Experience` 表由 `experience` 换算；2 级起按维基
  `Hero_class` 的升级概率取**期望值**分摊给四项主技能（分数，向下取整用于
  伤害公式）。这是近似，不是真实升级随机结果。

**首日战斗**：对每个在移动点可达范围内「可接触」的战斗对象（怪物 `class 54`、
敌方驻军 `class 33`），调 `quick_battle`；`quantity=0`（随机数量）无法算，
标 `winner="unknown", reason="random quantity (quantity=0)"`。

**实力（army strength）**：按维基 `Army_strength` 页：
`sum(AI Value) × sqrt((Attack×0.05+1) × (Defense×0.05+1))`（AI Value 取维基
兵种页的 AI Value 字段）。

## aisim 口径（AI 玩家层，粗粒度）

**三角色**（`aisim.ROLE_CFG`，`--describe-roles` 可打印）：

| 角色 | explore_radius | fight_ratio | hire_heroes | max_targets_per_day | 说明 |
|---|---|---|---|---|---|
| `builder` | 8 | 0.70 | 0.55 | 3 | 守城/少探索，只在实力明显够时打 |
| `explorer` | 12 | 0.85 | 0.90 | 4 | 探索半径最大、更常雇新英雄 |
| `fighter` | 10 | 1.15 | 0.70 | 4 | 更愿意打（fight_ratio>1 接受更高风险） |

角色来源：地图 `players.<color>.behavior`（h3mtxt `PlayerBehavior.h`：
0 Random / 1 Warrior=fighter / 2 Builder=builder / 3 Explorer=explorer）；
`behavior=0` 或零值走确定性哈希（颜色+seed）分到三角色之一。
人类玩家（`can_be_human=1`）不分配角色，行为参数按 explorer 档。

**难度**（`basic_info.difficulty` 0..4，维基 Difficulty level 页 +
1999 官方攻略；表在 `aisim.DIFFICULTY`）：

| difficulty | 名称 | max_ai_heroes（单 AI 上限） | world_hero_cap（全图上限） | human 起始金 | AI 起始金 |
|---|---|---|---|---|---|
| 0 | Easy | 无单 AI 上限（0=未列） | 8 | 30000 | 5000 |
| 1 | Normal | 3 | 12 | 20000 | 7500 |
| 2 | Hard | 4 | 15 | 15000 | 10000 |
| 3 | Expert | 5 | 18 | 10000 | 10000 |
| 4 | Impossible | 6 | 21 | 0 | 10000 |

（维基 2024 版 Easy 全图上限是 9、1999 攻略是 8；其它档两表略有差异，
`aisim.DIFFICULTY_NOTES` 原文照录两套数字；默认用上表。）

**N 天推进（`--days N`，默认 28）**：
- 每天每玩家：发日收入（基础 1000 金 + 已占金矿 1000/座；AI 按难度乘
  `AI_GOLD_BONUS`：Easy −25%，Expert +25%，Impossible +50%，其余 0）；
  AI 按角色 `hire_heroes` 概率、`max_ai_heroes` 与 `world_hero_cap` 限制
  花钱雇新英雄（500 金 + 10 木，从第 2 天起，每天至多 1 个）；
- 每个英雄在 `explore_radius`（曼哈顿格距）内找对象（按距离+索引排序）：
  资源/箱/矿直接拿（金矿 +500 金与后续日收入）、怪物按
  `army_strength × fight_ratio` 门槛决定打不打（打则 `battlesim.quick_battle`，
  赢则用残兵继续、经验 + ai_value/10、+100 金；输则英雄阵亡）；
  守卫宝物（guardians）同理；
- 每英雄每天至多 `max_targets_per_day` 个动作；英雄位置取最后动作对象坐标；
- 输出每玩家 `daily[]`（day/gold/wood/heroes/hired/strength/actions/events）、
  `battle_log[]`（day/hero/enemy/result/rounds/aliveA/aliveB）、
  `first_battle_day` / `first_win_day` / `peak_strength` / `final_strength` /
  `verdict`。

**判定口径**（`aisim._verdicts`）：
- `dead_end`：该玩家有过战斗且最后所有英雄都已无兵/阵亡（扩张被堵死）；
- `likely_human_loss`：**人类玩家**最终实力 < 最强 AI 玩家最终实力的 50%；
- `balanced_unknown`：其余；
- 地图级判定优先级 `dead_end` > `likely_human_loss` > `balanced_unknown`。
  实力用维基 `Army_strength` 公式（同 day1sim）。

**aisim 专属局限**（与 day1sim 的局限叠加）：
1. **不是真实 AI**：不建城、不买兵/升级、不招宝物/魔法、不换兵、不组队/
   结盟、不围城/攻城；占地只拿资源与打怪物，**不占敌人的城**；
2. **移动是曼哈顿半径近似**，不是逐日寻路：`explore_radius` 内按距离排序
   选目标，不检查阻挡/过河，也不累计每日移动点；
3. **数值故意粗**：日收入固定 1000+矿；箱 500 金；资源随机数量取 250
   （金 500）；雇英雄 500 金+10 木；不含兵种周产、城建筑、英雄升级/技能
   加点、宝物加成；
4. **地图里作者脚本化的大英雄会放大结果**：例如某些 XL 图有 9999×7
   兵或 500 万经验的脚本英雄，按其账面部队算 `final_strength` 会让 AI
   一侧极大（demo 首张图 green 的 1.2 亿即来自此），这类图的
   `likely_human_loss` 判定只反映「账面实力差」，不代表真实试玩难度；
5. **难度表的来源是维基/官方攻略文字**（非游戏二进制），Easy 的
   per-AI 上限两套资料不一致，详见 `aisim.DIFFICULTY_NOTES`；
6. **RoE 图（gzip 压缩的 0x0E 格式）**需要先 `gzip -dc` 再喂 h3mtxt
   （`scan_xl.py` 自动处理：检测 `1f 8b` 解到临时 `.h3m` 再调 h3mtxt）；
7. 不读战争迷雾/视野；不模拟时间事件除 day-0 资源事件（只加金）。

**批量扫描**（`scan_xl.py`）输出 TSV 列：
`out map size levels difficulty difficulty_name days human_colors ai_colors
verdict strongest_ai_final strongest_final human_best_final
human_battle_losses players_summary`；同目录另出 `<tsv>.errors.json`
（h3mtxt 失败逐图记录，不静默丢）。

**feedback 对比**：`feedback/README.md` 讲流程，`compare_feedback.py` 做
TSV × 玩家反馈 CSV 对比（agree/disagree/missing/skipped）。

**批量扫描实跑（2026-12-27，60 张 XL 改图，14 天）**：`reports/2026-12-27-balance-scan.tsv`
（60 行数据 + 1 行表头，行数可复算 `wc -l`）+ `reports/2026-12-27-balance-scan.tsv.errors.json`
（`scanned=60, ok=60, errors=[]`）。判定分布：`likely_human_loss` 42、`balanced_unknown` 17、
`dead_end` 1；难度分布：Impossible 35、Expert 16、Hard 7、Normal 2。复现命令：

```bash
python3 tools/battlesim/scan_xl.py \
    --dir /home/nick/diabloforum/maps/2026-12-27 \
    --out reports/2026-12-27-balance-scan.tsv --limit 60 --days 14
```

（h3mtxt 路径自动探测：`$H3MTXT` → 仓库 `bin/` → `/usr/local/bin/h3mtxt` →
`/home/nick/workspace/*/verify/h3mtxt`；也可 `--h3mtxt` 显式指定。）

## 口径与局限（必读）

1. **不是游戏引擎**：`quick_battle` 是解析式近似，不能替代真实引擎。它
   不包含战术走位/阵型、地形攻防、魔法全书、士气运气、死亡凝视、石化、
   失明、吸血、复活、龙息溅射、传送、恐惧、抗魔、幸运等绝大多数特技。
2. **回合模型简化**：每轮每个存活兵种堆各行动一次，按速度排序（同速 A 先，
   再按名字）；不模拟 ATB 让快兵一回合多动。距离用单一标量（默认 13），
   近战每轮按速度接近；目标恒为最前面的存活敌方堆，不做 AI 选靶。
3. **伤害取期望**：用 `(min+max)/2` 而不是 RNG 骰子；所以报的是期望值，
   不是"可能赢/输"的分布。`use_hate` 默认关闭以匹配手算样例（开启后
   部分对局结果会变，例如 Titan vs Black Dragon）。
4. **hate 默认关**：见上；这是为了让手算样例可复算。需要维基 I5 完整公式时
   显式传 `use_hate=True`。
5. **双击**：实现在一次行动里连打两下（射击两发 / 近战两下，近战第二下在
   反击之后）。真实引擎是两次独立行动（可能中途死掉/改变目标）。
6. **英雄主技能**：地图 JSON 通常不存 `primary_skills`（本 4 张图里都没有），
   所以用职业初始主技能 + 等级期望加成；真实值由游戏随机升级决定。地图里
   若有 `primary_skills` 字段才会覆盖。
7. **移动点模型**：不是真实寻路（无 A*、无过河/船、无飞行、无后勤宝物），
   只做「花了多少移动点就能到哪」的 Dijkstra；`day1sim` 报的 tiles 是
   「移动点够到达的格数」，不等于游戏里一次点击能走到的最远路径。
8. **地图 JSON 的怪物数量**：h3m 的 `quantity=0` 表示随机数量（游戏里取
   `quantity MOD 4096` 初始化）；这类战斗无法给出胜负，输出标 `unknown`。
9. **对象可见性**：本工具不读战争迷雾/视野，假设所有可达对象都已知。
10. **快捷战斗的"第 1 天"只考虑一个英雄**：多英雄玩家只取 `starting_hero`
    的那一位；其余英雄不参与第 1 天可达/战斗计算。
11. **四张图里有些玩家没有英雄对象**（`starting_hero.type=255`）：输出的
    `RandomHero` 是占位（0 兵、四维 1），不是可玩的估算；`notes` 里写明。
12. **数据来源**：兵种/英雄数值来自离线维基镜像（2018-2019 年 MediaWiki
    快照），不是从游戏二进制提取；HotA 新增兵种/数值不在本表内。

## 数据与工具的出处

- 兵种表：`extract_creatures.py` 从 `/home/nick/diabloforum/hero3/<页>` 的
  "Statistics" 框解析；id 顺序取 `src/h3mtxt/Map/Constants/CreatureType.h`。
- 英雄表：`extract_heroes.py` 从英雄页 "Starting troops" 与 `Hero_class` 页
  "Initial primary skills" 表解析。
- 地图 JSON：由 h3mtxt 1.0.10 导出（本报告的证据目录
  `/home/nick/.gopi/sessions/01a2b3d5-5aee-75db-89d6-4e99c54790d8/evidence/maps/`）。
- 本目录位于本 ground（`h3mtxt-fork` 的 clone，branch `master`，cut
  `f62b96b`）；epic 原文说放 `h3m-tools` 仓，但本 ground 的
  `deliverable.repo` 是 `h3mtxt-fork`，所以按 ground 约束放在这里
  `tools/battlesim/`。
