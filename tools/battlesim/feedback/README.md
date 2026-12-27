# aisim feedback 对比机制

目的：把 `tools/battlesim/aisim.py` 的**自动判定**（`dead_end` /
`likely_human_loss` / `balanced_unknown`）和**真实玩家反馈**放在一起，算出
一致/不一致的图，用来校准三角色策略参数（`aisim.ROLE_CFG`）。

## 流程

1. 跑扫描出判定 TSV（每张图一行）：

   ```bash
   python3 tools/battlesim/scan_xl.py \
       --dir /home/nick/diabloforum/maps/2026-12-27 \
       --out reports/2026-12-27-balance-scan.tsv --limit 50 --days 14
   ```

2. 玩家试玩后，把结论填进 `feedback/feedback.csv`（模板见
   `feedback-template.csv`，待反馈清单见 `TODO-feedback.md`）。CSV 表头：

   ```
   map,human_verdict,player_color,notes
   ```

   `human_verdict` 取值：`dead_end` / `likely_human_loss` /
   `balanced_unknown` / `unknown`（玩家表示说不清）。

3. 对比：

   ```bash
   python3 tools/battlesim/compare_feedback.py \
       reports/2026-12-27-balance-scan.tsv feedback/feedback.csv \
       --out feedback/compare-result.json
   ```

   输出每个 map 的 `sim` vs `human` 与 `agree` / `disagree` / `missing` /
   `skipped` 计数。

## 判定口径（与 README 一致）

| 判定 | 含义 |
|---|---|
| `dead_end` | 该玩家在 N 天模型里**所有战斗都打输/英雄全灭**且还有过战斗（扩张被堵死） |
| `likely_human_loss` | **人类玩家**最终实力 < 最强 AI 玩家最终实力的 50%（AI 一边倒） |
| `balanced_unknown` | 其余（粗粒度模型分辨不出失衡） |

地图级判定优先级：`dead_end` > `likely_human_loss` > `balanced_unknown`。

## 反馈驱动调参

不一致时先看 `players_summary` 列里该玩家的 `role` / `strength` / `verdict`：

- 模拟说 `balanced_unknown` 而玩家说 `dead_end` → 检查该局是否人类被
  怪物堵住但模型按 `explore_radius` 走了别处（调小/调大半径、
  `fight_ratio`）。
- 模拟说 `likely_human_loss` 而玩家说 `balanced_unknown` → 看是否因为
  地图里存在「超大 AI 英雄」（如 demo 里 9999 兵、500 万经验这类作者脚本
  英雄）被 `_hero_strength` 放大；README「局限」第 4 条说明了这种情况，
  可先把该英雄按真实对局过滤或在反馈 `notes` 里标注。
- 改完 `ROLE_CFG` / `DIFFICULTY` 后重跑 `scan_xl.py` 与
  `compare_feedback.py`，把 `agree` 比例记在 `compare-result.json` 即可。
