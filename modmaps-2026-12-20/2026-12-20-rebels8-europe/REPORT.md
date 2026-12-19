# REPORT — REBELS8 + Europe v1.3 海面 feature + 好事改图（task 01a28c9b-6684-7c65-8acc-3a876142c285）

> 交付目录（h3mtxt-fork 仓 `modmaps-2026-12-20/2026-12-20-rebels8-europe/`，由本 run 的 ground clone 提交后经 close-out 通道发布）：
> - `REBELS8-sea-ev.h3m` + `REBELS8-sea-ev.h3m.report.json`
> - `Europe_v1.3-sea-ev.h3m` + `Europe_v1.3-sea-ev.h3m.report.json`
> - `build_epic.py`、`gate_batch_89.py`、`gate_batch_89_rebels.py`、`gate-run.log`、`gate-run-rebels.log`、`gate-shots/*`
> session artifacts 副本：`/home/nick/.gopi/sessions/01a28c9b-6684-7c65-8acc-3a876142c285/artifacts/modmaps-2026-12-20/`

## Completed

1. **两张 XL（144×144）历史事件地图改图完成，只增不删不改**：
   - 源图（只读拷贝，未改一字）：
     - `/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052/REBELS8.H3M` md5 `91ed5d11d54f101ae3aae1cfef057cd4`
     - `/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052/Europe v1.3.h3m` md5 `49ed28fbe5f6e644c3855943491a3fee`
   - 改后产物：
     - `REBELS8-sea-ev.h3m` md5 `b3e81d4f4a0d1d2972eb729b94076cbb`，77963 B；对象 3497 → 3587（+90）
     - `Europe_v1.3-sea-ev.h3m` md5 `843e7f8305f7a2b3e35e60518c780354`，68386 B；对象 1690 → 1783（+93）
2. **海面 feature 密度**（窄口径 = terrain_type==8 水格上 class ∈ {29,82,52,85,86,11,111,59,79,101,54} 的对象）：
   - REBELS8：水格 9328；before 32（3.43/1000）→ after 112（12.01/1000），+80 海面物件
   - Europe v1.3：水格 9632；before 33（3.43/1000）→ after 118（12.25/1000），+85 海面物件
   - 全部用图自带模板（无新增模板）；放点仅开阔空格水格（距边界 ≥3，本体及上下左右 4 邻格无既有对象，且不在任何既有对象或 players.*.main_town±1 上），同类最小间隔 2–8 格
   - REBELS8 无漂流瓶 class 59 模板 → bottle 加 0（如实，不新增模板）
   - 水怪 class 54（图自带 AVW* 水怪模板）每张 6 只，quantity 2/3/5/8/12/16（2–25 小梯度），disposition 4（敌对）
3. **好事（小量克制，只用图自带 class 6 / class 26 模板）**：
   - 每张 guardian Pandora（class 6）：REBELS8 +6（2→8），Europe +5（1→6）
   - 每张 EVENT（class 26）：REBELS8 +4（3→7），Europe +3（33→36）
   - 守卫为小梯度（2–3 只 4–6 级兵：Pilgrims' Oath 14×3、Old Siege Stores 18×2、War College Lesson 12×2、Mages' Circle Gift 16×2）；exp 1000–2500，金 400–800，少量宝物（Pandora 36 / 98 各 1 件），主属性 +1
   - 放置位置：陆地（terrain ≠ 8/9）路旁/近路 3×3 空格，与既有对象和 main_town±1 零冲突，彼此间距 ≥7

## Files

- `modmaps-2026-12-20/2026-12-20-rebels8-europe/REBELS8-sea-ev.h3m`（+ `.report.json`）
- `modmaps-2026-12-20/2026-12-20-rebels8-europe/Europe_v1.3-sea-ev.h3m`（+ `.report.json`）
- `modmaps-2026-12-20/2026-12-20-rebels8-europe/build_epic.py`（可复跑：`python3 build_epic.py out`）
- `modmaps-2026-12-20/2026-12-20-rebels8-europe/gate_batch_89.py`、`gate_batch_89_rebels.py`、`gate-run.log`、`gate-run-rebels.log`、`gate-shots/start2-after-*.png`
- `modmaps-2026-12-20/2026-12-20-rebels8-europe/REPORT.md`（本文件）
- 本文件同内容写于 `$GOPI_TASK_REPORT_PATH` = `/home/nick/.gopi/sessions/01a28c9b-6684-7c65-8acc-3a876142c285/task-report.md`

## Verification

1. **h3mtxt**（`/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt`，md5 `4a77b5dc58bd9d33d338c6deff85716e`）：
   - 写/回读/往返/再读 rc 全 0
   - REBELS8：out md5 `b3e81d4f4a0d1d2972eb729b94076cbb` == roundtrip md5 `b3e81d4f4a0d1d2972eb729b94076cbb`；JSON 逐字节相等 True
   - Europe：out md5 `843e7f8305f7a2b3e35e60518c780354` == roundtrip md5 `843e7f8305f7a2b3e35e60518c780354`；JSON 逐字节相等 True
2. **旧对象只增不删不改**：回读 JSON 的 objects 前缀与原图逐对象 sort-keys 相等 `old_objects_prefix_exact: true`（两张）；templates 数量不变、内容不变；basic_info/players/additional_info/tiles/timed_events 精确相等 `rest_sections_eq: true`（两张）。做法：把新增条目直接拼接到 h3mtxt 原始 JSON 文本的 `objects` 数组末尾，其余字节原样保留。
3. **main_town±1 零命中**：两张图 `players.*.main_town` 字段均缺失（h3mtxt 注释 `"main_town" field is missing because the player doesn't have a designated main town.`），8 色全为 `None`；脚本仍按 main_town±1 规则处理（若有则整格加入禁放集合）；报告 `main_town_hits_in_added: []`、`collisions_with_existing_coords: []` 两张均空。
4. **私有门控（DISPLAY=:89 + WINEPREFIX=/home/nick/.wine32-h3m-gate89，自起 Xvfb :89 1200x800x24）**：
   - `gate-run.log`：`REBELS8-sea-ev.h3m {"list": null, "after_begin": null, "alive": true}`、`Europe_v1.3-sea-ev.h3m {"list": null, "after_begin": null, "alive": true}`
   - REBELS8 首轮截图停在主菜单（启动慢），加长等待后重跑（`gate-run-rebels.log`）：`REBELS8-sea-ev.h3m {"list": null, "after_begin": null, "alive": true}`，截图 vision 分析确认已进入地图（英雄 Dépierrelles，Month 1 Week 1 Day 1，有原图开场事件对话框，无报错弹窗）
   - Europe v1.3 截图 vision 分析确认已进入地图（英雄 Karolus，Month 1 Week 1 Day 1，无报错弹窗）
   - 两张均无 `HD_CRASH_LOG.txt`；gate89 Maps 已清空（0 个文件）；收尾 `WINEPREFIX=/home/nick/.wine32-h3m-gate89 wineserver -k` 后 gate89 进程 0 个
   - 未碰 :0 / :97 / .wine32-h3m-gate97 / :90 / :91 / :92
5. **原图未改**：源图 md5 改图前后一致（`91ed5d11d54f101ae3aae1cfef057cd4`、`49ed28fbe5f6e644c3855943491a3fee`）。
6. **对象清单样例**（完整见各 report.json）：
   - REBELS8 海面新增 80：flotsam 40、seachest 10、mermaid 4、wreck 5、survivor 3、buoy 2、whirlpool 2、resource 6、chest 2、monster 6；样例 flotsam (60,125,0)(63,115,0)(31,48,0)；monster (109,93,0)(24,75,0)(106,100,0)
   - Europe 海面新增 85：flotsam 41、seachest 10、mermaid 4、wreck 5、survivor 3、buoy 3、whirlpool 2、bottle 3、resource 6、chest 2、monster 6；样例 flotsam (33,48,0)(80,134,0)(34,69,0)；monster (45,118,0)(96,54,0)(23,10,0)
   - REBELS8 Pandora 坐标 (58,98,0)(25,29,1)(105,81,0)(99,57,0)(76,59,0)(39,77,0)；EVENT 坐标 (8,23,1)(88,70,0)(73,42,0)(117,138,0)
   - Europe Pandora 坐标 (40,81,0)(4,124,0)(123,70,0)(101,65,0)(88,79,0)；EVENT 坐标 (104,79,0)(50,91,0)(63,73,0)
7. **deliverable.repo**：`/home/nick/workspace/h3m-i18n/h3mtxt-fork`（本 ground clone `/home/nick/workspace/01a28c9b-6684-7c65-8acc-3a876142c285` 的 origin 即它；提交在 ground clone 的 master 上，clean，由 close-out 通道发布）。

## Not Done

- Europe v1.3 原有 class 6 Pandora 的模板对象不带 `guardians` 字段；新增 5 个 Pandora 对象按对象级 `guardians`（message/creatures/unknown）写入（REBELS8 同图既有 Pandora 就有该字段）。h3mtxt 读写 rc=0 且游戏内进图不崩，但未在游戏里实际点开 Pandora 验证战斗/奖励弹出。
- 门控只做到列表 + BEGIN 进图（不崩、无 crash log），未在游戏内巡游到新增 EVENT/Pandora/海面物件触发交互。
- REBELS8 无 class 59 漂流瓶模板，bottle 未加（不新增模板）。
- 两张图源图均无 `players.*.main_town` 字段，main_town±1 检查为「无字段可撞 + 代码仍按规则过滤」。
