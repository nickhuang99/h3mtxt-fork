# VCMI 1.8.0 Headless 纯模拟引擎 —— 可行性实测报告

- 任务行：01a2b542-7ea3-7255-bd2d-a10859068edb（tags=research）
- 源码：`/home/nick/workspace/h3m-i18n/vcmi-1.8.0-research`
  - `git rev-parse HEAD` = `319be551f5c51e131728c87e13c53e76b638150d`，tag `1.8.0`（GitHub release 2026-12-24）
  - 浅克隆（`--depth 1 --branch 1.8.0 --single-branch`）体积 81 MB（不含 build 目录）
  - build 目录 `build-test` 3.3 GB（整树 3.4 GB）
- 证据目录：`reports/vcmi-headless-evidence/`（本仓同目录）

## 0. 一句话结论

**可行（L1 成立）**：`vcmiclient --headless --testmap Maps/<map>.h3m` 可以无窗口、纯 AI 把一张 .h3m 从第 1 天跑到终局（实测 `tv.h3m` 369 天 / 14.5 s，RC=0，正常退出）。
**限制**：① 入口是 `vcmiclient`（进程内线程起 server），**不是** `vcmiserver` 独立进程；② 没有内置的「跑 N 天停 / 落盘状态」开关——默认只往 stdout 打 AI 决策日志，存档只由人类玩家接口触发（headless 下不写盘）；③ 即使 `server.seed` 固定，两次运行结果也不同（非确定）；④ 需要 ~1.2 GB H3 原版 Data。

## 1. Headless 入口：实测与源码

### 1.1 实测命令（可复制）

```bash
# 准备一个独立 XDG 数据目录：Data 指向本机已有 H3 数据（1.2G），Maps 放测试图
mkdir -p /tmp/vcmi180-run/vcmi/Maps
ln -sfn /home/nick/.local/share/vcmi/Data /tmp/vcmi180-run/vcmi/Data
ln -sfn /home/nick/.local/share/vcmi/Mp3  /tmp/vcmi180-run/vcmi/Mp3
ln -sfn /home/nick/workspace/h3m-i18n/vcmi-1.8.0-research/Mods /tmp/vcmi180-run/vcmi/Mods
cp /home/nick/workspace/h3m-i18n/vcmi-1.8.0-research/test/testdata/vcmi-test/content/test/TerrainViewTest.h3m \
   /tmp/vcmi180-run/vcmi/Maps/tv.h3m

cd /home/nick/workspace/h3m-i18n/vcmi-1.8.0-research/build-test/bin
env XDG_DATA_HOME=/tmp/vcmi180-run XDG_CONFIG_HOME=/tmp/vcmi180-run/cfg SDL_AUDIODRIVER=dummy \
  ./vcmiclient --headless --testmap Maps/tv.h3m --logLocation /tmp/vcmi180-t4 \
  < /dev/null > /tmp/vcmi180-run/tv4.out 2>&1
echo RC=$?
```

### 1.2 实测结果（`reports/vcmi-headless-evidence/`）

| 地图 | 玩家数 | 用时 | 最末天 | 结束方式 | RC |
|---|---|---|---|---|---|
| tv.h3m（TerrainViewTest，4241 B） | 2（red/teal） | 14.547 s（`time`） | day 369 | `All players have ended the game. Ending game.` | 0 |
| tv.h3m | 2 | 7.351 s | day 272 | 同上 | 0 |
| tv.h3m（`< /dev/null`） | 2 | 8.679 s | day 354 | 同上 | 0 |
| tv.h3m（100 s timeout 打断） | 2 | 100 s（截断） | day 654 | 未结束 | 124 |
| ONE.h3m = 1stblood25_xlmod.h3m（90572 B，XL） | 多 | 240 s timeout 截断 | day 79 | 未结束 | 124 |
| ONE.h3m 第二次 | 多 | 100 s timeout 截断 | day 48 | 未结束 | 124 |

日志里可见 NK2 的完整决策流（`PERFORMANCE: NK2 updateState took N ms`、`Pass 1: Performing task ... ExecuteHeroChain ...`、`Player 0 (red) starting turn, day N`、`[Tactics] Ending tactics` 等）。小图约 20~40 day/s；XL 图约 0.3~0.5 day/s（慢 50~100 倍）。

### 1.3 为什么是 vcmiclient 不是 vcmiserver

- `--headless` / `--testmap` 都是 **clientapp** 的命令行选项：`clientapp/EntryPoint.cpp:163-164`（"runs without GUI, implies --onlyAI"）；`--testmap` 处理在 `clientapp/EntryPoint.cpp:420-424`（设 `session.onlyai=true` 后调 `GAME->server().debugStartTest(path,false)`）。
- headless 时不构造 `GameEngine`（`clientapp/EntryPoint.cpp:317-322`），即**无渲染、无窗口**。
- `--onlyAI` 让所有玩家槽装 `AIFactory::createAdventureAI(...)` 而不是 `CPlayerInterface`（`client/Client.cpp:234` 起）。
- 本地 server 由 client 用线程方式拉起：`client/CServerHandler.cpp:277-302`（`ServerThreadRunner` 并 `connectToServer`），`debugStartTest` 在 `client/CServerHandler.cpp:1065-1086`。
- `vcmiserver` 命令行只有 `--help --version --run-by-client --dummy-run --creature-values --export-config --translate-mod --export-lua-docs --port --lobby`（`serverapp/EntryPoint.cpp:363-375`），**没有地图/启动选项**；`serverapp/EntryPoint.cpp:429-430` 的 `CConsoleHandler console;` 是**无回调**构造，**从不 `console.start()`**（只有 clientapp 在 `EntryPoint.cpp:224-225` 调 `console.start()`），所以 server 侧没有 stdin 命令入口。
- 开局必须由客户端发 `LobbyStartGame`，且 server 校验 `isClientHost`：`server/NetPacksLobbyServer.cpp:588-595`。server 自己不会开局。

### 1.4 状态落盘 / 存档

- 配置 `general.startTurnAutosave=true`（schema `config/schemas/settings.json:126-128` 默认 false）实测**不产生任何存档**：`/tmp/vcmi180-save/vcmi/Saves/` 为空。原因：自动存档只在 `CPlayerInterface::yourTurn()` 里调（`client/CPlayerInterface.cpp:297-300` → `performAutosave()`），而 `--onlyAI` 下全是 AI 接口，没有 `CPlayerInterface`。
- 存档协议存在：`CCallback::save` 发 `SaveGame` pack（`lib/callback/CCallback.cpp:323-327`，`lib/networkPacks/PacksForServer.h:762-775`），server 侧 `CGameHandler::save` 在 `server/CGameHandler.cpp:1943`；内置回放快照 `server/CGameHandler.cpp:2032-2038`。
- client 控制台有 `save <name>` 命令（`client/ClientCommandManager.cpp:558-571`），但 **headless 下向 stdin 喂任何命令都 segfault**：实测 `printf 'save testsave1\n' | ... --headless ...` 与 `printf 'die, fool\n' | ...` 均 RC=139（dumped core）；`< /dev/null` 时正常跑完。这是本次实测发现的一个坑，未深挖（推测控制台回调线程在 headless 下访问未初始化的 `GAME`/界面对象）。
- 所以要"跑 N 天并落盘状态"，需要给 VCMI 打一个小补丁（服务端/客户端侧定时 save 或按天数退出），或解析 stdout 日志。

### 1.5 确定性

- `config` 里 `server.seed`（`config/schemas/settings.json:603-606`，默认 0 随机）在 `server/CGameHandler.cpp:521-526` 被读取并 `randomizer->setSeed(requestedSeed)`。
- 实测写 `{"server":{"seed":424242}}` 后两次运行都打印 `Using random seed: 2043135227`（同值），但结局不同：一次 day 2422 / 4843 个 turn，一次 day 2383 / 4765 个 turn（`reports/vcmi-headless-evidence/seed-determinism.txt`）。**仅固定 seed 不足以复现**（可能还有并行路径/时间因素或 AI 内部无序容器）。要做可复现评测，需要进一步查或接受统计口径（多次跑取分布）。

## 2. AI 现状（以 1.8.0 源码为准）

- 目录 `AI/` 下：`BattleAI`、`EmptyAI`、`Nullkiller2`、`StupidAI`、`MMAI`、`GeniusAI.brain`（数据文件，代码里无引用）。**没有 VCAI、没有 Nullkiller(v1)、没有 FuzzyLite**。
- ChangeLog 1.8.0 节：`ChangeLog.md:20` "Nullkiller AI (version 1) has been removed from the game in favour of NKAI2"；`ChangeLog.md:21` "MMAI combat AI has been updated to a new version and is no longer experimental"；`ChangeLog.md:996/1175` "Removed the deprecated VCAI adventure map AI"（后者在 1.7.0 节的历史里）。
- 默认 AI（`config/schemas/settings.json:614-645`）：
  - `adventureAlliedAI` / `adventureEnemyAI` 默认 `Nullkiller2`（enum: EmptyAI, Nullkiller2）
  - `combatEnemyAI` / `combatAlliedAI` / `combatNeutralAI` 默认 `BattleAI`（enum: EmptyAI, StupidAI, BattleAI, MMAI）
- AI 选择实现：`lib/callback/AIFactory.cpp`（编译期 `#ifdef ENABLE_*` 链接，全仓无 `dlopen`/`LoadLibrary`——**不是动态插件**，是编译进二进制的接口实现）。Adventure AI 接口基类 `lib/callback/CGlobalAI.h:14`（`CGameInterface`），战斗 AI `lib/callback/CBattleGameInterface.h:21`；`CPlayerInterface` 同样继承 `CGameInterface`（`client/CPlayerInterface.h:58`）。
- "以前的大米 AI"痕迹：1.7 的 `/home/nick/workspace/vcmi/AI/` 里还有 `FuzzyLite` 目录与 `Nullkiller`(v1)；1.8.0 里 `AI/FuzzyLite` 已删，只剩 Nullkiller2 内的 `AI/Nullkiller2/Engine/FuzzyHelper.cpp/.h`（命名空间 `NK2AI`，纯 C++ 数值评估，不再依赖 fuzzylite 库）。`AI/GeniusAI.brain` 是遗留数据文件。
- 规模：`AI/BattleAI/*.{cpp,h}` 约 5.7k 行；`AI/Nullkiller2` 约 21.7k 行（其中 Engine/Behaviors/Goals/Analyzers/Pathfinding 约 17.8k）；`AI/EmptyAI`+`AI/StupidAI` 约 435 行。
- MMAI 需要 CMake ≥ 3.24（`AI/MMAI/CMakeLists.txt:1`），本机 cmake 3.22.1 → 本次构建 `ENABLE_MMAI=OFF`（未评测其效果）。

## 3. 编译依赖与耗时（实测）

环境：nick-sager，32 核 / 62 GB RAM，Ubuntu 22.04，g++ 12.3.0，cmake 3.22.1，ninja。

- 依赖（系统已有，无需 apt install；`/var/log/dpkg.log` 2026-12-27 安装记录 0 条）：`libboost-dev 1.74.0.3`、`libtbb-dev 2021.5.0`、`libsdl2-dev 2.0.20`（以及 SDL2_image/mixer）、`libminizip-dev`、`libavformat-dev`（ffmpeg 4.4.2）、`libsqlite3-dev`、`libsquish-dev`、`liblua5.4`（LuaJIT 缺失 → CMake 自动回退 Lua）。
- 配置：`cmake -G Ninja .. -DCMAKE_BUILD_TYPE=Release -DENABLE_CLIENT=ON -DENABLE_SERVER=ON -DENABLE_EDITOR=OFF -DENABLE_LAUNCHER=OFF -DENABLE_VIDEO=OFF -DENABLE_LOBBY=OFF -DENABLE_TRANSLATIONS=OFF -DENABLE_DISCORD=OFF -DENABLE_TEST=OFF -DENABLE_PCH=ON -DENABLE_NULLKILLER2_AI=ON`（另有 `ENABLE_TEST=ON` 的配置用于 vcmitest）。
- **踩坑**：第一次配置 `ENABLE_SERVER=OFF` 时，`vcmitest` 编不过：`test/map/CGArtifactRegressionTest.cpp:15: fatal error: CGameHandler.h: No such file or directory`（该测试需要 server 头文件）。重新配置 `ENABLE_SERVER=ON` 后成功。⇒ **ENABLE_TEST=ON 时必须同时 ENABLE_SERVER=ON**。
- 耗时（wall clock，从 mtimes/日志）：
  - `10:09:52` clone 开始 → `10:09:56` 完成（81 MB）
  - `10:12` 第一次 cmake 配置完成；`10:14` 第一次 ninja（683 targets，到 513 失败）
  - `10:14:12`–`10:17:24` 重配后 `ninja -j24 vcmitest` 250 targets 成功（约 3 分钟）
  - `10:17:24`–`10:21:24` `ninja -j24 vcmiclient` 243 targets 成功（约 4 分钟；server 二进制也同时产出）
  - 整体从 clone 到可跑 headless：约 11.5 分钟（含一次失败重配）
- 产物：`build-test/bin/vcmiclient` 14.3 MB、`vcmiserver` 2.3 MB、`libvcmi.so` 20.5 MB、`vcmitest` 38.6 MB。
- 单测：`./vcmitest` 全量 1658 tests / 276 suites，**1657 passed, 1 skipped, 3 disabled**，38.6 s；Nullkiller2 子集 147 passed。
- `vcmiserver --dummy-run` 正常退出 RC=0（加载全部游戏内容）。

## 4. 对比现有 tools/battlesim（Python 粗粒度）

| 维度 | battlesim（aisim + quick_battle） | VCMI 1.8.0 headless |
|---|---|---|
| 战斗 | 手写伤害公式（11 攻/防因子 + 地形等） | 真引擎，含魔法、战术、英雄技能、宝物、AI |
| 寻路/建造/招兵 | 规则近似（3 角色 + 难度上限） | 真 NK2 AI（约 21.7k 行 C++） |
| 速度 | 60 张 XL 扫描一次跑完 | tv 小图 14.5 s/369 天；XL 图 240 s 只到 day 79 |
| 依赖 | 零依赖 Python | 1.2 GB H3 Data + 3.4 GB 构建 + C++ 编译 11 分钟 |
| 状态导出 | TSV 直接输出 | 默认只有 stdout 日志；存档不触发（需补丁） |
| 授权 | 自有 | GPLv2+（VCMI） |

结论：VCMI headless 不是 battlesim 的替代，而是**"真值标定"**：用少量地图跑 VCMI 真 AI 的结果来校准粗粒度扫描的启发式阈值；battlesim 仍适合大批量秒级扫描。

## 5. 长期"Agent 跟人对战"三级路径（PM 分级核对）

- **L1（本次验证成立）**：`vcmiclient --headless --testmap` + 内置 NK2/BattleAI 自对弈，只做地图平衡打分。
  - 缺口（按优先级）：① 跑 N 天停 + 终局判定结果可读（改个小补丁，或加 `--max-days`/定期 save）；② 状态落盘（server 端 schedule save，或修 headless stdin segfault）；③ 结果抽取（当前日志 0.5–5 MB/局，可解析 `starting turn, day N`、`[Tactics]` 等）；④ 复现性（seed 已固定仍漂移，需查）。
- **L2（中期，未做，仅看代码判断）**：AI 是编译期接口（`CGlobalAI`/`CBattleGameInterface`），可以把某个玩家槽换成"外部决策"桩：比如在 `Client.cpp:234` 那个 `onlyai` 分支处换成自定义 `CGameInterface`，通过文件/socket 收发决策。VCMI 已支持 Lua 脚本（`lib/scripting/ScriptHandler.cpp`、`config/gameConfig.json:106-110` 的 `scriptsSpells/scriptsBattleEvents/scriptsBattleActions`）和 `damageCalculator` 覆写（`scripts/damage/damageCalculator.lua`），但**玩家槽 AI 没有现成外部钩子**，需要改 C++。无 `dlopen` 插件机制，别指望"放个 .so 就换 AI"。
- **L3（终极）**：Agent 当网络客户端接入。VCMI 是 client-server 协议（`LobbyStartGame`、`GameConnection`、`NetPacks`），要重写 `CPlayerInterface` 侧的处理与协议往返，工作量最大；放最后。

## 6. 附带发现（给 PM 的 bug 候选）

- **00ebd14 `vcmi_quickbattle` 的伤害参数取自 1.7 旧仓库**：`tools/vcmi_quickbattle/damage.py:34` `ATTACK_FACTOR_CAP = 4.0`、README 引用 `config/gameConfig.json L606-612 cap 4.0`，源是 `/home/nick/workspace/vcmi`（1.7，`config/gameConfig.json:608` = 4.0）。**VCMI 1.8.0 已改为 `attackPointDamageFactorCap: 3.0`**（`/home/nick/workspace/h3m-i18n/vcmi-1.8.0-research/config/gameConfig.json:636`），`defensePointDamageFactorCap` 仍 0.7（`:640`）。另外 1.8.0 的伤害计算已改为 Lua 脚本（`scripts/damage/damageCalculator.lua` + `lib/battle/CBattleInfoCallback.cpp:979-981` 注入 `attackFactorCap`），不再有 `DamageCalculator.cpp`。建议后续任务核对 quickbattle 的 golden 值在 cap=3.0 下是否仍成立。
- **headless + stdin 命令段错误**：见 1.4，RC=139。若想用 console `save` 就是硬阻塞。
- **seed 非确定**：见 1.5。
- **vcmitest 需要 ENABLE_SERVER=ON**：见 §3 踩坑。

## 7. 最短可行下一步（若继续投入）

1. 给 VCMI 打补丁：① `--testmap` 支持 `--max-days N`（到 N 天退出并打印每玩家状态摘要）或 ② 在 server 侧每 N 天自动 `SaveGame`；③ 修 headless stdin 段错误（或去掉 console 线程）。
2. 写脚本：批量 h3m → 复制到 XDG Maps → 跑 headless → 解析日志/存档 → 输出与 battlesim TSV 同列的 `vcmi_truth.tsv`。
3. 在校准集（比如 60 张 XL 中抽 5~10 张）上比对 battlesim 的 verdict 与 VCMI 真 AI 结果。
4. 并行：核对 quickbattle 的 cap 4.0→3.0 差异。
