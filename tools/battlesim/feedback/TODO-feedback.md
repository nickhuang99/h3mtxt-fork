# 待反馈列表（2026-12-27 XL 改图）

填法：从下表挑图试玩后，把结论写进 `feedback.csv`（表头：
`map,human_verdict,player_color,notes`），`human_verdict` 取值
`dead_end` / `likely_human_loss` / `balanced_unknown` / `unknown`。
`map` 列必须与 `reports/2026-12-27-balance-scan.tsv` 的 `out` 列完全一致
（形如 `Brothers_of_Mercy_and_War_xlmod.h3m`）。

> 本表由 `reports/2026-12-27-balance-scan.tsv`（60 张，14 天）按
> 「无超大脚本英雄 → 判定稀有度（dead_end 先）→ 难度由低到高」排出前 18 张，
> 覆盖 dead_end 1 张、balanced_unknown 优先、兼含 likely_human_loss。
> 全量 60 张的判定分布：likely_human_loss 42 / balanced_unknown 17 / dead_end 1。

## 待反馈（按试玩成本由低到高）

| 图 | aisim 判定 | 难度 | 要点 |
|---|---|---|---|
| `Brothers_of_Mercy_and_War_xlmod.h3m` | dead_end | Impossible | 人类 green，最强AI 16169882 vs 人类 89714 |
| `A_Troubled_Land_xlmod.h3m` | balanced_unknown | Hard | 人类 green，最强AI 34574 vs 人类 68088 |
| `American_Civil_War_CSA_xlmod.h3m` | balanced_unknown | Hard | 人类 red，最强AI 21792 vs 人类 78954 |
| `American_Civil_War_Union_xlmod.h3m` | balanced_unknown | Hard | 人类 blue，最强AI 22521 vs 人类 70079 |
| `ColdHeart_xlmod.h3m` | balanced_unknown | Hard | 人类 red，最强AI 13356 vs 人类 51829 |
| `All_you_Want_xlmod.h3m` | balanced_unknown | Expert | 人类 blue，最强AI 8347 vs 人类 67540 |
| `All_you_want_xlmod.h3m` | balanced_unknown | Expert | 人类 blue，最强AI 8347 vs 人类 67540 |
| `Alles_was_Ihr_wollt_xlmod.h3m` | balanced_unknown | Expert | 人类 blue，最强AI 8347 vs 人类 67540 |
| `Caribbean_Sea_xlmod.h3m` | balanced_unknown | Expert | 人类 red，最强AI 7217 vs 人类 105120 |
| `Conquering_Denmark_xlmod.h3m` | balanced_unknown | Expert | 人类 red，最强AI 13247 vs 人类 55936 |
| `A_Dracolish_Helmet_SoD_2_xlmod.h3m` | balanced_unknown | Impossible | 人类 teal，最强AI 37788 vs 人类 62350 |
| `A_Dracolish_Helmet_SoD_xlmod.h3m` | balanced_unknown | Impossible | 人类 teal，最强AI 9092 vs 人类 63501 |
| `A_Little_Big_Story_xlmod.h3m` | balanced_unknown | Impossible | 人类 red，最强AI 17094 vs 人类 61197 |
| `Afryka_xlmod.h3m` | balanced_unknown | Impossible | 人类 red，最强AI 13702 vs 人类 56701 |
| `Audi1_1_xlmod.h3m` | balanced_unknown | Impossible | 人类 red，最强AI 19156 vs 人类 48895 |
| `Coalition_Wars_xlmod.h3m` | balanced_unknown | Impossible | 人类 blue，最强AI 11302 vs 人类 115644 |
| `Conquest_of_Achenar_xlmod.h3m` | balanced_unknown | Impossible | 人类 blue，最强AI 13370 vs 人类 70851 |
| `Cyrodil_xlmod.h3m` | balanced_unknown | Impossible | 人类 blue,teal，最强AI 12011 vs 人类 182547 |

## 收集状态

- 已收反馈：0 条（`feedback.csv` 目前只有表头）
- 下一次对比命令：

  ```
  python3 tools/battlesim/compare_feedback.py reports/2026-12-27-balance-scan.tsv tools/battlesim/feedback/feedback.csv
  ```
- 判定口径、参数校准方法与局限见 `tools/battlesim/feedback/README.md`。
