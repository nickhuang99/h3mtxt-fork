# Battle for Power [2v2v2v2] & [4v4] — 海面密度 + 好事 EVENT 改图报告

task: 01a28c8e-2033-78e8-b22a-4e8e8a754850
交付目录（输出）: `/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-modmaps/bp-2033/`
（session artifacts 副本: `/home/nick/.gopi/sessions/01a28c8e-2033-78e8-b22a-4e8e8a754850/artifacts/modmaps/`）
门控环境: `DISPLAY=:90`（Xvfb 1200x800x24，自起）+ `WINEPREFIX=/home/nick/.wine32-h3m-gate90`（由 PM 调度通知分配，从 gate97 拷贝）；未触碰 :0 / :97 / .wine32-h3m-gate97 / 别人的 gate91/92/89。收尾已 `WINEPREFIX=/home/nick/.wine32-h3m-gate90 wineserver -k`。

## 一、产物

| 文件 | 源图（只读拷贝） | 源 md5 | 输出 md5 | 大小 |
|---|---|---|---|---|
| `BP-2v2v2v2-sea-ev.h3m` | `/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052/Battle for Power [2v2v2v2].h3m` | `77661aa2cc66fd9489611e9abc727718` | `5af2944b98c3a57ba5f074ebe9e3684b` | 121908 B |
| `BP-4v4-sea-ev.h3m` | `/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps-FULL-backup-20261218-2052/Battle for Power [4v4].h3m` | `46103a7d3b356a34aba558d7bfdc62cb` | `2edba2f81769574010a2fb97a6958913` | 121908 B |

原图 md5 改图前后实测一致（见“原图未改”）；游戏 Maps 目录未写入任何交付物（门控只把单张图临时拷进 gate90 的 Maps，运行完 clear_maps 已清空）。

- 工具：h3mtxt `/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt`，md5 `4a77b5dc58bd9d33d338c6deff85716e`（符合约束）。
- 构建脚本：`build_bp.py`（可复跑：`python3 build_bp.py`）。
- 门控脚本：`gate_batch_90.py`，结果 `gate-start-result.json` / `gate-run.log`，截图 `gate-shots/start2-after-*.png`。

## 二、两张原图 team 差异对照

两张图 JSON 逐行 diff 只有 3 处不同（其余 tiles/objects/模板/basic_info/players 完全相同，均为 144x144、8 名玩家、difficulty=3）：

| 项 | [2v2v2v2] | [4v4] |
|---|---|---|
| `basic_info.name` | `Battle for Power [2v2v2v2]` | `Battle for Power [4v4]` |
| `additional_info.teams.num_teams` | 4 | 2 |
| `additional_info.teams.team_for_player.red` | 0 | 0 |
| `.blue` | 0 | 0 |
| `.tan` | 1 | 0 |
| `.green` | 1 | 0 |
| `.orange` | 2 | 1 |
| `.purple` | 2 | 1 |
| `.teal` | 3 | 1 |
| `.pink` | 3 | 1 |

即两图是同一张图的两份 team 分组：2v2v2v2 = (red,blue)(tan,green)(orange,purple)(teal,pink) 四队；4v4 = (red,blue,tan,green)(orange,purple,teal,pink) 两队。对象数 13071、水格 6007、海面旧物件 1166 两者相同。

## 三、改动清单（只增不删不改）

每张图追加 **318 个对象**：314 个海面物件 + 4 个 EVENT。旧 13071 个对象 id 与内容、旧 1057 个模板、tiles、players、basic_info、additional_info 全部不变（回读 JSON 精确相等）。只新增 1 个模板（class 26 EVENT `AVZevnt0.def`，复用 2026-12-19 feature-transplant 配方）；其余全部使用该图自带模板。

### 3.1 海面物件（两张图各自随机选点，同数量）

| 类别 | class / def 模板 | 模板 idx | 数量 |
|---|---|---|---|
| 烂木头 flotsam | 29 `AVAflot0.def` | 434 | 120 |
| 美人鱼 mermaid | 52 `AVXmerm0.def` | 436 | 30 |
| 沉船 shipwreck | 85 `AVAwrek0.def` / `AVAwre20.def` | 433 / 463 | 25 |
| 漩涡 whirlpool | 111 `AVXwhrl0.def` | 441 | 4 |
| 浮标 buoy | 11 `AVSbuoy0.def` | 459 | 15 |
| 漂流瓶 bottle（带 message） | 59 `AVXbttl0.def` | 435 | 15 |
| 浮资源 resource（wood/ore/mercury/sulfur/gems/crystal） | 79 `AVT*0.def`（quantity 0） | 42/43/44/45/46/48 | 60 |
| 宝箱 chest | 101 `AVTchst0.def` | 67 | 20 |
| 水怪 monster（quantity 2-5，disposition 4 敌对） | 54 `AVWcdrg.def`/`AVWicee.def`/`AVWstorm.def`/`AVWelfx0.def` | 180/482/483/984 | 25 |

放点规则：`terrain_type==8` 的水格，距边界 ≥3，本体及其 4 邻格无对象，且排除所有 objects 坐标与 `players.*.main_town.coordinates ±1`（z=0/1 都排除）；同类物件有 2-8 格最小间隔；只选开阔水格，不占已有对象、不堵窄水道。

### 3.2 好事 EVENT（class 26，4 个；两张图各自在同为陆地的路旁空位放置）

每个 EVENT：guardians 带小梯度守卫（守卫 5-8 个低级兵），`affected_players` 全 8 色，`applies_to_computer=0`（只给人类玩家，克制 AI），`cancel_after_first_visit=1`；experience 1000→2500 逐级 +1 一次；每条还加 1 点主属性 + 少量低级兵。

| 名字 | 经验 | 主属性 | 奖励兵 | 守卫 | [2v2v2v2] 坐标 (x,y,z) | [4v4] 坐标 (x,y,z) |
|---|---|---|---|---|---|---|
| Pilgrims' Oath | 1000 | attack +1 | 14 ×6 | 14 ×8 | (134,111,1) | (137,31,0) |
| Old Siege Stores | 1500 | defense +1 | 18 ×5 | 18 ×6 | (42,23,1) | (16,40,1) |
| War College Lesson | 2000 | knowledge +1 | 12 ×4 | 12 ×5 | (39,20,0) | (41,23,1) |
| Mages' Circle Gift | 2500 | spell_power +1 | 16 ×4 | 16 ×5 | (120,134,1) | (27,25,0) |

（type 14=Centaur、18=Dendroid Soldier? 按 CreatureType：14=Centaur, 18=Dendroid Guard, 12=Wood Elf, 16=Unicorn——均是低级小兵。）

## 四、验收证据（实测）

1. **h3mtxt 回读 rc=0 + roundtrip payload 一致**：`build_bp.py` 实测 `rt_ok True`（h3mtxt 输出→回读→再写，gzip payload 逐字节相同）。
   - `BP-2v2v2v2-sea-ev.h3m md5 5af2944b98c3a57ba5f074ebe9e3684b ... rt_ok True`
   - `BP-4v4-sea-ev.h3m md5 2edba2f81769574010a2fb97a6958913 ... rt_ok True`
2. **水格与海面物件计数**（脚本统计，按 `tiles[z*W*W+y*W+x].terrain_type==8`）：
   - 水格 6007（z0 3067 + z1 2940）。
   - 改前海面物件 1166 个（194.1/1000 水格 — 原图本就比记忆里记的 45.9/1000 高，因为原图水面物件 accounted 含大量 AVL* 水生装饰/水怪等；这是实测值）。
   - 改后海面物件 1480 个 = **246.4/1000 水格**；新增 314 个海面物件，远超 ≥8-10/1000 目标。
   - 新增海面 class 计数 delta：`{11:15, 29:120, 52:30, 54:25, 59:15, 79:60, 85:25, 101:20, 111:4}`。
   - （按纯“海面可拾取/水怪”窄口径：原 178+34+14+2+2+2+20+26=278 → +314 = 592 / 6007 = 98.5/1000。）
3. **新增坐标样例**（完整清单见各自 `.report.json` 的 `coords_sample` 与前 3 条）：
   - 2v2v2v2: flotsam (67,58,1)(41,56,0)(86,66,0); mermaid (58,111,0)(90,68,1); wreck (97,39,1)(50,108,0); monster (37,78,1)(72,53,0); bottle (98,37,1)(79,90,1); resource (97,109,0)(60,28,1); chest (62,28,1)(36,79,1); buoy (47,109,0); whirlpool (99,38,1)。
   - 4v4: flotsam (68,56,1)(98,37,1); mermaid (102,108,0)(46,46,1); wreck (41,44,0)(30,64,0); monster (111,78,1)(71,33,1); bottle (82,113,1)(34,90,1); resource (80,113,1)(78,86,0); chest (90,34,0)(74,61,1); buoy (43,43,0); whirlpool (42,42,0)。
4. **无 main_town 撞位**：对新增 318 对象检查所有 `players.*.main_town.coordinates ±1`（含两 z 层）→ `coll 0`（两张图都是 0）。
5. **旧 objects 不变**：回读输出 JSON 与原图 JSON 精确比较 `old_objects_exact True`、`tpl_prefix True`、`basic_info_eq True`、`players_eq True`、`tiles_eq True`、`additional_eq True`（两张图都是 True）。
6. **门控（私有 :90 / gate90）**：`gate_batch_90.py` 跑两图，`list` 阶段无 crash（`HD_CRASH_LOG.txt` 不存在），BEGIN 后 35s 截图、进程 alive：
   - `BP-2v2v2v2-sea-ev.h3m {"list": null, "after_begin": null, "alive": true}`
   - `BP-4v4-sea-ev.h3m {"list": null, "after_begin": null, "alive": true}`
   - `HD_CRASH_LOG.txt` 运行中/运行后都不存在；两张 after 截图 vision 分析均为“游戏内地图、无报错弹窗、无 crash 日志”，画面显示第 1 月第 1 周第 1 天（截图 `gate-shots/start2-after-*.png`）。
7. **原图未改**：`Battle for Power [2v2v2v2].h3m` md5 `77661aa2cc66fd9489611e9abc727718`、`Battle for Power [4v4].h3m` md5 `46103a7d3b356a34aba558d7bfdc62cb`，与改图前实测一致。
8. **门控收尾**：`WINEPREFIX=/home/nick/.wine32-h3m-gate90 wineserver -k` 后 gate90 相关进程为 0；gate90 Maps 已清空；未触碰 :0/:97/gate97/gate91/gate92。

## 五、踩坑记录

- h3mtxt JSON 的字符串是 UTF-8 surrogateescape 单字节承载；`json.loads`→`json.dumps` 整篇重序列化会把旧对象中文 message 的每个高字节变成双 surrogate（11 处旧对象变化）。改为在**原始 JSON 文本**的数组末尾（`\n  ],\n  "objects": [` 和 `\n  ],\n  "timed_events":` 的 `]` 之前）拼接新条目，其余字节原样保留 → 旧对象精确相等。已存 memory id #43212。
- h3mtxt 官方 md5 是 `4a77b5dc...`（`/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt`）；h3mtxt-fork/build-native 的 `edcd4857...` 不是。

## 六、Not Done / 未覆盖

- 未改地图 `basic_info.description` 去写改动说明（保持原图说明文本不变，避免非 ASCII 编码风险；改动仅体现在对象层面）——如需可补。
- 门控只做了列表 + BEGIN 进图两阶段（未在游戏内实际访问新增 EVENT 或海面物件触发拾取/战斗，也未做游戏内视觉巡查新增坐标）。
- 按验收口径海面密度指标已远超，但统计口径内“原图海面 1166 件”含水生装饰/AVL 物件（非全是漂浮物），窄口径数字另列在 §4.2；未单独按物件类别变体细化到每张图坐标全表（见 report.json）。
- 交付 commit：按 clone 通道由 close-out 发布到 ground 当前分支（publish 由通道完成，不在本 run 手推）。
