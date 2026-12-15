<!-- doc-class: historical -->
# 撤回：行 01a26ee2 的「20 字节英雄名硬限制」根因结论（行 01a27184）

**日期**：2026-12-14 · **主机**：nick-sager · **账本**：`/home/nick/.gopi/memory.db`
**撤回对象**：行 `01a26ee2-d6ab-790e-8838-384e96df21a8`（status=completed）的根因结论
「HoMM3 HD 的 `starting_hero/name` 字段缓冲仅 20 字节，翻译后 ≥21 字节必崩 0x0045D613，
必须在翻译管线加 20 字节硬限制」
**撤回行**：`01a27184-6df5-7d43-aa38-0e5da749b554`
**原始数据**：`~/.gopi/sessions/01a27184-6df5-7d43-aa38-0e5da749b554/artifacts/sh_scan.json`（486 条 `{f, L, crash}`）
与 `artifacts/scan-recount.txt`

## 0. 为什么撤回

原结论的「一维判别」只抽查了 20 张 PASS 图（最大 20 字节），漏掉了 14 张 >20 字节的 PASS 图；
而「10 张超长图 100% CRASH-ISOLATED」是循环论证（它们是因为崩了才被隔离）。
486 张全量实测（`starting_hero.name` 字节长度 × `game_verified` 崩溃结果）：

```
CRASH 组 19 张：L 分布 [5,5,5,6,6,7,12,12,12,13,13,14,14,15,18,19,20,20,20]
              ⇒ 全部 ≤20 字节；>20 的 0 张
PASS  组 467 张：>20 字节 14 张，最长 85 字节
  85  Final_Fantasy5_world1.h3m        ← 85B，PASS，不崩
  37  If you don't reach you're late.h3m
  35  龙族与神族的决战.h3m
  30  A Duel.h3m
  25  飞来的希望.h3m
  24  Pei Cuo Xuan.h3m / 大富翁——大家来抢钱.h3m
  23  Monks' Retreat (S).h3m / Retreat of the monks.h3m
  21  Old world.h3m / Older World.h3m / Rebirth of the Phoenix (S).h3m /
      Renaissance of the Phoenix.h3m / The Thinking.h3m
```

决定性反例：**PASS `Final_Fantasy5_world1`（85B）不崩 vs CRASH `Freeport`（5B）崩**。

## 1. 本次做了什么

1. **账本可见的撤回**：`gopi task update 01a26ee2 … --payload @… --reason "撤回根因结论（01a27184）…"`，
   `01a26ee2` 的 briefing 顶部加了 `⚠ 撤回 / RETRACTED` 块（`payload_revised` 落在
   `task_events`，2026-12-14 20:01；原 payload 逐字附在撤回块之后，未删一字）。
   `tasks.summary` 按账本设计不可变（`task update` 无 summary SET 臂），所以
   **`gopi task list` 的摘要行仍显示旧措辞** —— 这是 01a12b06 已报出的账本缺口，本次同样遇到。
2. **文档撤回**：`reports/hero-name-20-byte-limit.md`、`reports/hero-name-20-byte-limit-before-after.md`
   头部加撤回块（工作区 `agentA-workspace-20261214`），并同步到 h3mtxt-fork 的 `devdoc/`
   两份同名文件；工作区 `README.md` 记了一行撤回已落账本；`MANIFEST.tsv` 的 md5/bytes 重算。
3. **没有执行**「加 20 字节硬限制」方案。
4. **已存在的基于该结论的改动**（如实报告）：`01a26ee2` 的提交 `e69c34a00` 把
   `name_length_guard.py` 的 20 字节检查接进了 `pipeline.py` 写回路径，并按它缩短了 16 个
   已交付名称（`before-after` 表 20 行）；这批文件后来随 13 个翻译文件搬到
   h3mtxt-fork 分支 `roadmap/translated-508-pipeline`（`ddf34f9`），gopi master 已 revert
   （`c5dcaec42`）。**该检查不是崩溃的修复**，是否撤掉由后续任务决定（本次不改代码）。

## 2. 当前状态

- 崩溃根因：**未查明**。已排除：name 长度、超长字符串总数、地图复杂度、译文膨胀。
- 证据：`~/.gopi/sessions/01a27184-6df5-7d43-aa38-0e5da749b554/artifacts/scan-recount.txt`
