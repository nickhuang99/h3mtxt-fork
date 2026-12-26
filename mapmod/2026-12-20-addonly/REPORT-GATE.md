# REPORT-GATE — 9 张 add-only 改图：门控 + 交付（task 01a28e3f-2915-7bb4-9b39-5ce5ee1b251f）

## Completed
- 9 张 add-only 图全部门控 NO_CRASH（正控 xied CRASH 点名 ×3），all_pass=true。
- 交付目录 9 张 h3m + MANIFEST.tsv + README-addonly.md；S3 11 个对象上传核验；游戏 Maps 9 软链；REPORT-GATE.md 写入。

## Files
- gate: /home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly/gate/gate_addonly95.py + gate-result.json + gate95-run.log + shots95/
- delivery: /home/nick/diabloforum/maps/2026-12-20/*_addonly.h3m (9) + MANIFEST.tsv + README-addonly.md

## Verification
- gate-result.json: all_pass=true, crashed=[], ctrl0/b1-ctrl/b2-ctrl crashed=true mapfile="Map file = NEW_heroesportal_xied.h3m"
- S3: 9 h3m + MANIFEST.tsv + README-addonly.md 逐个 put 返回 0；curl https://www.staroceans.com/maps/2026-12-20/<file> HTTP 200 且 md5 一致 11/11
- Maps dir 246 -> 255 entries, mod-* 15 -> 24, symlinks 55; running Heroes3 pid 1590787 (WINEPREFIX=/home/nick/.wine32 DISPLAY=:0) 未动

## 门控（隔离 :95 私有前缀）
- 脚本：`/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly/gate/gate_addonly95.py`
  （可用参数限定 names；默认全部 `*_addonly.h3m`）。
- 环境：`DISPLAY=:95`（自起 `Xvfb :95 -screen 0 1200x800x24 -nolisten tcp`）+ 私有
  `WINEPREFIX=/home/nick/.wine32-h3m-gate95`；收尾只对该前缀 `wineserver -k`；未触碰 :0 与
  `/home/nick/.wine32` 运行中的 Heroes3（实测仍活、WINEPREFIX=/home/nick/.wine32 DISPLAY=:0）。
- 结果文件：`gate/gate-result.json`（`all_pass: true`，`crashed: []`；前 3 张原 :97 结果另存
  `gate/gate-result-gate97-3maps.json`）。
- 正控：`NEW_heroesportal_xied.h3m`（ctrl-7e2cb353）三次门控均 CRASH 且点名
  `Map file = NEW_heroesportal_xied.h3m`：ctrl0、b1-ctrl、b2-ctrl。
- 图轮次：batch1（5 张：Bath-of-Time / Egen-Heroe / In-Deeps-Of-Eternal-Darkness /
  Monster-Island-Ultra / True-Legions）`b1-r1` NO_CRASH、进程存活；截图 `list-b1-r1.png`
  vision 确认为 Scenario Setup，Scenario Name `Bath of Time`。
  batch2（4 张：Untergang / War-of-Legions / Wild-world / luodedao）`b2-r1` NO_CRASH、进程存活；
  截图 `list-b2-r1.png` vision 确认 Scenario Name `Untergang von M.F. S.`。
- 截图/日志：`gate/shots95/`（list-*.png, game-*.log），运行日志 `gate/gate95-run.log`。
- **判据边界（勿写成 9/9 逐张点名）**：`gate-result.json` 没有 `in_list` 字段；batch1、batch2 各只有
  1 轮 `NO_CRASH`（`b1-r1`/`b2-r1`，`process_alive=true`，`crashed=false`）。截图 vision 只确认了
  batch1 的 Scenario Name 是 `Bath of Time`、batch2 是 `Untergang von M.F. S.`（两批各第一张被点名），
  其余 7 张是按「整批加载进 Scenario Setup 不崩、进程存活」推得的，**不是**逐张在截图里被点名。
- 门控 Maps 目录跑完已清空、`HD_CRASH_LOG.txt` 已清、Xvfb :95 已停、wineserver 仅剩操作员
  `WINEPREFIX=/home/nick/.wine32` 一个。

## 交付（`/home/nick/diabloforum/maps/2026-12-20/`）
新增 9 张 `*_addonly.h3m`（未覆盖任何现有文件；md5 与源一致）：

| file | bytes | md5 | added |
|---|---|---|---|
| Bath-of-Time_addonly.h3m | 115645 | f16ff494e5b782ad117d6c55efbcfee8 | +257 |
| Egen-Heroe_addonly.h3m | 61089 | 6916a29075434c1022f06f30be4786ae | +426 |
| In-Deeps-Of-Eternal-Darkness_addonly.h3m | 77612 | 6ce362a69e885188b3af10291a23af61 | +387 |
| Monster-Island-Ultra_addonly.h3m | 149378 | 03afba74fc20b2a2c07988ca81e13466 | +121 |
| True-Legions_addonly.h3m | 99346 | 1e06f88bdb5880a1504bdaef8cb7d260 | +320 |
| Untergang_addonly.h3m | 79434 | 816778f1403f39c69ce8911ea02c41e4 | +436 |
| War-of-Legions_addonly.h3m | 137837 | 4f6f7f5b8c64378392520a5bd5ac1c52 | +308 |
| Wild-world_addonly.h3m | 142760 | cde6fabdd50479da4eb04b3a7c85c547 | +45 |
| luodedao_addonly.h3m | 68244 | f21302e36d0e1d2dd8f40431aa9891a3 | +531 |

- `MANIFEST.tsv` 追加 9 行（24 → 33 行，key `modmap-addonly-b1..b5`），本地 md5
  `cb2ae925bbf28b39d860e9e5d0e125f7`。
- `README-addonly.md` 新写（挑图判据、每张 added、md5、门控摘要），本地 md5
  `f48e05d4068ef30b3dd9bf0e6b1e287a`。

## S3 核验（`s3://staroceans.org/maps/2026-12-20/`）
9 张 h3m + MANIFEST.tsv + README-addonly.md 逐个 `s3cmd put --acl-public`，11/11 返回 0；
逐个 `https://www.staroceans.com/maps/2026-12-20/<file>` curl → HTTP 200 且线上 md5 == 本地 md5
（11/11 一致）。

## 游戏 Maps 软链（`/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps`）
新增 9 个 `mod-<name>` 软链指向交付目录（目录项 246 → 255，mod-* 15 → 24），未移动/覆盖现有文件。
运行中 Heroes3（pid 1590787, WINEPREFIX=/home/nick/.wine32, DISPLAY=:0）未受触碰。

## Not Done / 局限
- 只测了 SINGLE SCENARIO 列表/Scenario Setup 的加载：**未点 BEGIN 实际进入对局**，未人工试玩新增对象在游戏内的实际效果（漂物/宝箱/海怪拾取等）。
- 截图只点名每批第一张图名（Bath of Time / Untergang），其余 7 张是整批不崩推得（见上「判据边界」）。
- 未对游戏 Maps 中操作员正在打开的 Heroes3 进程做任何动作；新增对象未做游戏内人工验证。
