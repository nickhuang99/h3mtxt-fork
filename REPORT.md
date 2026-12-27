# VCMI headless quick-combat + diff_vs_vcmi — 报告

任务行 01a2b7eb-d817-7de6-ba0c-6d0e1810dbbf（h3mtxt-fork / tools/vcmi_quickbattle）。
基线 commit 09492f2（本 ground 的 cut point）。

## 1. 结论（先看这个）

- **VCMI 1.7.5 headless quick-combat 入口已打通并实测**：新增一个独立翻译单元
  `tools/vcmi_quickbattle/patches/vcmi-1.7.5-quickbattle.cpp`，**不改任何 VCMI 源文件**，
  链接已有 VCMI 1.7.5 构建产物（`/tmp/vcmi_qb/build`，上一轮已编好，直接复用）。
  它读 `BattleOnlyModeStartInfo` 形状 JSON（也支持紧凑 `sideA/sideB` 形式）→ 内存里按
  `BattleOnlyModeTab::startBattle` 构造 battleOnly 地图（存为 `QuickBattleMode.vmap`）→
  `StartInfo NEW_GAME` + `CGameHandler::init/start` → `TurnOrderProcessor::onGameStarted`
  自动开战 → 双方 `CBattleAI`（`enableSpellsUsage=false`，与 Python 移植口径一致）→
  同步主循环把 AI 的 `MakeAction` 喂回 `CGameHandler::handleReceivedPack` → 输出结果 JSON。
- **实测输出**：`echo '{"sideA":[[13,10]],"sideB":[[1,100]]}' | quickbattle -`
  → `{"winner":"A","rounds":1,"aliveA":10,"aliveB":0}`（0.14 s，RC=0）；
  `BattleOnlyModeStartInfo` 形状输入（`archangel` vs `halberdier`）→ 同一结果。
- **diff_vs_vcmi.py 实跑 12 场景逐条归因**（见下表）。
- **测试**：`python3 -m unittest discover -s tools/vcmi_quickbattle/tests`
  → 93 tests OK（原 87 + 新增 test_diff_vs_vcmi.py 6）。

## 2. 本 run 改动文件（相对 cut point 09492f2）

```bash
git diff --stat 09492f2..HEAD
```

- `tools/vcmi_quickbattle/patches/vcmi-1.7.5-quickbattle.cpp`（新增，536 行）
- `tools/vcmi_quickbattle/patches/README.md`（新增，编译/运行/diff 完整命令）
- `tools/vcmi_quickbattle/tests/diff_vs_vcmi.py`（新增，12 场景对照 + 归因）
- `tools/vcmi_quickbattle/tests/test_diff_vs_vcmi.py`（新增，6 个单测）
- `REPORT.md`（本文件）

无任何 VCMI 源文件改动；VCMI 侧只是本地补丁记录（GPL-2.0-or-later 衍生，不独立分发）。

## 3. 完整命令

### 3.1 编译（复用 `/tmp/vcmi_qb` 已有 VCMI 1.7.5 构建）

见 `tools/vcmi_quickbattle/patches/README.md` 的 Build 段（单条 `c++` 编译 + 一条链接命令）。

### 3.2 运行（单场景实测）

```bash
cd /tmp/vcmi_qb/build/bin
echo '{"sideA":[[13,10]],"sideB":[[1,100]]}' | \
  env XDG_DATA_HOME=/tmp/vcmi_qb/run XDG_CONFIG_HOME=/tmp/vcmi_qb/run/cfg \
      SDL_AUDIODRIVER=dummy LD_LIBRARY_PATH=/tmp/vcmi_qb/build/bin \
      /tmp/vcmi_qb/qb/quickbattle -
# {"winner":"A","rounds":1,"aliveA":10,"aliveB":0}

echo '{"selectedTerrain":"dirt","selectedTown":"any","slots":[
  {"selectedHero":"orrin","selectedArmy":[{"amount":10,"type":"archangel"}]},
  {"selectedHero":"orrin","selectedArmy":[{"amount":100,"type":"halberdier"}]}]}' | \
  env XDG_DATA_HOME=/tmp/vcmi_qb/run XDG_CONFIG_HOME=/tmp/vcmi_qb/run/cfg \
      SDL_AUDIODRIVER=dummy LD_LIBRARY_PATH=/tmp/vcmi_qb/build/bin \
      /tmp/vcmi_qb/qb/quickbattle -
# {"winner":"A","rounds":1,"aliveA":10,"aliveB":0}
```

（`/tmp/vcmi_qb/qb/run.sh` 是同样的 env 包装；diff 脚本用 `--vcmi-bin /tmp/vcmi_qb/qb/run.sh`。）

### 3.3 对照实跑

```bash
python3 tools/vcmi_quickbattle/tests/diff_vs_vcmi.py --vcmi-bin /tmp/vcmi_qb/qb/run.sh
python3 -m unittest discover -s tools/vcmi_quickbattle/tests
```

实测输出存档（会话 evidence 目录）：
`/home/nick/.gopi/sessions/01a2b7eb-d817-7de6-ba0c-6d0e1810dbbf/diff_vs_vcmi.txt`
与 `diff_vs_vcmi.json`。

## 4. 对照结果表（实测，12 场景）

格式：winner/rounds/aliveA+aliveB（alive = 存活单位数之和）

| 场景 | Python | VCMI | 归因 |
|---|---|---|---|
| 10 Archangel vs 100 Halberdier | A/1/10+0 | A/1/10+0 | 一致 |
| 10 Archer vs 40 Pikeman | B/5/0+30 | B/5/0+29 | 存活数差 1：每击 RNG vs 确定性平均（+无施法/战争机器/障碍） |
| 20 Titan vs 20 Black Dragon | B/7/0+1 | A/5/3+0 | 胜者不同：RNG+AI 深度；回合；存活 |
| 100 Pikeman vs 100 Pikeman | B/8/0+20 | A/7/24+0 | 胜者不同（镜像局）：RNG+AI 深度；回合；存活 |
| 10 Marksman vs 20 Pikeman | A/5/10+0 | A/4/10+0 | 回合差 1：RNG+AI 深度 |
| 50 Pikeman vs 25 Archer | A/6/24+0 | A/6/20+0 | 存活数差 4：RNG（+无施法/战争机器/障碍） |
| 5 Angel vs 30 Halberdier | A/1/5+0 | A/1/5+0 | 一致 |
| 1 Champion vs 10 Pikeman | B/3/0+10 | B/2/0+10 | 回合差 1 |
| 10 Archangel vs 5 Devil | A/1/10+0 | A/1/10+0 | 一致 |
| 20 Halberdier vs 10 Marksman | A/7/4+0 | B/3/0+10 | 胜者不同：RNG+AI 深度 |
| 40 Zombie vs 40 Skeleton | A/5/21+0 | A/10/6+0 | 回合/存活差：RNG+AI 深度 |
| 10 Centaur vs 10 Wolf Rider | B/6/0+2 | B/3/0+6 | 回合/存活差：RNG+AI 深度 |

三类已知必然差异的落点（由 `attribute()` 自动产生）：
1. **每击 RNG vs 确定性平均** — Python 用 `calculateDmgRange` 的均值，VCMI 逐击掷骰 → 回合数/存活数抖动、接近的局会翻盘（Titan/Black Dragon、Pikeman 镜像、Halberdier/Marksman）。
2. **AI 深度** — Python 是 1-ply 贪心 `AttackPossibility.damageDiff`；VCMI BattleAI 是多层评估 + `simulationTurnsCount`（难度<4 时 2 回合，>=4 时 10 回合）+ 地形/士气/运气 → 走位与目标选择不同。
3. **无施法 / 战争机器 / 障碍** — Python 无魔法书/战争机器/随机障碍；VCMI 本 harness 已把 `enableSpellsUsage=false` 关掉施法，但随机障碍（`BattleInfo::setupBattle` 按 tile 随机 5–12 格）与英雄默认/战争机器路径仍与 Python 不同。

3 个完全一致的局（10 Archangel vs 100 Halberdier、5 Angel vs 30 Halberdier、10 Archangel vs 5 Devil）都是一回合碾压局，差异机制不触发。

## 5. 残余缺口（诚实记录）

1. **VCMI 侧结果仍有非确定性**：两次运行同一场景结果可不同（如 10 Archer vs 40 Pikeman 一次 27 一次 29 存活；20 Titan vs 20 Black Dragon 一次 B/7 一次 A/5）。原因：`BattleInfo::setupBattle` 障碍随机化用 `r.srand(tile)`（tile 固定则稳定？但实际仍漂移，推测在 BattleAI 的并行/容器遍历顺序或 `CRandomGenerator::getDefault()` 未完全固定）。harness 已设 `randomizer->setSeed(seed)`，但不足以完全复现。
2. **BattleOnlyModeStartInfo 的完整字段未全接**：harness 的 `slots` 解析只接了 `selectedHero` / `selectedArmy` / `primSkillLevel`；`secSkillLevel` / `artifacts` / `spells` / `warMachines` / `spellBook` / `selectedTown` / `selectedTerrain` 仅接受但不生效（紧凑模式同样）。`selectedTerrain` 固定 DIRT。
3. **AI 难度固定为 1**（`si->difficulty = 1`），`getSimulationTurnsCount` 固定 2；未测 difficulty=4 的 10 回合模拟差异。
4. **施法关闭**（`enableSpellsUsage=false`）是刻意对齐 Python 移植的口径；开启后差异会更大，未做对照。
5. **harness 是独立翻译单元**，不是对 VCMI 源码的 patch 文件（无 `git diff`）；如需上游化需把它接进 `clientapp` 或新增 CMake target。
6. **单场景耗时 ~0.14 s，12 场景 < 3 s**，但每次进程冷启会重加载 VCMI 数据（H3 Data 1.2G 的 lazy load）。

## 6. 复现要点（踩过的坑）

- `JsonParser` 符号在 `libvcmi.so` 里没导出，直接用 `JsonNode(const char*, size_t, JsonParsingSettings, name)` 构造函数。
- `HeroTypeID::toEntity(LIBRARY->heroTypes())` 编译不过（需 `Services*`），用 `toHeroType()` 取 `CHero` 的 `heroClass`。
- `CGameHandler::start(false)` 会同步触发 `onGameStarted → startBattle → flowProcessor` 直到第一次 `BattleSetActiveStack`；之后由主循环从 `HeadlessClient` 队列取 `MakeAction` 喂 `gh->handleReceivedPack`。
- `BattleResult` pack 到达时必须先抓幸存者/回合数（`BattleEnded` 之后 `currentBattles` 就被 erase 了）。
- `XDG_DATA_HOME=/tmp/vcmi_qb/run` 里有 Data/Maps/Mods/Mp3；`CGameHandler::init` 需要 `config/settings.json` 等从 `LIBRARY->initializeFilesystem` 加载。

## 7. 交付状态

- 分支 `master`（ground cut point 09492f2），commit 见 `git log --oneline -1`。
- 全部改动已 commit；`git status --porcelain` 干净。
- 发布由 clone channel 的 delivery loop 在 run 结束时执行（不在本报告里手推）。
