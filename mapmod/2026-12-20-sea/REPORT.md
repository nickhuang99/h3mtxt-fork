# 海面 feature 移植 · 3 张 XL 水战地图副本 · REPORT

任务 `01a28c8e-2000-724a-9e25-06623edff3e5`（2026-12-19）
私有环境（按 PM 调度通知）：`DISPLAY=:92`（Xvfb `:92 -screen 0 1200x800x24 -nolisten tcp`）、
`WINEPREFIX=/home/nick/.wine32-h3m-gate92`（从 `.wine32-h3m-gate97` cp -a 拷贝，2.6G）。
未触碰 `:0`、`:97`、`.wine32-h3m-gate97` 及别人占用的 gate91/90/89。

h3mtxt：`/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt`
md5 = `4a77b5dc58bd9d33d338c6deff85716e`

## 1. 产物（副本，原图未写回）

目录：`/home/nick/.gopi/sessions/01a28c8e-2000-724a-9e25-06623edff3e5/artifacts/modmaps/`
（并提交到地图仓库 h3mtxt-fork 的 `mapmod/2026-12-20-sea/`）

| 副本文件 | md5 | bytes | 源图（只读备份） | 源图 md5 |
|---|---|---|---|---|
| `La_Guerre_des_Nations_1186_sea.h3m` | `b3eb4e07ff3fcd2d61af99cb47d00f64` | 83069 | `Maps-FULL-backup-20261218-2052/La Guerre des Nations_1186.h3m` | `e272602844c4b9b6f4ed4a91c7d048bd` |
| `Feilaide_Xiwang_2_sea.h3m` | `c0f910a9ecf95c7bf9d0fb94f870d242` | 68063 | `.../飞来的希望 (2).h3m` | `a162750afc5488d25a91ec489b96a399` |
| `Avalon_The_Holy_Grail_sea.h3m` | `e38c70ffec72ff8e4294c13da6be09ba` | 77038 | `.../Avalon - The Holy Grail.h3m` | `37382ffc314e66e7ab5c125cf2746bc4` |

原图 md5 复核（`md5sum -c orig-md5-before.txt`）：3/3 OK，原图未变。

## 2. h3mtxt 回读 + roundtrip

每张：源 h3mtxt → JSON → 仅 append 新 objects → h3mtxt 写副本 → 回读副本 rc=0 → 再写回 roundtrip，
**往返 md5 逐字节一致**；已有 objects 前缀（前 N 个）与源 JSON **完全相等**（`orig_objects_intact: true`），
`basic_info`/`tiles`/`players`/`objects_templates`/`timed_events` 未改。
（Avalon 首轮 roundtrip 时发现 2 个已有城镇对象名含 Latin-1 字符被 `ensure_ascii=True` 转坏导致 `orig_objects_intact=False`，
改为 `ensure_ascii=False` + `surrogateescape` 写 JSON 后重建，现为 true。）

| 图 | rc(写/读/往返) | md5==roundtrip md5 | 对象数 before→after | 原对象前缀一致 | main_town 命中 |
|---|---|---|---|---|---|
| La Guerre des Nations | 0/0/0 | true | 4985 → 5252 (+267) | true | 0 |
| 飞来的希望 (2) | 0/0/0 | true | 4243 → 4326 (+83) | true | 0 |
| Avalon - The Holy Grail | 0/0/0 | true | 3428 → 3532 (+104) | true | 0 |

## 3. before/after 统计（水格上的海面物件，class 11/29/52/59/79/82/85/86/101/111 + 水怪 54）

水格数（terrain_type==8）：La Guerre 28770；飞来的希望 12522；Avalon 18217。

### La Guerre des Nations（密度 4.24 → 13.52 /1000 水格）
- before：29 flotsam 26、82 sea chest 18、85 shipwreck 17、86 survivor 17、11 buoy 13、52 mermaid 7、101 chest 7、54 monster 6、79 resource 5、59 bottle 4、111 whirlpool 2（共 116）
- after：29:146、82:48、85:31、86:31、11:19、52:21、101:19、54:30、79:29、59:10、111:5（共 389）
- 新增：flotsam 120、seachest 30、mermaid 14、survivor 14、shipwreck 14、whirlpool 3、buoy 6、chest 12、bottle 6、floating_resource 24、sea_monster 24
- 水怪 24 个：模板全取本图自带 class 54 海怪（AVWelmw0/AVWelma0/AVWelme0/AVWelmf0/AVWelfw0/AVWelfx0），quantity 2–6、disposition 4（敌对）
- 玩家 main_town：本图未定义（players 无 main_town 字段），新增 0 命中

### 飞来的希望 (2)（密度 37.93 → 44.56 /1000 水格）
- before：29 flotsam 139、82 sea chest 110、85 shipwreck 93、86 survivor 65、111 whirlpool 21、11 buoy 18、52 mermaid 16、59 bottle 11、101 chest 1、79 resource 1（共 475）
- after：29:179、82:125、85:93、86:65、111:21、11:18、52:20、59:15、101:1、79:1、54:20（共 558）
- 新增：flotsam 40、seachest 15、mermaid 4、bottle 4、sea_monster 20（survivor/shipwreck/whirlpool/buoy/chest 因间距/开阔水面约束在本图未找到空位，0 个，如实记录）
- 水怪 20 个：本图自带 AVWelmw0/AVWelma0/AVWelme0/AVWelmf0/AVWelfw0/AVWelfx0/AVWicee.def/AVWstorm.def，quantity 2–6、disposition 4
- main_town：red (5,3,0)，±1 已排除，新增 0 命中

### Avalon - The Holy Grail（密度 26.24 → 31.95 /1000 水格）
- before：29 flotsam 299、82 sea chest 94、86 survivor 54、85 shipwreck 26、111 whirlpool 2、79 resource 2、52 mermaid 1（共 478）
- after：29:329、82:106、86:62、85:34、111:2、79:14、52:9、101:6、54:20（共 582）
- 新增：flotsam 30、seachest 12、mermaid 8、survivor 8、shipwreck 8、chest 6、floating_resource 12、sea_monster 20（whirlpool 0 个空位）
- 水怪 20 个：本图自带 AVWelmw0/AVWelma0/AVWelme0/AVWelmf0/AVWelfw0，quantity 2–6、disposition 4
- main_town：8 个玩家坐标（red 78,117,0 / blue 133,24,0 / tan 114,107,0 / green 82,141,0 / orange 9,112,0 / purple 29,78,0 / teal 61,47,0 / pink 59,5,1）全部 ±1 排除，新增 0 命中

新增坐标全量 JSON：每张 `.h3m.report.json` 里的 `new_coords`（按 kind 分组）与 `added`（含 `sea_monster_spec`）。
规则实现（`build_sea_multi.py`）：只 append；模板只取本图 `objects_templates` 已有；放置点周围 3x3 全为
terrain_type==8 且 3x3 内无任何 object；避开所有 objects 与 main_town.coordinates ±1；普通物件 Chebyshev 间距 ≥3（部分类 ≥4/5/8/10），
水怪间距 ≥6（对已有 class 54 也保持 ≥6）；水怪量级 quantity 2–6（小梯度）。

## 4. 私有门控（:92 / .wine32-h3m-gate92）

脚本 `gate_run92.py`（复制自 gate_start_batch.py，改 DISP/PREFIX）。每张：清空 gate92 Maps → 清 HD_CRASH_LOG →
考副本进 Maps → `wine 'Heroes3 HD.exe'` → NEW GAME → SINGLE SCENARIO 列表 → 按 BEGIN 进图 → 截图。
结果（`gate-start-result-all.json`）：
- `La_Guerre_des_Nations_1186_sea.h3m`：列表阶段 crash log 无（list=null，即成功进列表）；BEGIN 后 crash log 无（after_begin=null）；进程活着（alive=true）；截图 `gate-shots/start2-after-La_Guerre_des_Nations_1186_sea.h3m.png` vision 确认进入地图（弹剧情框 "Welcome to the very midst of the bloody war between the nations"，英雄 Serena，坐标面板）
- `Feilaide_Xiwang_2_sea.h3m`：同上 list=null / after_begin=null / alive=true；截图确认进图（弹窗 "Because of your worship, God will soon grant you some creatures"，英雄 Grindan）
- `Avalon_The_Holy_Grail_sea.h3m`：同上 list=null / after_begin=null / alive=true；截图确认进图（弹窗 "According to legend, there will be a Hero who'll bring the Holy Grail to Avalon City..."，英雄 Tyris）
- 门控结束后：gate92 Maps 清空（0 个文件）、gate92 下无 `HD_CRASH_LOG.txt`、`WINEPREFIX=/home/nick/.wine32-h3m-gate92 wineserver -k` 已执行、Xvfb :92 已停。
  （注：Avalon 第二轮重建后单独复跑了一次门控，结果同 v1。）

## 5. 脚本与文件

- `artifacts/modmaps/build_sea_multi.py`：改图脚本（原 `build_sea.py` 未改，复制后改 SRC/规则）
- `artifacts/modmaps/gate_run92.py`、`gate_start_batch92.py`：:92 门控脚本
- `artifacts/modmaps/orig-md5-before.txt`：原图 md5 基线
- `artifacts/modmaps/gate-shots/`：3 张进图截图 + 3 个 wine 日志
- 仓库提交：h3mtxt-fork 分支 `mapmod/2026-12-20-sea`（ground clone `01a28c8e-2000-724a-9e25-06623edff3e5`，commit 见 git log；clone 通道 close-out 发布）
