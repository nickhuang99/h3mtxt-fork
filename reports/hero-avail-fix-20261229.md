# Hero-availability fix — 2026-12-29

## 结论（先看这里）

- 扫描：本机游戏 Maps 真 `.h3m`（不含 symlink）**10,918** 张 + `/home/nick/diabloforum/maps/*/` 交付 h3m **23,430** 张，md5 去重后 **20,199 个唯一 md5**，全部经 h3mtxt 解码成功（0 解码错误）。
- 命中（人类色 `can_be_human=true` 的 `starting_hero.type ∈ 0..155` 在 `additional_info.heroes_availability` 为 false）：**11,477 个唯一 md5 / 24,164 个文件行**（game_real 6,000 行、deliv 13,901 行、mod- 软链行 4,263 行）。
- 修复：**7,216 个 md5**（含可写的 game_real / deliv 副本）已修，写入 **15,638 个文件**（game_real 6,000 + deliv 9,638），共翻 **17,065 个 bool** false→true（每张 1~8 个）。0 失败、0 跳过。
- 只列不改：**4,261 个 md5 / 4,263 个 `mod-*` 软链行**（其目标文件是交付文件由 mod- 软链指向，全部未动）。
- 修复后全量复扫：game_real 命中 **0**；仍命中的只剩那 4,263 个 mod- 软链行（=未改的那 4,261 md5）。`is_playable` 在所有 15,638 个被改文件上前后一致（全树 diff 证明）。
- 备份：`/home/nick/workspace/h3m-i18n/hero-avail-backup-20261229/` 共 7,216 个原件，文件名 `<md5>__<原文件名>`，逐个 md5 复核全部等于原 md5（0 mismatch）。

**根因说明（推断，未进游戏实测）**：人类色被指定的起始英雄在 `heroes_availability` 里是 false（地图编辑器里被禁用/已放置标记）→ 开局时游戏可能放不下这个被宣称的起始英雄 → 崩/黑屏。这一因果链是**推断根因，未能在游戏里实测**（本任务约束不跑游戏、不做 wine 断言）。已确认的事实：这些 false 位是**原版地图数据自带**（memory #45164 对照 12-05 原版备份 `game-maps-preclean-backup-20261205` 验证），不是编辑器/改图引入。

## 与 briefing 的差异（h3m-tools vs 本 ground）

- briefing 说「提交到工具仓 h3m-tools」，但本 run 的 ground（`/home/nick/workspace/01a2bfca-efeb-768a-aa97-5a81242ff44d`）是 `h3mtxt-fork` 的 clone（origin=`/home/nick/workspace/h3m-i18n/h3mtxt-fork`），而且 `/home/nick/workspace/h3m-tools` 实测不是 git 仓库（`git rev-parse --show-toplevel` 失败，没有 `reports/` 目录）。按 run 约束只写本 ground，所有脚本和报告放在 ground 内并提交到 master。
- `scan_hero_avail.py` / `fix_hero_avail.py` 复用了 ground 内 `tools/edit_map.py` 的 `strip_comments` 思路（JSONC 去注释），但没有用整文档 SpanScanner（大图 JSON 几十 MB，整树扫描 ~4s/图，改用只切 `heroes_availability` 块的定向编辑）。h3mtxt 二进制用 `/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt`（RoE 0x0E 可读），因为 ground 的 fork build（`/home/nick/workspace/h3m-i18n/h3mtxt-fork/build-native/src/h3mtxt/h3mtxt`）会拒读 RoE 图（3273 张 game-dir 图）→ 编解码分流：读用 verify 版，编码遇 JSON 控制字符失败的 6 张图（`仙剑奇侠传肆`系列等）回退用 fork build 编码（已带 Medea 控制字符转义修复 `3fab8de`），详见下。

## 扫描口径

- 游戏 Maps：`/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps` 下 `.h3m`/`.H3M` 条目：真文件 10,918 张（`game_real`），symlink 7,392 条（`mod-*` 7,361 + `rmg-*` 31）；symlink 行**只列不改**，其目标在交付目录。
- 交付目录：`/home/nick/diabloforum/maps/<子目录>/*.h3m`（含 `.H3M`，大小写不敏感）23,430 文件。
- md5：按字节 md5 去重；同一 md5 的所有非 mod-target 副本一起改。
- mod- 软链目标判定：`mod-*` 软链的 realpath 集合 = 7,361 个目标，其中 4,263 个命中扫描（=4,261 个 md5，含 2 个 md5 各 2 个目标）；fix 阶段对 `is_mod_target=true` 的副本一律不动（报告 `reports/hero-avail-fix-skipped-20261229.json` 列出 4,261 md5 / 4,263 目标 / 4,263 symlink 行）。
- 解码器：见上；`heroes_availability` 的 160 个键名来自 h3mtxt 输出顺序（前 156 = HeroType 0..155，后 4 = padding_156..159）。

## 修复器做的事（每个唯一 md5，`fix_hero_avail.py`）

1. 读原件 → 校验 md5 等于扫描时的 md5。
2. h3mtxt 解出 JSON 流，只定位 `"heroes_availability": { ... }` 块，按目标英雄名把 `false` 改成 `true`（其他字节一个不动；不改其他字段）。
3. h3mtxt 用改后 JSON 重新编码出 .h3m 字节（保持原框架：gzip 仍 gzip，原始未压缩仍原始）。
4. **校验（h3mtxt 回读 + 全树 diff + 二进制位 diff）**：
   - 回读 `human_start_disabled == 0`，`is_playable` 前后一致；
   - **全树 JSON diff**：把 `heroes_availability` 块整体遮罩后 h3mtxt 输出的 JSON 的 sha256 前后完全相等（证明 heroes_availability 之外没有任何一个字节变化），且该块本身只改了目标英雄字段、全为 false→true；
   - **二进制 payload diff**：长度不变、不同字节全部在 20 字节 `heroes_availability` 位图内（`bitmask_offset` 记录起点）、只有 0→1 的位、位位置与目标英雄 type 一一对应（type//8 字节、type%8 位）。
5. 备份原件一次（`<md5>__<原文件名>`），复核备份 md5。
6. 对该 md5 的每个非 mod-target 副本：再次确认当前 md5 == 扫描 md5、mtime 距今 > 30 分钟（避开在跑的翻译批），临时文件 + `os.replace` 原子替换，写完读回校验 md5 == 新 md5。

## 结果计数

| 项 | 数 |
|---|---:|
| 扫描文件行（总） | 41,740 |
| game_real 文件 | 10,918 |
| game_symlink 行（mod-/rmg-） | 7,392 |
| deliv 文件 | 23,430 |
| 唯一 md5 | 20,199 |
| 解码错误 | 0 |
| 命中文件行 | 24,164 |
| 命中唯一 md5 | 11,477 |
| 已修 md5 | 7,216 |
| 已写文件（game_real + deliv） | 15,638（6,000 + 9,638） |
| 翻的 bool 总数 | 17,065 |
| 仅列不改 md5 / symlink 行 | 4,261 / 4,263 |
| 失败 / 跳过 | 0 / 0 |
| 备份文件 | 7,216（md5 全部对回） |

- 已修 md5 按格式：SoD 28 = 4,262，RoE 14 = 1,963，AB 21 = 991。
- 已修 md5 的 `is_playable` 分布：1 = 7,092，0 = 124（未改，前后一致）。
- 每个 md5 的被翻英雄数 1~8 个（1 个：4,351 md5；2：873；4：546；8：490；3：287；6：270；5：205；7：194）。
- 用 fork build 做第二次编码的 md5：6（JSON 含裸控制字符，verify 版写出不转义 → fork 版带转义修复；随后仍用 verify 版回读校验通过）。
- 修后全量复扫：game_real 命中 0，仅剩 4,263 个 mod- 软链行（未改的 4,261 md5）；41,740 行中 md5 变化 15,638 行 = 写入的 15,638 个文件，集合完全相等；所有行 `is_playable`/`format`/`status` 与修前一致。

## 未改清单

- **mod- 软链行 4,263 行 / 4,261 md5**：`/home/nick/diabloforum/maps/...` 中被 `Maps/mod-*.h3m` 软链指向的交付文件，按约束「不改 mod- 软链目标」，全部未动；逐条见 `reports/hero-avail-fix-skipped-20261229.json`（`only_mod_md5` 段：md5 → `mod_targets`/`symlink_rows`）以及 `reports/hero-avail-scan-20261229.jsonl` 中 `set=game_symlink` 的行（`is_mod_target=true`）。
- 另外 8 条非 mod 的 `rmg-*` 软链行（agentA-workspace rmg 场景，修前扫描里 status=no_md5，已补扫后纳入 ok，无命中，不涉及修改）。
- 扫描错误：0。
- 修复失败 / 跳过副本：0。

## 复现命令

```bash
# 扫描（约 54s，32 并发）
cd /home/nick/workspace/01a2bfca-efeb-768a-aa97-5a81242ff44d
python3 scan_hero_avail.py --jobs 32 \
  --out-jsonl reports/hero-avail-scan-20261229.jsonl \
  --out-tsv reports/hero-avail-scan-20261229.tsv

# 修复（约 5.5 分钟，20 并发；--dry-run 只校验不写）
python3 fix_hero_avail.py --jobs 20 --fresh-min 30 \
  --tmp-root /home/nick/.gopi/sessions/01a2bfca-efeb-768a-aa97-5a81242ff44d/tmp/fixrun \
  --out-jsonl reports/hero-avail-fix-20261229.jsonl \
  --skipped-json reports/hero-avail-fix-skipped-20261229.json
```

## 产物清单

- `scan_hero_avail.py`
- `fix_hero_avail.py`
- `reports/hero-avail-scan-20261229.jsonl`（41,740 行，每行一条文件行，字段：set/path/md5/size/link_target/is_mod_target/status/format/is_playable/map_name/human_starting_heroes/offenders/human_start_disabled/availability_false_count）
- `reports/hero-avail-scan-20261229.tsv`（命中行 24,164 行 + 表头）
- `reports/hero-avail-fix-20261229.jsonl`（7,216 md5 每条：md5、md5_new、targets/target_names、bitmask_offset、bits_flipped、is_playable 前后、human_start_disabled 前后、changed_fields、digest_before/after、backup、written、copies_written）
- `reports/hero-avail-fix-skipped-20261229.json`（只列不改的 4,261 md5 及目标/软链行）
- `reports/hero-avail-fix-20261229.md`（本报告）
- `/home/nick/workspace/h3m-i18n/hero-avail-backup-20261229/`（7,216 个原件备份）

## 未做 / 说明

- 未进游戏实测；「起始英雄被禁→开局放不下→崩」是推断根因。
- 未修改 4,261 个只由 mod- 软链指向的 md5（按约束只列不改）；如需修这些，需要把软链目标一并纳入白名单后另跑。
- 未改 `is_playable` 或任何其它字段（全树 JSON 遮罩 sha256 + 二进制位 diff 双证）。
