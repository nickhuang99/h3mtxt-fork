# REPORT — 学习已改图样本 + 2 张简单图小改（task 01a28c8e-204a-794d-bb98-8d5850e26e45）

> 全部产物在 `$GOPI_SESSION/artifacts/`（= `/home/nick/.gopi/sessions/01a28c8e-204a-794d-bb98-8d5850e26e45/artifacts/modmaps/`），
> 另拷贝一份到 `/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-modmaps/`；
> ground clone 里也提交到 `modmaps-2026-12-20/`（见文末「交付位置」）。
> 原图只拷贝，未改一字：`md5sum -c orig_md5_before.txt` → 2/2 OK（Hourglass 2.h3m `c135b07f…`、REBELS2.H3M `bd95bbc5…`）。

## 1. 样本对比：已修改过的地图（h3mtxt 导出 JSON，字段级/对象级 diff）

工具：`/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt`（md5 `4a77b5dc58bd9d33d338c6deff85716e`，h3mtxt 1.0.10）。
脚本：`compare_pairs.py`（walk_diff：字段级/对象级，section 计数），工作 JSON 与 diff 均在 `pairs/`、`work/`。

| 对 | 文件 md5 | 差异总数 | 按类型 | 按 section | 结论 |
|---|---|---|---|---|---|
| **Europe v.1.2.h3m → Europe v1.3.h3m**（briefing 指定） | 8d6ab460… → 49ed28fb… | **4** | changed 3 · removed 1 | `additional_info.teams` 2 · `basic_info.description` 1 · `basic_info.difficulty` 1 | 极克制：只改元数据 |
| Europe v.1.2.h3m → Europe_v1.3.h3m（同库另一版本） | 8d6ab460… → 15427293… | **3** | changed 2 · added 1 | `additional_info.teams` 2 · `basic_info.difficulty` 1 | 同上，只改元数据 |
| Europe v1.2.h3m → Europe v1.3.h3m（另一对同名） | 3d63bcca… → 49ed28fb… | **4** | changed 3 · removed 1 | 同第 1 行 | 同第 1 行 |
| Europe v1.2.h3m → Europe_v1.3.h3m | 3d63bcca… → 15427293… | **0** | — | — | 同一文件不同名 |
| **Old Legends.h3m → Old Legends_1536.h3m**（briefing 指定） | d6d61e19… → 26719df1… | **16** | all changed | `timed_events` 13 · `objects` 3（`objects[3183/4632/4635].properties.guardians.message`） | 只改文字：拼写/编码修字，**对象数 4764→4764 不变**，templates 554→554 不变，tiles 完全一致 |
| Old Legends.H3M → Old Legends_1536.h3m（旁证对照） | 09d42f7c… → 26719df1… | **1922** | changed 1887 · added 16 · removed 14 · list_len 5 | `tiles` 1418 · `objects` 504 | 真正的地图改动：起手英雄 4781→4764 对象，部分地块/对象重排 |

### 具体差异（briefing 指定的两对）

**Europe v.1.2.h3m vs Europe v1.3.h3m（4 处，全部是元数据）：**
1. `basic_info.description`：在原文前面加一行 `This map is taken from the catalogue heroesportal.net`（其余行逐字不变）。
2. `basic_info.difficulty`：`4 → 1`（低难度化）。
3. `additional_info.teams.num_teams`：`2 → 0`（取消分组）。
4. `additional_info.teams.team_for_player`：整字段 removed（red:0 blue:1 tan:0 green:1 … 的 8 色分组表被删）。
   **对象数 1690→1690，templates 403→403，tiles 完全相等，objects 逐对象完全相等** —— 地图内容一字未动。

**Old Legends.h3m vs Old Legends_1536.h3m（16 处，全部是字符串）：**
- `timed_events[0,1,4,6,11,12,14,15,16,17,18,24,27].message` 共 13 条：英文拼写修正（built→build 方向反而更差；traped→trapped、vigalance→vigilance、imposible→impossible、researchs→research、challanged→challenged、interessting→interesting 等），message 长度和字段结构都未变。
- `objects[3183]`、`objects[4632]`、`objects[4635]` 的 `properties.guardians.message` 共 3 条：把 CP1251/CP1252 乱码字节改回 ASCII 可读文字（`T\udce4\udce4\udce4tt\udce4\udce4\udce4`→`Taaattaaa`；`++\udca7*The Living Dead is over you*\udca7++`→`++*The Living Dead is over you*++`）。
- `objects` 4764→4764（同长），`objects_templates` 554→554 相等，tiles 完全相等，timed_events 数 30→30。

### 学到的改法要点（照猫画虎）
1. **克制**：小改版只动「描述/难度/队伍/文字」这类元数据，不动 tiles 和既有对象；即使真改玩法（Old Legends.H3M 对照）也只改 3.5% 对象、1478 个 tile。
2. **只做追加（append-only）**：不重排、不删改已有对象；新增对象复用本图 `objects_templates` 里已存在的模板（同 def/class），不新增模板。
3. **字段形状照抄本图现有对象**：Pandora（class 6）与 EVENT（class 26）都按同图已有对象的 `properties` 字段结构写（`guardians{message,creatures,unknown}`、`experience`、`resources`、`artifacts`、`unknown[8]`；EVENT 多 `affected_players`、`applies_to_computer`、`cancel_after_first_visit`、`unknown2`），空槽 `{"type":255,"quantity":0}`（h3mtxt 写 255，读回也是 255）。
4. **改文字用 ASCII**：Old Legends_1536 的教训是乱码修字；新增 message 全 ASCII，不走代码页。
5. **小梯度**：守卫兵量用小数量（本任务 2–3 只 4–6 级兵、2 只 5–6 级兵），奖励中等（1500–2500 exp、500–800 金、1 件宝物最多）。
6. 版本差异要认准文件：同目录存在 `Europe v.1.2.h3m`、`Europe v1.2.h3m`、`Europe v1.3.h3m`、`Europe_v1.3.h3m` 四个近似名，按 md5 区分。

## 2. 两张简单图小改

选图（why）：
- **Hourglass 2.h3m**（72×72、2 层、难度 3、2 人 red/blue、有 description「Each team is on their side…」、有海：level 0 水格 1778、无 class 26 模板、有 class 6/33/54/29/82/86/85/11/52/101/79 模板）。
- **REBELS2.H3M**（72×72、2 层、难度 1、7 色可玩仅 teal 人类、description 长；level 1 水格 737；自带 class 26 EVENT 模板 193 与 class 6 Pandora 模板 481、水怪 AVWelmw0）。

脚本：`build_simple.py`（只 append；`ok_spot` 要求 3×3 无既有对象且水格全为 terrain 8；避开所有 `players.*.main_town.coordinates` ±1 及所有既有对象坐标；新对象之间 Chebyshev 间距 ≥3，陆地好事 ≥6，海怪 ≥7；固定 seed）。JSON 用 `ensure_ascii=False + surrogateescape` 写出，保留原图 CP1251 字节不被转坏（否则 orig_objects_intact 会 false）。

### 结果（h3mtxt rc=0 ×3，roundtrip payload 逐字节一致）

| 图 | 产物 | 产物 md5 / roundtrip md5 | rc 写/读/往返 | 对象数 | 原有对象前缀一致 | main_town 命中 |
|---|---|---|---|---|---|---|
| Hourglass 2 | `Hourglass_2_mod1.h3m`（2943 objs + 新增 39） | `6ad306949972e7da6865c29636e9c64d` / 同 | 0/0/0 | 2904 → 2943 | true | 0（red 36,4,0；blue 35,67,0 ±1 全排除） |
| REBELS2 | `REBELS2_mod1.h3m`（1316 objs + 新增 39） | `7da65b4df235e8b74d71497cecc6e895` / 同 | 0/0/0 | 1277 → 1316 | true | 0（该图 players 无 main_town 字段） |

- 无撞位：两份 `.report.json` 的 `collisions_with_existing_coords` 均 `[]`、`main_town_hits_in_added` 均 `[]`；新增坐标与既有对象坐标集合交集为空。
- `orig_objects_intact: true` 两图（回读后前 N 个原对象与源 JSON 完全相等）。

### Hourglass_2_mod1.h3m 新增（39 个）
- **海面 feature（36 个，level 0 开阔水，3×3 全水 + 无对象）**：flotsam 20（tpl 196 AVAflot0）、sea chest 8（tpl 194 AVXccht0）、mermaid 4（tpl 304 AVXmerm0）、survivor 4（tpl 195 AVAsurv0）。船骸/浮标/宝箱/水怪在本图 3×3 开阔水+间距规则下取到 0 个空位（如实记录，模板存在但无合格坐标）。
- **陆地好事 3 处（全带守卫 Pandora，class 6 tpl 442 AVA0128）**，坐标不撞 main_town：
  - (27, 2, 1) 守卫 41×2 + 27×3，1500 exp，500 金，宝物 36
  - (39, 8, 1) 守卫 25×3 + 21×2，2000 exp，600 金，无宝物
  - (30, 68, 1) 守卫 51×2 + 37×2，2500 exp，800 金，宝物 98
  全部给 4 条 ASCII 提示语；守兵为小堆（2–3 只 4–6 级兵，小梯度）。

### REBELS2_mod1.h3m 新增（39 个）
- **海面 feature（35 个，level 1 开阔水）**：flotsam 20、sea chest 8、chest 4、floating_resource 3（class 79 AVTwood0/AVTgold0，quantity 0）。本图无 mermaid/survivor/shipwreck/buoy 模板，未新增模板；水怪 AVWelmw0 在 3×3+间距 7 下无空位取 0。
- **陆地好事 4 处**：
  - Pandora ×3（class 6 tpl 481 AVA0128）：(44, 7, 0) 守卫 41×2+27×3，1500 exp/500 金/宝物 36；(17, 5, 0) 守卫 25×3+21×2，2000 exp/600 金；(60, 28, 0) 守卫 51×2+37×2，2500 exp/800 金/宝物 98。
  - EVENT ×1（class 26 tpl 193 AVZevnt0）：(42, 46, 0)，`guardians.message` 提示语（EventBase 无 name 字段），1000 exp，800 金，reward creatures 16×8 + 17×2，`affected_players` 8 色全开，`applies_to_computer=0`，`cancel_after_first_visit=1`。

## 3. 私有门控（display :94 + WINEPREFIX=/home/nick/.wine32-h3m-gate94）

- `cp -a /home/nick/.wine32-h3m-gate97 /home/nick/.wine32-h3m-gate94`（2.6G，未碰 gate97 内容）；`Xvfb :94 -screen 0 1200x800x24 -nolisten tcp` 自起。
- 门控脚本 `gate_run94.py`（从 `gate_start_batch.py` 复制，只改 DISP/PREFIX）。**未碰 :0 / :97 / .wine32 / gate97**。
- 结果（`gate94-result.json`，截图 `gate94-shots/`）：
  - `Hourglass_2_mod1.h3m`：list=null（SINGLE SCENARIO 列表无崩溃）→ after_begin=null → alive=true；vision 截图确认列表名 **Hourglass 2-Beta**，BEGIN 后进图（英雄 Broghild，Month 1 Week 1 Day 1）。
  - `REBELS2_mod1.h3m`：list=null → after_begin=null → alive=true；vision 确认进图（英雄 **Depierrelles**，Month 1 Week 1 Day 1）。
  - 两图均无 `HD_CRASH_LOG.txt` 生成；结束后 `WINEPREFIX=/home/nick/.wine32-h3m-gate94 wineserver -k` 已执行（gate94 无残留 wine 进程），gate94 Maps 已清空（0 个文件）。
  - 注：REBELS2 第一次门控因启动慢（24s 不够）停在主菜单，把等待改为 60 轮/24s 后重跑成功。

## 4. 交付位置
- `$GOPI_SESSION/artifacts/modmaps/`：
  - `Hourglass_2_mod1.h3m`、`Hourglass_2_mod1.h3m.report.json`（含全部新增坐标、added_counts、rc、md5、main_town_hits）
  - `REBELS2_mod1.h3m`、`REBELS2_mod1.h3m.report.json`
  - `build_simple.py`、`compare_pairs.py`、`gate_run94.py`
  - `pairs/diff-*.json`（各对差异明细）、`work/`（JSON）、`candidates/`（18 张候选图导出 JSON）
  - `orig_md5_before.txt`、`gate94-result.json`、`gate94-shots/*.png`
- `/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-modmaps/`：同上拷贝（另含 PA 的 sea 文件，未改）。
- ground clone `/home/nick/workspace/01a28c8e-204a-794d-bb98-8d5850e26e45/modmaps-2026-12-20/`：commit 待交付（clone 通道 close-out 发布）。

## 5. Not Done / 局限（如实）
- **海面品种不满**：Hourglass 2 只新增 4 种（shipwreck/buoy/chest/sea_monster 规则下 0 空位）；REBELS2 只新增 3 种（mermaid/survivor/shipwreck/buoy 无模板未加，sea_monster 0 空位）。两图都没有新增 whirlpool/bottle（无模板）。
- **水怪 0**：在「3×3 全水 + 间距 7 + 水格上的既有对象/模板」约束下两图都没取到合格空位，所以本次 sea_monster 为 0；若允许间距 4 可放但未改规则。
- **守卫 Pandora 的效果未游戏内实测**：只做了 h3mtxt 回读 + 开始门控（列表/BEGIN 进图不崩），没在游戏里点开 Pandora/EVENT 验证奖励数值与守卫战斗。
- **Old Legends 的 13 条拼写修正没逐条深究语义**（仅列 diff）；`Europe V1.3.txt` 文件与 Europe_v1.3.h3m 的对应关系未验证。
- `REBELS2.H3M` 无 main_town 字段（players.main_town 缺失 = 该图玩家无指定主城），所以无撞位检查对 REBELS2 实际只覆盖既有对象坐标，没有 main_town 可撞。
- ground clone 的推送走 close-out 通道，本次只 commit（见交付说明）。
