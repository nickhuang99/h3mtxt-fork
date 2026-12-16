> **⚠ 撤回 / RETRACTED（2026-12-14，行 01a27184-6df5-7d43-aa38-0e5da749b554）**
>
> 本文的「starting_hero/name >=21 字节必崩 / 20 字节硬限制」结论**已被 486 张全量实测推翻**：
> CRASH 组 19 张该字段全部 ≤20 字节（多数 5-7），PASS 组 14 张 >20 字节（最长 85，
> Final_Fantasy5_world1.h3m 85B 不崩 vs Freeport 5B 崩）。「加 20 字节硬限制」不是修复。
> 崩溃根因：**未查明**。证据：`/home/nick/.gopi/sessions/01a27184-6df5-7d43-aa38-0e5da749b554/artifacts/scan-recount.txt`
> 账本行 01a26ee2 的 briefing 已前置本撤回块（payload_revised，2026-12-14 20:01）。

| # | map | field | before | bytes | after | bytes |
|---|---|---|---|---|---|---|
| 1 | `Freeport.h3m` | `players.teal.starting_hero.name` | `Sui Zha Long Xi Qiong` | 21 | `Sui Zha Long` | 12 |
| 2 | `Gobelin.h3m` | `players.red.starting_hero.name` | `Shu cuo meng ling fei` | 21 | `Shu Cuo Meng Lingfei` | 20 |
| 3 | `Lunar Moth.h3m` | `players.blue.starting_hero.name` | `Yi Ying Wu Niao Cuo Shi` | 23 | `Yi Ying Wu Niao Cuo` | 19 |
| 4 | `Random Map.h3m` | `players.teal.starting_hero.name` | `Human Representative 5` | 22 | `Human Rep. 5` | 12 |
| 5 | `Rescuing the Sorceress.h3m` | `players.blue.starting_hero.name` | `Luo Jiang Ju Qian Meng` | 22 | `Luo Jiang Meng` | 14 |
| 6 | `cuxygtol altoqxg3.h3m` | `players.red.starting_hero.name` | `Tian Rong Jian Kan Jiang` | 24 | `Tian Rong` | 9 |
| 7 | `night 1001.h3m` | `players.blue.starting_hero.name` | `Yang Miao Zhen Yin Gai` | 22 | `Yang Miao Zhen Gai` | 18 |
| 8 | `倚天屠龙记.h3m` | `players.green.starting_hero.name` | `Hua Mountain Sect Leader` | 24 | `Hua Mountain Leader` | 19 |
| 9 | `倚天屠龙记.h3m` | `players.red.starting_hero.name` | `White-Browed Eagle King` | 23 | `White-Browed Eagle` | 18 |
| 10 | `天龙八部08版.h3m` | `players.green.starting_hero.name` | `Granny Ping and Granny Rui` | 26 | `Granny Ping and Rui` | 19 |
| 11 | `天龙八部08版.h3m` | `players.orange.starting_hero.name` | `Holy Envoy of Lingjiu Palace` | 28 | `Envoy of Lingjiu` | 16 |
| 12 | `太平天国之民族危机2010.h3m` | `players.tan.starting_hero.name` | `Chen Kai-Wen Mao Allied Army` | 28 | `Hong Xiuquan Army` | 17 |
| 13 | `太平天国之民族危机2010.h3m` | `players.teal.starting_hero.name` | `Imperial Japanese Expeditionary Force` | 37 | `Xianfeng Emperor` | 16 |
| 14 | `太平天国之民族危机2010联盟版.h3m` | `players.tan.starting_hero.name` | `Chen Kai-Wen Mao Allied Army` | 28 | `Hong Xiuquan Army` | 17 |
| 15 | `太平天国之民族危机2010联盟版.h3m` | `players.teal.starting_hero.name` | `Imperial Japanese Expeditionary Force` | 37 | `Xianfeng Emperor` | 16 |
| 16 | `太平天国之民族危机挑战版.h3m` | `players.tan.starting_hero.name` | `Chen Kai-Wen Mao Allied Army` | 28 | `Hong Xiuquan` | 12 |
| 17 | `新圣斗士---黄金十二宫.h3m` | `players.teal.starting_hero.name` | `The Pope -- the real Saga` | 25 | `Pope of True Saga` | 17 |
| 18 | `灭鬼记.h3m` | `players.red.starting_hero.name` | `Lonely Seeker of Defeat` | 23 | `Lone Seeker of Loss` | 19 |
| 19 | `第二章中部：宫古岛疑云(1).h3m` | `players.red.starting_hero.name` | `Major General Liu Xiaowu` | 24 | `Maj. Gen. Liu Xiaowu` | 20 |
| 20 | `第二章中部：宫古岛疑云.h3m` | `players.red.starting_hero.name` | `Major General Liu Xiaowu` | 24 | `Maj. Gen. Liu Xiaowu` | 20 |

count=20  all<=20=True  max_after=20
