# VCMI Headless Oracle 比对报告 — Python `tools/vcmi_quickbattle` 战斗模拟器

任务行 `01a2b9ff-e6a4-7a38-b051-a38d3159b89f`（h3mtxt-fork / 本 ground 分支 `master`，cut point `dcb9c92`）。
Oracle：已建好的 VCMI 1.7.5 headless quick-combat harness `/tmp/vcmi_qb/qb/run.sh`（内部 `cd /tmp/vcmi_qb/build/bin`，调用 `/tmp/vcmi_qb/qb/quickbattle`）。
VCMI 源码 `/home/nick/workspace/vcmi` 与 `/tmp/vcmi_qb` 只读，**本任务没有修改任何 VCMI 源码**。

---

## 1. 结论（先看这个）

| 指标（单次 VCMI 运行，seed 424242，N=259） | 一致 | 比例 |
|---|---|---|
| **winner** | 245 / 259 | **94.59 %** |
| **rounds（精确）** | 153 / 259 | 59.07 % |
| rounds ±1 | 229 / 259 | 88.42 % |
| rounds ±2 | 251 / 259 | 96.91 % |
| **alive（aliveA、aliveB 同时相等）** | 155 / 259 | 59.85 % |
| aliveA | 216 / 259 | 83.40 % |
| aliveB | 184 / 259 | 71.04 % |
| **联合（winner+rounds+alive 全等）** | 114 / 259 | 44.02 % |
| 5-seed 支持集：Python winner 落在 VCMI 5 个 seed 的 winner 集合里 | 250 / 259 | **96.53 %** |
| 5-seed 支持集：Python 四元组精确落在 VCMI 5 个 seed 的任一结果里 | 148 / 259 | 57.14 % |

差异归因（每格取第一主因，N=259）：

| 归因 | 格数 | 说明 |
|---|---|---|
| 无差异（全等） | 114 | — |
| **未实现机制**（生命/宝物类能力、法术类、多格/吐息、幸运士气等） | **95** | 见 §3.1 |
| **RNG 逐击掷骰**（伤害区间 → Python 用 `(min+max)//2`） | **37** | 见 §3.2 |
| **AI 决策深度**（伤害退化但仍不同） | **13** | 见 §3.3 |

三条最关键的实测事实：

1. **Oracle 自身不是确定性的**：同一输入、同一 `--seed`，重复运行结果会漂移。40 格 × 3 次同 seed：**7 格漂移**；259 格跨两次会话同 seed 424242 有 **26 格漂移**；关闭 ASLR（`setarch -R`）**不能消除**（8 格 × 6 次：on 不稳定 2 格、off 不稳定 2 格）。所以「单次 VCMI 运行 == Python」不是一个可达成、也不该设定的判据 —— 见 §4。
2. **winner 已经很强**：94.59 %（单跑）/ 96.53 %（5-seed 支持集）；14 格 winner 不一致里 11 格来自**未实现机制**，3 格来自 RNG/AI。真正需要改 Python 的是机制实现与 RNG 期望。
3. **rounds/alive 的主要缺口是 (a) 未实现机制 (b) 逐击 RNG (c) 一个系统性的 ±1 轮次差**（41 格 winner 与 alive 都相同、仅 rounds 差，其中 39 格是 Python 报的轮数比 VCMI 多 1；见 §3.4，尚未钉死机制，已列为待查项）。

---

## 2. 场景矩阵与运行结果（N ≥ 200）

### 2.1 矩阵

生成器：`tools/vcmi_quickbattle/scenario_matrix.py`，`build_matrix(seed=20261228, target=220)` → **259 格**（确定性，同 seed 同结果）。

| 类别 | 格数 | 内容 |
|---|---|---|
| `fixed_dmg` | 56 | 双方均为 `dmg_min == dmg_max` 的兵种（固定伤害：naga/nagaQueen/peasant/angel/archangel/rustDragon/enchanter 等，其中带未实现在能力），伤害掷骰退化成常数 |
| `tier` | 28 | 7 个城镇等级的两两配对（每级 7 档各 4 格） |
| `qty` | 40 | 同一兵种对的数量比（多组数量） |
| `hero` | 36 | 英雄攻/防加减（±attack / ±defense，含双方同时加减） |
| `terrain` | 24 | 同一对局在 8 种 terrain 标签下（dirt/grass/snow/swamp/rough/sand/lava/subterra） |
| `multi` | 30 | 多栈军队（每侧 2–3 栈，射手 + 近战混编） |
| `flags` | 45 | 带特殊能力的兵种对（飞行、双格、反击、射手、jousting、hates 等） |

> terrain：harness 的地图在 `patches/vcmi-1.7.5-quickbattle.cpp:360` 无条件画成 `TerrainId::DIRT`，`terrain` 字段不影响 Oracle（§3.5 实测 8 个标签下同局 winner 恒定）。所以 `terrain` 类别测的是「真 Python 也不消费 terrain 时两边的稳定性」，不是地形效果。
> 障碍物：harness **不支持** obstacle 输入（无对应解析），未纳入矩阵 —— 这是 Oracle 的能力边界，见 §5。

### 2.2 脚本与复跑命令

全部零依赖（stdlib）。原始大证据落 `/home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/`（不进 git），精简结果落仓库 `tools/vcmi_quickbattle/oracle-results.json`（259 格逐格 JSON + 汇总）。

```bash
# ① 场景矩阵 + 单 seed 全量（259 格 × 1 次 VCMI，seed 424242）
python3 tools/vcmi_quickbattle/oracle_batch.py \
  --out /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/full \
  --n 220 --seed 20261228 --vcmi-seed 424242 --repeats 1

# ② 5-seed 支持集（每格 5 个 seed：1,7,42,424242,20261228）
python3 tools/vcmi_quickbattle/oracle_batch.py \
  --out /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/multiseed \
  --n 220 --seed 20261228 --vcmi-seeds 1,7,42,424242,20261228

# ③ 重复性探针（40 格：每格同 seed ×3 次 + 5 个 seed）
python3 tools/vcmi_quickbattle/oracle_repeat.py \
  --out /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/repeat --cells 40 --seeds 5 --repeats 3

# ④ ASLR 探针（8 格 × 6 次 × ASLR on/off）
python3 tools/vcmi_quickbattle/oracle_aslr_probe.py \
  --out /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/aslr --runs 6

# ⑤ terrain / 固定伤害 / 重复性三探针（3 格 × 8 个 terrain 标签；10 次固定伤害；10 次重复）
python3 tools/vcmi_quickbattle/oracle_probes.py \
  --out /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/probes_v2 --runs 10

# ⑥ 合并成仓库内的紧凑结果文件
python3 tools/vcmi_quickbattle/oracle_merge.py \
  --full /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/full \
  --multiseed /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/multiseed \
  --repeat /home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/repeat \
  --out tools/vcmi_quickbattle/oracle-results.json

# ⑦ 单元测试（133 个，全绿）
python3 -m unittest discover -s tools/vcmi_quickbattle/tests
```

### 2.3 逐格结果（`oracle-results.json` 的 `cells[]`）

每个 cell 一行 JSON，字段：

- `id`、`category`、`input`（`sideA/sideB/heroA/heroB/terrain`）
- `python`：`{winner, rounds, aliveA, aliveB}`（确定的，Python 每次相同）
- `vcmi_single`：单次运行（seed 424242）的 `{winner, rounds, aliveA, aliveB}`
- `cmp_single`：`{winner, rounds, alive, aliveA, aliveB, joint}` 逐字段相等布尔
- `rng_degenerate`：本格是否全为固定伤害兵种（无伤害掷骰可随机）
- `mechanisms`：本格涉及的 Python 未实现能力列表（`mechanisms.py`，从 VCMI `config/creatures/*.json` 抽出）
- `primary_cause`：`""` / `unimplemented-mechanic` / `rng-per-hit-roll` / `ai-depth`
- `vcmi_by_seed`：5 个 seed 各自的结果；`vcmi_distinct_over_seeds`（5 个 seed 里不同结果数）
- `vcmi_support`：5 个 seed 的结果集合（JSON 字符串列表）
- `python_in_vcmi_support` / `python_winner_in_vcmi_support`：Python 四元组 / Python winner 是否在 VCMI 支持集里

**完整逐格 JSON 约 290 KB，见 `tools/vcmi_quickbattle/oracle-results.json`**（259 格全量，未省略；下面 §2.4 只是它的聚合视图）。

### 2.4 汇总（按类别）

| 类别 | n | winner | rounds | alive | joint | Python 四元组∈支持集 | Python winner∈支持集 |
|---|---|---|---|---|---|---|---|
| fixed_dmg | 56 | 54 (96.4%) | 41 (73.2%) | 43 (76.8%) | 38 (67.9%) | 44 (78.6%) | 56 (100.0%) |
| tier | 28 | 22 (78.6%) | 13 (46.4%) | 7 (25.0%) | 5 (17.9%) | 6 (21.4%) | 23 (82.1%) |
| qty | 40 | 40 (100.0%) | 27 (67.5%) | 32 (80.0%) | 23 (57.5%) | 29 (72.5%) | 40 (100.0%) |
| hero | 36 | 36 (100.0%) | 22 (61.1%) | 26 (72.2%) | 17 (47.2%) | 20 (55.6%) | 36 (100.0%) |
| terrain | 24 | 24 (100.0%) | 24 (100.0%) | 8 (33.3%) | 8 (33.3%) | 16 (66.7%) | 24 (100.0%) |
| multi | 30 | 25 (83.3%) | 5 (16.7%) | 5 (16.7%) | 3 (10.0%) | 11 (36.7%) | 27 (90.0%) |
| flags | 45 | 44 (97.8%) | 21 (46.7%) | 34 (75.6%) | 20 (44.4%) | 22 (48.9%) | 44 (97.8%) |
| **合计** | **259** | **245 (94.6%)** | **153 (59.1%)** | **155 (59.8%)** | **114 (44.0%)** | **148 (57.1%)** | **250 (96.5%)** |

（`terrain` 类 winner/rounds 全一致是因为 24 格其实是 3 个对局 × 8 个标签，winner/rounds 稳定；alive 不一致来自逐击伤害掷骰。）

**VCMI 稳定子集**（5 个 seed 结果完全相同的 118 格）单次运行一致率：winner **118/118 = 100 %**、rounds 90 (76.3 %)、alive 109 (92.4 %)、joint 86 (72.9 %)。

**VCMI 不稳定**：259 格中 141 格（54.4%）在 5 个 seed 上给出 ≥2 种结果（分布 1:118, 2:52, 3:36, 4:37, 5:16）；`multi` 类 30/30 全部不稳定。

### 2.5 差异分类（`oracle_batch.classify` + `primary_cause`）

| primary_cause | 格数 |
|---|---|
| `""`（全等） | 114 |
| `unimplemented-mechanic` | 95 |
| `rng-per-hit-roll` | 37 |
| `ai-depth` | 13 |

（涉及未实现能力的格共 191 格；其中 96 格仍全等、95 格不一致。不涉及未实现能力的 68 格中 18 格全等、50 格不一致。）

---

## 3. 差异归因（三类 + 实测依据）

分类优先级（`oracle_batch.classify`）：
1. **未实现机制**：格子里任一侧有 `mechanisms.UNIMPLEMENTED_BY_CREATURE` 列出的能力 → 先记 `unimplemented-mechanic:<TYPES>`（Python 根本没跑这套机制，不能把差异算到 RNG 或 AI）；
2. **AI 决策深度**：伤害退化（`dmg_min == dmg_max`）且无未实现能力，仍不同 → 只能是决策策略（VCMI BattleAI 有 HypotheticBattle / BattleExchangeVariant 多远交换评估，Python 是 1-ply `AttackPossibility.damageDiff` 贪心）；
3. **RNG 逐击掷骰**：`dmg_min != dmg_max` 且无未实现能力；VCMI 逐击掷骰，Python 取 `(min+max)//2`。

### 3.1 未实现机制（95 格主因；191 格涉及）

按能力类型统计（涉及格数，多能力格会重复计）：

| 能力 | 涉及格 | VCMI 侧行为 / Python 侧 |
|---|---|---|
| `MORALE` | 62 | 士气高/低时该单位回合可行动两次 / 跳过，或攻击加成；Python 无 |
| `CASTS` | 58 | 兵种自带法术（ArchAngel 复活、Genie、Lich、Magi 等）；Python 无 |
| `SPELL_AFTER_ATTACK` | 53 | 命中后施法（Dendroid Guard、Unicorn、Zombie、Black Knight、Medusa、Scorpicore、Thunderbird 等）；Python 无 |
| `TWO_HEX_ATTACK_BREATH` | 51 | 双格吐息（龙/九头蛇附带相邻目标）；Python 无 |
| `SPELLCASTER` | 40 | 有限次法术；Python 无 |
| `SPECIFIC_SPELL_POWER` | 39 | 兵种法术强度；Python 无 |
| `LUCK` | 18 | 幸运触发双倍伤害；Python 无 |
| `ATTACKS_ALL_ADJACENT` | 17 | 九头蛇/三头攻击（同时打周围多目标）；Python 无 |
| `ENCHANTER` | 17 | 附魔/加速（Enchanter 每回合给友军加 buff）；Python 无 |
| `ACID_BREATH` | 17 | 酸液吐息（Rust Dragon 减防）；Python 无 |
| 其余（`CHANGES_SPELL_COST_FOR_ALLY` 16、`RETURN_AFTER_STRIKE` 10、`HP_REGENERATION` 8、`SPELL_DAMAGE_REDUCTION`、`LIFE_DRAIN`、`SPELL_LIKE_ATTACK`、`REBIRTH`、`CATAPULT`、`ENCHANTER`、`MANA_CHANNELING`、`SPELL_IMMUNITY`、`SPELL_SCHOOL_IMMUNITY`、`MAGIC_RESISTANCE` 等） | ≤16 各 | README「What is NOT ported」表的情形 |

**实测依据**：
- winner 不一致的 14 格：11 格由未实现机制解释（`flag_04_1` LUCK+MORALE、`fx019_38_v_136` CASTS/ENCHANTER、`multi_4_0..4` ATTACKS_ALL_ADJACENT/SPELL_AFTER_ATTACK、`tier4_3` SPELL_AFTER_ATTACK、`tier5_0` SPELL_LIKE_ATTACK、`tier7_0` ATTACKS_ALL_ADJACENT/LUCK、`tier7_2` LUCK/MORALE）。
- 典型方向性证据：`tier7_2`（Devil 4 vs Angel 4，双方都有 LUCK/MORALE）：Python 报 A 胜（4 轮，aliveA 2），VCMI 5 个 seed 全报 B 胜（2–3 轮）。`tier5_0`（Lich 8 vs Genie 8，Lich 是 SPELL_LIKE_ATTACK 范围射手）：Python 报 B 胜（3 轮），VCMI 5 个 seed 全报 A 胜（4–5 轮）。机制方向：Lich 的范围溅射和 Genie 的施法在 Python 里都没有。
- 注意：`fx019_38_v_136` 是 `rng_degenerate=True`（Naga 20 固定伤害 40 vs Enchanter 40 固定伤害 14）但带 `CASTS, ENCHANTER`，winner 在 5 个 seed 里是 {A,A,B,B,A}（支持集含 Python 的 A）→ 说明 Enchanter 的 buff 引入随机性。

### 3.2 RNG 逐击掷骰（37 格主因；另外 200 格 `rng_variable` 中大量 rounds/alive 差异也来自它）

- Python `battle.py:374`：`dealt = max(1, (dmin + dmax) // 2)`（每击用区间均值，和 VCMI AI 的 `DamageCache` 同口径）；
- VCMI：每击独立掷 `[min, max]` 的整数（`BattleActionProcessor.cpp` / `BattleInfo.cpp:622-639`）。
- 实测：`rng_degenerate` 59 格 vs `rng_variable` 200 格 的 alive 一致率：79.66% vs 54.00%（winner 96.61% vs 94.00%，rounds 61.02% vs 58.50%，joint 57.63% vs 40.00%）。固定伤害格显著更稳 —— 差值就是伤害掷骰贡献。
- 多 seed 支持集是更公平的量尺：Python 的均值回答在 5 个 seed 的 VCMI 支持集里精确命中 148/259（57.1%），winner 命中 250/259（96.5%）；5 个 seed 里 rounds 落在 ±1 内 249/259（96.1%），alive 精确在其中某个 seed 193/259（74.5%）。
- 典型：`qty_2_0_r0`（同兵种同数量 12v12，tier 类变量伤害）：Python aliveB 12，VCMI aliveB 10；不是 AI、不是机制，是每击 2–6 的掷骰累积。

### 3.3 AI 决策深度（13 格主因）

13 格为 `rng_degenerate=True`、无未实现能力、仍不同：`flag_00_0`、`flag_00_1`、`flag_00_2`、`fx016_38_v_38`、`fx017_38_v_39`、`fx023_39_v_38`、`fxh04`、`hero_5_0..5_5`。

- 其中 **9 格只是 rounds 差 1**（winner 与 alive 完全相同）：`flag_00_0`、`flag_00_2`、`fx017_38_v_39`、`hero_5_0..5_5`；这一组本质上是 §3.4 的轮次计数差，不是 AI 深度。
- 真正 winner/alive 有差的 **4 格**：`flag_00_1`（Naga 6 vs NagaQueen 6；VCMI 5 seeds: 3/4/3/6/3 轮，其中 seed 424242 报 aliveB 38）、`fx016_38_v_38`（Naga 2 vs Naga 2，VCMI 5–8 轮、aliveA 1–2）、`fx023_39_v_38`（NagaQ 2 vs Naga 20，Python aliveB 20，VCMI 19 全部 5 seed 一致）、`fxh04`（Peasant 12 vs Peasant 20 heroA attack+1，Python B 胜 8 活；VCMI 5 seed 里 4 个是 B/3轮/8活、seed 424242 是 B/2轮/20活，另见 §3.5 probes_v2 同输入 10 次 distinct=2）。
- 这些格里的 「AI 深度」 是逻辑排除法结论（退化伤害 + 无能力仍不同），但 §3.6 的重复性探针显示 VCMI 在**同 seed 下也会漂**，所以实际也混有引擎非确定性。

### 3.4 轮次系统性差（41 格，winner 和 alive 相同、仅 rounds 不同）

- 41 格里 **39 格是 Python 报的轮数 = VCMI + 1**，2 格 +2；没有一格是 Python 少报。
- 例：Naga 1 vs Naga 1（固定伤害）Python 6 轮 / VCMI seed 1,7,42,20261228 全是 5 轮；Halberdier 1 vs 1 Python 4 轮 / VCMI 3 轮（alive 都是 A 胜 1 个）；Naga 3 vs NagaQueen 12 Python 2 轮 / VCMI 5 个 seed 全是 1 轮（alive 都是 B 12 个）。
- 与兵种是否双格无关（41 格中 22 格含双格兵种）；Peasant 10 vs 10、Archangel 6 vs Halberdier 20 等又是精确相等 —— 所以不是简单常数偏移。
- **未钉死机制**。候选（都未证实，如实标注为推断）：VCMI 读的是 `info->getRound()`（`BattleInfo::round`，开局 `onTacticsEnded → startNextRound` 进 1），BattleResult 包捕获时点与最后一轮推进的先后可能让 `rounds` 少 1；或者 VCMI 的回合里存在 Python 没建模的「等待后再动」次序让最后击杀提前一轮。
- 处理建议：**rounds 验收用 ±1 容差**（当前 ±1 = 88.42%，±2 = 96.91%），并把它列入 Python 待改项的「待核实」一栏而不是按 bug 提交。

### 3.5 Oracle 重复性 / 确定性探测（实测）

| 探针 | 方法 | 结果 |
|---|---|---|
| 同 seed ×3（40 格） | `oracle_repeat.py` | **7 格不稳定**：`fx019_38_v_136`、`tier3_2`、`tier5_0`、`tier6_2`、`qty_2_0_r1`、`multi_0_2`、`multi_2_4` |
| 5 个 seed（40 格） | 同上 | 不同结果数分布：1:19, 2:5, 3:5, 4:6, 5:4, 6:1 |
| 跨两次会话同 seed 424242（259 格） | `full`（1 次） vs `multiseed` 里 seed 424242 | **26 格漂移**（如 `fx021_39_v_12` 两次 B/1 轮 vs A/3 轮；`tier2_1` 5 轮 vs 4 轮） |
| ASLR 探针（8 格 × 6 次，seed 424242） | `setarch -R` on/off | on 2 格不稳定（`marksman10vPik20`、`naga40vEnchanter40`），off 2 格不稳定（`peasant12v20_h1`、`titan5vBD5`）→ **ASLR 不是成因** |
| 固定伤害格同 seed ×10（Peasant 12 vs 20, heroA atk+1） | `oracle_probes.py` | **distinct=2**（9× B/3/0/4, 1× B/2/0/20）—— 没有伤害掷骰可随机的格仍漂，证明非确定性来自引擎本身（VCMI `CRandomGenerator::getDefault()` thread_local + 时间种子；harness 只 seed 了 `gh->randomizer`，`BattleAI` 里指针序容器也不确定） |
| terrain 标签（3 格 × 8 标签） | `oracle_probes.py` | 每格 winner 8 标签完全一致（terr_0 B, terr_1 B, terr_2 A）→ label 无因果作用（harness 画 DIRT） |
| 同 seed 重复（`naga3_v_nagaQ12`、`angel6_v_halb20`） | ×10 | distinct=1（稳定） |

结论：**Oracle 是「分布」而不是「单值」**：同一 (输入, seed) 有一个结果分布，跨 seed 结果更多；单次运行的 VCMI 结果不能当作 Python 的真值，验收必须按 5-seed 支持集 / 多 seed 期望来写。

---

## 4. 验收判据建议

以 N=259 矩阵、VCMI 5-seed 支持集（seeds 1,7,42,424242,20261228）为基准：

| 层次 | 判据 | 当前实测 | 建议门槛 |
|---|---|---|---|
| **A. winner（硬门槛）** | Python winner ∈ VCMI 5-seed winner 集合 的比例 | 250/259 = **96.53 %** | **≥ 95 %** 整体；**naive 集（无未实现机制，68 格）≥ 98 %**（当前 67/68 = 98.5%）；**VCMI 稳定子集（5 seed 同一结果，118 格）100 %** |
| **B. winner（单跑严门槛，仅稳定子集）** | VCMI 稳定格上单跑 winner 相等 | 118/118 = 100 % | **≥ 98 %**（不稳定格不纳入单跑判据） |
| **C. rounds** | 容差判据：Python rounds 与任一 seed 的 VCMI rounds 差 ≤1；稳定子集上精确相等 | 249/259 = 96.14 %（±1）；稳定子集精确 90/118 = 76.3 % | **±1 容忍 ≥ 95 %**；稳定子集精确 **≥ 75 %**；不把精确相等当硬门槛（原因 §3.4） |
| **D. alive** | Python (aliveA, aliveB) 精确等于 VCMI 5-seed 中任一个，或与 VCMI 分布均值偏差 ≤ 15 % | 精确 193/259 = 74.5 %；稳定子集 109/118 = 92.4 % | **稳定子集精确 ≥ 90 %**；**整体支持集命中 ≥ 70 %**；先做 §5 的 RNG 期望化再要求更严 |
| **E. 联合（winner+rounds+alive 全等）** | 仅作趋势指标 | 单跑 44.0 %；支持集精确 57.1 %；稳定子集 72.9 % | **不作为单独门槛**，建议 ≥ 70 %（稳定子集，RNG 期望化后可以到）|
| **F. 机制覆盖（无机制子集，68 格）** | 无未实现能力格上的 winner ∈ 支持集；alive 精确命中断点 | winner 67/68 = 98.5 %；alive 精确命中 46/68 = 67.6 % | **winner ≥ 98 %**；alive 先到 70 % |
| **G. Oracle 稳定性 precondition** | 每次验收前跑 `oracle_repeat.py` | 7/40 同 seed 漂移 | 若同 seed 漂移 > 20 % 的格，该格必须用多 seed 分布而非单跑判据 |

一句话：**winner ≥ 95 %（支持集）、rounds ±1 ≥ 95 %、alive 稳定子集 ≥ 90 % 可判「通过」**；当前 96.5 % / 96.1 % / 92.4 % 已经达到（alive 刚好），差距集中在机制与 RNG，而不是框架。

---

## 5. 为达成一致需要改 Python 的具体项清单

按「性价比 / 影响面」排序。路径相对 `tools/vcmi_quickbattle/`。

### P0 — RNG：改为期望值或多 seed 输出
1. `battle.py:374 / 398 / 424 / 443` —— 把 `dealt = max(1, (dmin + dmax) // 2)` 改成**可插拔 RNG 策略**：
   - `deterministic-mean`（现状）；
   - `rng(seed)`：每击 `random.randint(dmin, dmax)`，可复现；
   - `expected`：对大数栈直接按期望伤害（`min+max)/2` 的浮点累积 + 伤害区间方差建模），或跑 20–50 个 seed 报分布。
   验收：`qty` 类 alive 一致率从 80 % 起、`terrain` 类 33 % 起提升；`rng_variable` 子集的 alive 一致率 54 % → 应接近 `rng_degenerate` 的 80 %。
2. `damage.py` / `battle.py` 增加 `luck` 与 `morale` 掷骰接口（VCMI `BattleActionProcessor.cpp:1063-1081`）——即便默认关闭，也要能被 oracle 脚本打开。

### P1 — 未实现机制（影响 191 格，95 格主因，11/14 winner 不一致）
按覆盖格数排序：
1. `MORALE`（62 格）：士气触发（positive 双动/负面向下）、`LUCK`（18 格）：幸运双倍伤害。数据字段 `creatures.json` 已有 `MORALE`/`LUCK` 能力标志，只需在 `battle.py` 回合流程加判定（`BattleActionProcessor` morale/luck 分支）。
2. 法术类：`CASTS`/`SPELLCASTER`（58+40 格）、`SPECIFIC_SPELL_POWER`（39 格）、`SPELL_AFTER_ATTACK`（53 格）、`ENCHANTER`（17 格）、`SPELL_LIKE_ATTACK`（Lich 范围射，4 格）——至少实现一个「兵种施法动作」框架：`SPELLCASTER`（N 次，每回合开始施放）、`SPELL_AFTER_ATTACK`（命中后触发的固定效果）、`ENCHANTER`（每回合给友军加一次 buff）。
3. 多格/群攻：`TWO_HEX_ATTACK_BREATH`（51 格）、`ATTACKS_ALL_ADJACENT`（17 格）、`ACID_BREATH`（17 格）——`battle.py evaluate_attack/resolve_attack` 目前明确只做单目标（docstring「single target (no collateral / two-hex)」），需加 `AttackPossibility.cpp` 的 collateral 分支。
4. 攻击附加效果：`LIFE_DRAIN`（3 格）、`FIRE_SHIELD`、`DEATH_STARE`（1 格）、`RETURN_AFTER_STRIKE`（10 格）、`HP_REGENERATION`（8 格）、`REBIRTH`（3 格）、`MAGIC_RESISTANCE`/`SPELL_IMMUNITY` 等（各 1–2 格）。
5. 战争机器 / 障碍 / 攻城（harness 不提供输入，但 VCMI 默认 battle layout 里有 `tacticsAllowed/obstaclesAllowed` 字段；见下节）：`CATAPULT` 3 格（只有兵种带该能力）。

### P2 — AI 决策深度
1. `battle.py choose_action` 目前只评估「本次攻击的 damageDiff」（1-ply `AttackPossibility.damageDiff`）；VCMI `BattleAI` 的 `BattleExchangeVariant` 会模拟后续交换（多远 1–2 回合）。要追 `ai-depth` 的 4 格：至少实现「反击链 + 下回合可被攻击」的 2-ply 评估。
2. 目标选择里的 `wait`/`defend` 分支目前是「打不动就 `wait` 再 `defend`」；VCMI `BattleEvaluator` 会对 `WAIT` 做评分（等待后能多打一次时更优）——短期可以只加「等待后同回合再行动」的评估。

### P3 — 流程/读出口径核实（非 bug，待确认）
1. rounds 系统性 +1（§3.4）：先在 harness 侧打印 `BattleNextRound` 次数与 `info->getRound()` 捕获时机确认是不是读取口径；若是 Python 的轮次推进与 VCMI 差一步，再改 `battle.py:524-560 run()` 的轮次语义。
2. `terrain`：Python 的 `Battle.__init__` 没有 terrain 参数，harness 也不消费 `terrain`（画 DIRT）；两边一致地忽略 → 不必改，但报告与测试里应写明 terrain 是 no-op。

### P4 — Oracle 侧（可选，非本任务硬约束，仅供后续）
- harness 不支持 `obstacles` / `warMachines` / `spells` 输入（`patches/vcmi-1.7.5-quickbattle.cpp` 的 `parseCompactSide` 只读 sideA/sideB/heroA/heroB 的 attack/defense/spellpower/knowledge）；要测障碍/法术需要在 harness 加输入字段（本项目约束「不改 VCMI 源码」不禁止改该 patch 文件，但本轮未做）。
- harness 的 `seed` 只 seed `gh->randomizer`，未 seed `CRandomGenerator::getDefault()`；若要消掉同 seed 漂移，需要在 `patches/vcmi-1.7.5-quickbattle.cpp:420-422` 补 `CRandomGenerator::getDefault()` 的 seed。

---

## 6. 产物清单（本 ground 分支，相对仓库根）

| 文件 | 说明 |
|---|---|
| `tools/vcmi_quickbattle/ORACLE-REPORT.md` | 本报告 |
| `tools/vcmi_quickbattle/scenario_matrix.py` | 259 格确定性场景矩阵生成器（7 类） |
| `tools/vcmi_quickbattle/mechanisms.py` | 未实现能力对照表（从 VCMI `config/creatures/*.json` 抽） |
| `tools/vcmi_quickbattle/oracle_batch.py` | 批量 python vs vcmi 运行器 + 一致率统计 + 差异分类（支持 `--vcmi-seeds` 多 seed 支持集） |
| `tools/vcmi_quickbattle/oracle_repeat.py` | 重复性 / 多 seed 探针（40 格） |
| `tools/vcmi_quickbattle/oracle_aslr_probe.py` | ASLR on/off 探针（8 格 × 6 次） |
| `tools/vcmi_quickbattle/oracle_probes.py` | terrain 标签 / 固定伤害 / 同 seed 重复三探针 |
| `tools/vcmi_quickbattle/oracle_merge.py` | 合并 full + multiseed + repeat 成 `oracle-results.json` |
| `tools/vcmi_quickbattle/oracle-results.json` | 259 格逐格 JSON（python / vcmi_single / vcmi_by_seed / support / cmp / cause）+ 单/多 seed 汇总 + 40 格 repeat 汇总 |
| `tools/vcmi_quickbattle/tests/test_scenario_matrix.py` | 矩阵测试 |
| `tools/vcmi_quickbattle/tests/test_oracle_batch.py` | batch / repeat 测试（假 harness，无 VCMI 也跑） |
| `tools/vcmi_quickbattle/tests/test_mechanisms_and_merge.py` | 机制表 / merge / ASLR 探针结构测试 |
| `tools/vcmi_quickbattle/tests/test_oracle_probes.py` | 三探针单元测试（假 harness） |

**大证据（不在 git）**：`/home/nick/.gopi/sessions/01a2b9ff-e6a4-7a38-b051-a38d3159b89f/` 下 `full/`（matrix/results/summary）、`multiseed/`、`repeat/repeat.json`、`aslr/aslr_probe.json`、`probes_v2/probes.json`、`probes/`（跨会话漂移、固定伤害、terrain 初版）。

**单元测试**：`python3 -m unittest discover -s tools/vcmi_quickbattle/tests` → `Ran 133 tests in 0.495s` / `OK`（含原有 93 个 + 新增 40 个）。

**约束遵守**：VCMI 源码 `/home/nick/workspace/vcmi` 未修改（`git -C /home/nick/workspace/vcmi status` 无本任务改动）；`/tmp/vcmi_qb` 只通过 `/tmp/vcmi_qb/qb/run.sh` 调用；Python 侧零依赖；未推送 gh。

---

## 7. 未决 / 待查（如实列出）

1. rounds 系统性 +1（41 格中 39 格；§3.4）—— 机制未钉死，需 harness 侧日志或 Python 轮次语义核对。
2. VCMI 同 seed 漂移的根因：ASLR 已排除；候选为 `CRandomGenerator::getDefault()` 时间种子（未 seed）与 `BattleAI` 指针序容器；本任务未改 VCMI 源码验证（约束）。
3. 障碍 / 战争机器 / 法术输入 harness 不支持 → 矩阵未覆盖（非「一致」，是「不可测」）。
4. `terrain` 类别 24 格中 16 格 alive 不一致，与 terrain 无关，是伤害掷骰；保留在矩阵里作为「标签无因果」证据。
