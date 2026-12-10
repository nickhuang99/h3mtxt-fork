# Root cause 报告 — 09:20 批 11 张翻译图 HD 引擎崩溃

调查任务：01a25d4d-d0c9-73bb-8ddd-f9bef69a4d86（[2/4] root cause）
时间：2026-12-10
调查性质：只读。游戏目录、崩溃样本、工具源码均零修改（见 §6）。

---

## 0. 一句话结论

**任务前提「变长写回时某个长度字段算错」被实测证伪。** 11 张崩溃件全部是
translated-508-v2 标准管线的忠实产物，每一处字符串长度字段都由
h3mtxt `writeString32` 用 `value.size()` 自动算对；用崩溃件自身的译文走同一条
管线重建，11/11 张产物 payload 与崩溃件**逐字节完全相同**。因此不存在一个
「算错的长度字段/写回分支」可供一次性修复；崩溃发生在 HD 引擎消费译文文本时，
离线无静态桥梁可定位具体字段，必须真人引擎实测二分。

---

## 1. 已读证据（Acceptance: REPORT.md 与 manifest 已读）

- `evidence/REPORT.md`（4380B，auto-filter-20261210）：11 张崩溃图字段总数与原版
  完全一致、唯一差异是文字段值；内部 title ≠ 文件名；给 root cause 的 5 条方向。
- `evidence/crash-evidence-manifest.json`：11 张崩溃件/原始件的路径、md5、title、
  diff 字段、byte_delta（+906…+22，dwutuh -120）。
- h3mtxt 二进制 md5 实测：`4a77b5dc58bd9d33d338c6deff85716e`（== 指定正确 md5）。

原始命令与输出见 `evidence/repro_minimal.log`、`evidence/repro_all11.log`。
manifest 里「diff_fields」列的是**字段名集合**（都是 `name`/`description` 等），
不是出现次数——例如安史之乱 diff_fields=[\"name\"]，实际有 12 处 name 被翻，
byte_delta=+25 是 12 处累积，见 §3。

---

## 2. 写回管线源码：没有任何「手工长度/偏移」分支（file:line）

生成 09:20 批的是 `pipeline.py`（不是 fork 里的 `edit_map.py`；后者是更晚的
通用工具，与这批无关）。逐行定位：

| 文件:行号 | 代码 | 作用 |
|---|---|---|
| `/home/nick/workspace/h3m-i18n/translated-508-v2-recovered/translated-508-v2/pipeline/pipeline.py:587-588` | `if any(b >= 0x80 for b in body): targets.append(...)` | 目标选择：物理判据「含任一 >=0x80 字节」，不碰长度 |
| `pipeline.py:611-618` | `# ---- splice ... no length maths`；`pieces.append(doc[cur:s]); pieces.append(b'"'+json_escape(trans[text])+b'"'); cur=e`；`patched=b''.join(pieces)` | 按字节 span 左到右拼接，注释明写「no length maths」，**不手算任何长度/偏移** |
| `pipeline.py:624` | `rc,err = encode_doc(patched, out_path, tag=tag)` | 交给 h3mtxt 重编码，长度由工具重算 |
| `pipeline.py:172-177` | `def json_escape(text)` | 只做控制字符转义，输出纯 ASCII 字节 |
| `h3mtxt-src/src/h3mtxt/H3Writer/H3WriterBase/H3WriterBase.cpp:50-53` | `writeString32`: `writeData(safeCastVectorSize<uint32_t>(value.size())); writeByteArrayImpl(...)` | **长度字段 = `value.size()`，自动算，无分支算错可能** |
| `H3WriterBase.cpp:44-47` | `writeString16` 同构 | 16 位长度字段同样自动算 |
| `H3ReaderBase.cpp:58-63` | `readString32`: `length = readInt<uint32_t>(); result.resize(length); readBytes(...)` | 读侧按 u32 长度取字节，自洽 |
| `H3Reader/H3MReader/readMap.cpp:12-13` | `basic_info.name = readString32(); basic_info.description = readString32();` | 地图名/说明走 32 位长度前缀 |

对照（与这批无关，仅备查）：`h3mtxt-fork/tools/edit_map.py:421-424` 的
`splices.sort(reverse=True)` + `text[:start]+literal+text[end:]` 也是 span 拼接，
`:436` 再交 h3mtxt 重编码；`:416` 的 `ensure_ascii=True` 只处理 GBK 低代理项载体，
同样不手算长度。

**结论**：整条 extract→splice→encode 链没有任何「长度字段赋值/偏移表更新」的
代码行。长度前缀只在 C++ `writeString32` 一处由 `value.size()` 生成。所谓
「某个长度字段算错导致崩溃」在这批产物的代码里**没有对应实现**。

---

## 3. 最小样本复现实测（Acceptance: 最小样本 + 真实命令 + 原始输出）

样本：`安史之乱.h3m`（manifest 中 delta 最小 +25B 的量级；basic name 中文
`安史之乱` → `An Lushan Rebellion`）。脚本 `evidence/repro_minimal.py` /
`evidence/repro_full.py`，日志 `evidence/repro_minimal.log` / `repro_full.log`。

### 3.1 长度字段直接读数（证「长度一致」而非「不一致」）

```
ORIG payload=20748 version=0x0000001c (28)
  0000: 1c 00 00 00 01 24 00 00 00 00 08 00 00 00 b0 b2
CRASH payload=20839 version=0x0000001c (28)
  0000: 1c 00 00 00 01 24 00 00 00 00 13 00 00 00 41 6e
```
`basic_info.name` 长度前缀位于 payload offset 10（format u32=0..3、
is_playable=4、map_size u32=5..8、has_two_levels=9）：原始 `08 00 00 00` = 8
字节 GBK `b0 b2 ca b7 d6 ae c2 d2`（4 个中文字），崩溃件 `13 00 00 00` = 19
字节 ASCII `An Lushan Rebellion`（19 字符）。**8 和 19 都与实际字节数完全相等，
长度字段正确。**

### 3.2 走完整同管线，逐字节复现崩溃件（决定性）

`repro_full.py` 用崩溃件自身的译文作 translation-cache（不调 API，等价于
09:20 批 cache 命中），走 `pipeline.py` 的 `json_unescape → json_escape →
splice → encode_doc`。实测输出（`evidence/repro_full.log`）：

```
h3mtxt = .../verify/h3mtxt md5 = 4a77b5dc58bd9d33d338c6deff85716e
targets (any byte>=0x80) = 12
  b0 b2 ca b7 d6 ae c2 d2 -> 'An Lushan Rebellion'
  cc c6 d0 fe d7 da -> 'Emperor Xuanzong of Tang'
  ... （共 12 处 name）
patched doc bytes = 655110 orig doc bytes = 655019
encode rc = 0
mine payload = 20839 crash payload = 20839
PAYLOAD BYTE-IDENTICAL = True
mine md5   = fd66142ae79197592a37a818e9c3b77b
crash md5  = fd66142ae79197592a37a818e9c3b77b
G1 readback rc = 0  re-encode rc = 0
G1 encode stable (doc equal) = True
```

即：崩溃件的每一个字节，都能由标准管线 + 它的译文精确重建。**崩溃件不是
「写坏了」的文件，它是管线的正确产物。**

### 3.3 11/11 全部复现（判定整批的关键）

`evidence/repro_all11.py` + `evidence/repro_all11.log`：

```
h3mtxt md5 = 4a77b5dc58bd9d33d338c6deff85716e
stem              targets    origB     crashB identical
Gantasillusion        105    30081      32762 YES
Kglx                  335   427236     435702 YES
五百年后                   91    423708     429951 YES
人在清华                  231    448103     454048 YES
反恐大决战                   29     78649      78932 YES
地大屠魔记                 297    252676     257935 YES
地狱之吼(JD)              134    466355     469031 YES
地狱之吼                  133    466049     468719 YES
安史之乱                   12     20748      20839 YES
特种兵训练场                 29     56248      56863 YES
dwutuh                  87    367340     369518 YES

ALL_11_BYTE_IDENTICAL = True
```

11 张（含唯一变小的 dwutuh -120B）全部 byte-identical。整批是同一条正确管线
的产物，不存在「只有某张的长度字段算错」的情况。

---

## 4. 错误机制（真根因的诚实定位）

- **不是**长度字段算错：§2 无此代码，§3 逐字节证明长度正确。
- **不是**「引擎乱指 bug」：该误判已由证据包实证撤回；崩溃确由翻译写回引入
  （原版不崩、翻译后才崩）。
- **能确定的**：HD 引擎在消费翻译后的文本字段时崩溃。既有 debug（见记忆 #41052）
  观察到 `Heroes3 HD.exe 0x0045D61D` / `HD_SOD.dll` 文本处理，寄存器
  `EDI="aven"`（0x6E657661）、读 0x1AFFFFFF 巨大值当地址——这是**症状**，
  不是已定位的字段。
- **不能离线确定的**：具体是哪一个字段/哪一段译文触发。扫描显示 11 张并无
  共同的文本模式：
  - 花括号失衡仅在 Gantasillusion（`{`4487 / `}`4473，差 14）出现；安史之乱
    `3314/3314`、dwutuh `90179/90179` 平衡却同样崩溃 ⇒ 非通用根因。
  - `aven` 命中分散（`Heavenly`/`helm_of_heavenly_enlightenment`/`Haven't`），
    且这些键/词在未翻译的原图和大量未崩溃地图上同样存在。
  - 结构合法（h3mtxt rc=0、G1 encode stable）、zh=0 全绿，仍崩。
- **静态桥梁不存在**：「字节结构合法」与「HD 5.8 引擎能建地图列表」之间没有任何
  离线可计算的判据。h3mtxt / VCMI 的静态自检**不能**预测 HD 引擎崩溃。
- **诚实标注**：引擎崩溃**离线不可复现**。本轮所有实测只证明了「长度字段一致 +
  逐字节复现」，**没有**、也无法在离线条件下复现引擎崩溃本身。任何「离线自检
  = 修好」的说法都是错误的，本报告不作此声称。

---

## 5. 整批能否一次性修好？——判定

**判定：不能基于「长度字段」一次性修好；是否存在别的「一次性修法」离线不可判定。**

1. 不存在「算错的长度字段」这个 bug，故针对它的「一次性修复」无对象可修。
2. 11 张无共同的结构/文本触发模式（花括号、长度方向、字段名、英文词频均不统一），
   没有证据支持「把某一类文本/某一个字段统一改掉就能让 11 张全部不崩」。
3. 唯一可靠的定位路径是**真人 HD 引擎实测二分**：对同一张崩溃图逐字段回退译文
   （把某字段换回原始 GBK）后建列表，找出触发崩溃的具体字段/字符串；在 11 张上
   交叉验证是同一个触发模式后，才谈得上批量修复规则。这属于下游 [3/4] 修复 +
   [4/4] 批量重翻 + 真人实测链，超出本只读调查的范围。
4. 可回滚性已具备：10+1 张崩溃件与原始 `.Maps` 件、字段级 diff 齐备（证据包），
   隔离样本未删，修复链可在干净副本上安全试验。

---

## 6. 零修改佐证（Acceptance: 游戏目录/代码/崩溃样本零修改）

```
# 游戏目录 Maps 快照（find -printf 排序后 md5），前后：
before md5=d3392e5f0dfe2db3fad06a02213a4541
after  md5=d3392e5f0dfe2db3fad06a02213a4541
entries=5377
cmp -s before after => SAME (zero modification)

# 11 张崩溃样本 md5：
cmp -s crash-samples-before.md5 crash-samples-after.md5 => SAME (zero modification)

# h3mtxt 二进制 md5：
4a77b5dc58bd9d33d338c6deff85716e
```
本轮全部产物只写在 worktree 的 `evidence/`（含脚本、日志、重建 h3m）与 session
evidence 目录。外部工具源码的既有工作区状态（`h3mtxt-fork` / `h3mtxt-src` 的
submodule 与 `roe-patch-full.diff`）是调查前就存在的，本轮未改动。

---

## 7. 交付物清单

- 本报告：`evidence/ROOT_CAUSE.md`（本 worktree）+ session evidence 副本 +
  `GOPI_TASK_REPORT_PATH`。
- 复现脚本：`evidence/repro_minimal.py`、`evidence/repro_full.py`、
  `evidence/repro_all11.py`。
- 原始输出：`evidence/repro_minimal.log`、`evidence/repro_full.log`、
  `evidence/repro_all11.log`。
- 快照：`evidence/game-maps-snapshot-{before,after}.txt`、
  `evidence/crash-samples-{before,after}.md5`。
- 重建产物：`evidence/minimal-full-en.h3m`、`evidence/repro-products/*.h3m`
  （供 [3/4] 修复链参考，非交付游戏目录）。
