# RoE (0x0e) 白名单探针 — 实测报告

**任务 ground**：`01a248f4-4cee-7e29-9b88-c81ee6fc26d5`（CLONE，branch `master`，cut at `bf3d55b`）
**报告日期**：2026-12-06
**性质**：只读探针（probe），**不实现 RoE、不查字段规范、不改共享 checkout**。

---

## 1. 结论摘要（先给结果）

**只放开 `H3MReader.cpp` / `H3MWriter.cpp` 的格式白名单，不能让 h3mtxt 支持 RoE。** 在探针副本里做这一处改动后，4/4 张 RoE(0x0e) 图仍然全部失败，错误从 `H3MReader: invalid MapFormat` 变成 `Failed to read an array of bytes.`。用 `readBytes` 计数探针定位到：崩点是一次 `readBytes` 请求 `2171137` 字节，而此时按当前代码的 AB/SoD 布局已经消费了 `bytes_read_so_far=167`（其中纯 `readBytes` 口径 `via_readbytes=150`）。对最小样本 `Peasant Rebellion.h3m` 逐字节手算，`basic_info` 恰好 148 字节，`player0` 从第 148 字节开始，错误长度字段 `2171137` 来自第 163 字节起的 4 字节 `01 21 21 00`（小端 = `0x00212101`）——这是读取布局与 RoE 实际布局错位后把一个普通字节序列当成字符串长度的结果。

这证明白名单不是 RoE 支持的瓶颈：真正缺的是 RoE 自己的字段解析布局。本探针**不推断、也不实现**该布局。

---

## 2. 边界声明（重要，避免误读）

- **未实现 RoE**：本探针没有添加任何 RoE 解析代码，只改了两处白名单条件和加了两处临时计数语句，全部落在会话目录的 throw-away 副本里。
- **未查字段规范**：本报告对字段布局的所有描述，都来自**当前仓库里已经实现的 AB/SoD 读取代码**（`H3MReader::readMapBasicInfo` / `readPlayerSpecs`）以及从地图原始字节的逐字节复算。没有参考 HoMM3 RoE 格式的外部文档或规范。
- **只对少数样本下确定性结论**：4 张样本用于证明"错误性质变化"和"错位定位"，**不代表对 RoE 地图真实内容/可玩性的结论**。
- **共享 checkout 一个字节未改**：见第 8 节 `sha256sum -c` 与 `git status` 核对。

---

## 3. 规模背景：RoE 在样本库中的占比

地图库：`/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205`，共 2401 个 `.h3m` 文件。

按每个文件解压后 payload 首字节（格式版本）统计（脚本：`python3 zlib.decompress(raw, 31)`，gzip 单成员流）：

```
format=0x0e (RoE)  count=694
format=0x15 (AB)   count=334
format=0x1c (SoD)  count=1370
解压失败           count=3
```

**RoE = 694 / 2401**（与 epic 背景数字一致）。3 个解压失败的文件为 `国王万岁.h3m`、`Time laps(alies).h3m`、`Divided Loyalties 2.h3m`，不影响本结论。

注：若用 `gzip` 流式只读前 4 字节，会数出 688——差的 6 个是 gzip 多成员/流式边界导致首读不足 4 字节；以 zlib 全解压口径 694 为准。

---

## 4. 证据产物清单（全部在本分支一个 commit 里）

| 文件 | 作用 |
|---|---|
| `roe-probe/patches/01-whitelist.patch` | 探针 A 的 unified diff：仅两处白名单放开 |
| `roe-probe/scripts/apply-probes.py` | 4 个锚点精确替换（白名单 ×2 + 双计数 ×2），锚点数不对即非零退出 |
| `roe-probe/scripts/payload-math.py` | payload 逐字节手算：`basic_info=148`、`player0@148`、`requested` 来源 |
| `roe-probe/scripts/run-probe.sh` | 一键复现：建 baseline 与 patched 两个 throw-away 副本、两次 Release 编译、跑 4 样本 |
| `roe-probe/shared-checkout.sha256` | 三个探针目标源文件在共享 checkout 的哈希清单，供 `sha256sum -c` |
| `roe-probe/REPORT.md` | 本报告 |

实测原始输出（非交付物，放会话目录）：

- `/home/nick/.gopi/sessions/01a248f4-4cee-7e29-9b88-c81ee6fc26d5/probe-run.log`
- `/home/nick/.gopi/sessions/01a248f4-4cee-7e29-9b88-c81ee6fc26d5/probe-results.txt`

---

## 5. 探针设计

### 5.1 探针 A — 白名单放开（唯一功能改动）

见 `roe-probe/patches/01-whitelist.patch`。两处条件各加一行 `map_format != MapFormat::RestorationOfErathia &&`：

- `src/h3mtxt/H3Reader/H3MReader/H3MReader.cpp:11`
- `src/h3mtxt/H3Writer/H3MWriter/H3MWriter.cpp:16`

`apply-probes.py` 对这两处做精确字符串替换，每处期望恰好 1 个锚点，否则报错退出，防止静默误打。

### 5.2 探针 B — readBytes 双计数

在 `src/h3mtxt/H3Reader/H3ReaderBase/H3ReaderBase.cpp` 加两个计数器：

- `g_bytes_read_so_far`：`readByte()` 单字节读 + `readBytes()` 批量读的**总计**
- `g_bytes_via_readbytes`：**只算** `readBytes()` 批量读

`readBytes` 失败时 `fprintf(stderr, "[PROBE] readBytes failed: bytes_read_so_far=%zu via_readbytes=%zu requested=%zu gcount=%ld\n", g_bytes_read_so_far, g_bytes_via_readbytes, requested, static_cast<long>(gcount));`，然后照原样抛 `std::runtime_error("Failed to read an array of bytes.")`。

**为什么是两个计数器**：briefing 给的定位数字是 `150`，而实测总计数是 `167`。双计数证明 `150` 是**纯 `readBytes` 口径**（`via_readbytes=150`），`167` 是**含 `readByte` 单次读的总口径**（`150 + 17`），两者都对，口径不同。见第 7 节复算。

计数器用 `std::size_t`，避免畸形长度字段导致回绕。

---

## 6. 实测结果：4/4 错误性质变化

复现命令：

```bash
cd /home/nick/workspace/01a248f4-4cee-7e29-9b88-c81ee6fc26d5
bash roe-probe/scripts/run-probe.sh
```

编译器 `g++-13`，CMake `/snap/bin/cmake` 4.5.1，`-DCMAKE_BUILD_TYPE=Release`。**baseline build=0，patched build=0**（两次编译均成功）。

4 张 RoE 样本的 sha256：

```
6fafd1bdf07561f0264aaa3f753b0611374a9852317b81038fc8ccd78e3c5578  Peasant Rebellion.h3m
66db2a2512d9def3c68dcba4d1dd4d83a2dfc15f12bd41a1045fada5cd3e1b5e  Flowerpower.h3m
0f89057b38ea62da28d45877b0b5e0405708231a7ab811c62b6e4e8b0bea25bc  Quest for Glory.h3m
55a3bc6db6cb1155691ec48dd062345b621ffbb7afae509592285bc508bf94cf  0 shibby map!!!.h3m
```

### baseline（未改白名单）

```
baseline | Peasant Rebellion.h3m | exit=1 | H3MReader: invalid MapFormat
baseline | Flowerpower.h3m | exit=1 | H3MReader: invalid MapFormat
baseline | Quest for Glory.h3m | exit=1 | H3MReader: invalid MapFormat
baseline | 0 shibby map!!!.h3m | exit=1 | H3MReader: invalid MapFormat
```

### patched（只放开白名单 + 计数探针）

```
patched | Peasant Rebellion.h3m | exit=1 | [PROBE] readBytes failed: bytes_read_so_far=167 via_readbytes=150 requested=2171137 gcount=0
Failed to read an array of bytes.
patched | Flowerpower.h3m | exit=1 | [PROBE] readBytes failed: bytes_read_so_far=152 via_readbytes=135 requested=1919501856 gcount=0
Failed to read an array of bytes.
patched | Quest for Glory.h3m | exit=1 | [PROBE] readBytes failed: bytes_read_so_far=115 via_readbytes=97 requested=66047 gcount=0
Failed to read an array of bytes.
patched | 0 shibby map!!!.h3m | exit=1 | [PROBE] readBytes failed: bytes_read_so_far=118 via_readbytes=101 requested=6192641 gcount=0
Failed to read an array of bytes.
```

**判据满足**：4/4 从 `invalid MapFormat` 变成 `Failed to read an array of bytes.`。`gcount=0` 说明流里根本读不到所请求的字节数——请求长度本身是错位产生的垃圾值，不是真实的字符串长度。

---

## 7. 错位定位：bytes_read_so_far / requested

以最小样本 `Peasant Rebellion.h3m` 为例（证据最完整）：

```
bytes_read_so_far=167  (总口径)
via_readbytes=150      (纯 readBytes 口径，即 briefing 的 "150")
requested=2171137      (= 0x00212101)
gcount=0
```

- `requested=2171137` 是一次 `readBytes` 要读的字节数；流里只剩很少字节，`gcount=0`，抛错。
- 这个 2171137 不是 RoE 地图里某个合法字符串的长度，而是**按 AB/SoD 布局在错误偏移上读到的一段字节**。第 8 节用 payload 手算证明它来自 `player0` 起始后第 15 字节处的 4 字节 `01 21 21 00`。

### 双计数口径复算（为什么 150 vs 167）

对 `Peasant Rebellion.h3m`，按当前 AB/SoD 代码遍历到崩点：

通过 `readBytes` 读的（累计 `via_readbytes=150`）：

```
format(4) + size(4) + name_len(4) + name(17) + desc_len(4) + desc(111) = 144   ← basic_info 内的批量读
alignments(2)                                                          =   2   ← player0 bitset<2>
错位的 starting_hero.name_len(4)                                        =   4
                                                      合计               150
```

通过 `readByte` 单次读的（17 次）：

```
playable(1) + two_levels(1) + difficulty(1) + max_hero_level(1) = 4
player0: human(1)+computer(1)+behavior(1)+allow_random(1)+has_main_town(1) = 5
main_town: generate_hero(1)+town_type(1)+x(1)+y(1)+z(1) = 5
has_random_heroes(1) + hero_type(1) + portrait(1) = 3
                                                      合计 = 17
```

`150 + 17 = 167 = bytes_read_so_far`，两个计数器自洽。

**结论**：briefing 的 `bytes_read_so_far=150` 与实测 `via_readbytes=150` 一致，是纯 `readBytes` 口径；含 `readByte` 的总计为 167。二者都指向同一个崩点。

---

## 8. payload 手算：`basic_info=148`、`player0@148`、`requested` 来源

复现命令：

```bash
cd /home/nick/workspace/01a248f4-4cee-7e29-9b88-c81ee6fc26d5
python3 roe-probe/scripts/payload-math.py "/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205/Peasant Rebellion.h3m"
```

实际输出：

```
file_size=2523 payload_size=12841
format=0x0e playable=1 size=36 two_levels=0
name='Peasant Rebellion' desc_len=111 difficulty=0 max_hero_level=1
basic_info 结束于 offset 148  (format4+playable1+size4+twolvl1+name4+17+desc4+111+diff1+mhl1 = 148)
player0 起始字节 (offset 148): 01 00 01 00 01 02 03 00 00 ff 00 01 00 01 00 01 21 21 00 00 ff 00 00 00
player0: human=1 computer=0 behavior=0x01 alignments=00 01 allow_random=2 has_main_town=3
  main_town: generate_hero=0 town_type=0x00 coords=(255,0,1)
  has_random_heroes=0
  starting_hero: type=0x01 portrait=0x00 name_len=2171137 (0x00212101) name_prefix=b'\x00\xff\x00\x00\x00\x00\x00\x00\x00\xff\x00\x00\x00\x00\x00\x00\x00\xff\x00\x00\x00\x00\x00\x00'
  ==> requested=2171137=0x00212101 复算成功：该 4 字节长度字段正是错位后读到的值
  NOTE: 2171137 = 0x00212101; 原始 briefing 写的 0x00212041 (=2170945) 是十六进制笔误，十进制值 2171137 本身是对的
  num_nonspecific_placeholder_heroes byte @offset 167 = 0
```

### 逐字节定位

- `basic_info` 结束于 offset **148**：`4+1+4+1+4+17+4+111+1+1 = 148`，与 briefing 的 148 字节完全吻合。
- `player0` 从 offset **148** 开始，头 24 字节：`01 00 01 00 01 02 03 00 00 ff 00 01 00 01 00 01 21 21 00 00 ff 00 00 00`。
- 按当前 AB/SoD 布局遍历：human@148, computer@149, behavior@150, alignments@151-152, allow_random@153, has_main_town@154, main_town@155-159, has_random_heroes@160, hero_type@161, portrait@162, **name_len@163-166**。
- `payload[163:167] = 01 21 21 00`，小端 = `0x00212101` = **2171137** = 崩点 `requested`。
- 读完这个长度字段后偏移正好是 **167**，与探针 `bytes_read_so_far=167` 完全一致；下一步 `readBytes(name, 2171137)` 因流中无足够字节而抛错。

### briefing 的两处笔误（据实标注，不改数据）

1. **十六进制写法**：briefing 写 `2171137=0x00212041`。实测 `2171137 = 0x00212101`；`0x00212041 = 2170945`。十进制 `2171137` 是对的，十六进制那串是笔误。字节证据就是上面的 `01 21 21 00`。
2. **定位数字口径**：briefing 写 `bytes_read_so_far=150`。实测总计数 `167`、纯 `readBytes` 计数 `150`；`150` 对应 `via_readbytes`，口径不同，数字本身不假。

### 另外三张样本的 requested 来源（同样手法）

```
Flowerpower.h3m       basic_info@133  name_len=1919501856 (0x72694620)  ← ASCII " Fire" 错位
Quest for Glory.h3m   basic_info@91   player0 起始字节: 01 00 ff 01 01 02 04 00 00 ff 01 01 00 ff 01 01 21 04 00 00 ff 01 01 00
0 shibby map!!!.h3m   basic_info@99   name_len=6192641 (0x005e7e01)
```

每张图的 `requested` 都是错位后某个字节窗口被当作字符串长度，值随字节内容而变——进一步说明这不是一个"RoE 字符串真的这么长"，而是布局错位。

---

## 9. 共享 checkout 未污染核对

共享 checkout：`/home/nick/workspace/h3m-i18n/h3mtxt-fork`，分支 `dev-master`，HEAD `1b915cf92f9ae9268e02db53deefee585c7158c8`。

`sha256sum -c`（在共享 checkout 根目录执行，清单来自本分支 `roe-probe/shared-checkout.sha256`）：

```bash
cd /home/nick/workspace/h3m-i18n/h3mtxt-fork
sha256sum -c /home/nick/workspace/01a248f4-4cee-7e29-9b88-c81ee6fc26d5/roe-probe/shared-checkout.sha256
```

实际输出：

```
src/h3mtxt/H3Reader/H3MReader/H3MReader.cpp: OK
src/h3mtxt/H3Writer/H3MWriter/H3MWriter.cpp: OK
src/h3mtxt/H3Reader/H3ReaderBase/H3ReaderBase.cpp: OK
```

`git status --porcelain`（共享 checkout）：

```
 M examples/Minimap/src/thirdparty/lodepng
 M src/h3mtxt/thirdparty/jsoncpp
```

这两条 submodule 改动是 2026-12-05 就存在的既有状态，与本探针无关。三个探针目标源文件的工作树哈希 = 共享 HEAD `1b915cf` 的 blob 哈希 = 分支 cut 点 `bf3d55b` 的 blob 哈希（三者均为哈希 `0982a5298fef13affae2dca23b69e7c6a2f30ff1fb3b6aded1e62b8a73979f53`（H3MReader.cpp）、`4ce69eedbe1ab92b80345f294b65340062b8e5e5fde2b7c98342f2463a13a787`（H3MWriter.cpp）、`83ab3155436160e9e7913da8a8784590fe3f5c39c22c85b26abd4032a0b868b8`（H3ReaderBase.cpp），证明共享 checkout 和分支源码都未被本探针改动。

**探针的 C++ 副本只在会话目录** `/home/nick/.gopi/sessions/01a248f4-4cee-7e29-9b88-c81ee6fc26d5/probe-work/{baseline,patched}` 里生成和打补丁，用完即弃。`apply-probes.py` 的 `ROOT` 参数默认 `"."` 且由 `run-probe.sh` 显式指向 throw-away 副本，从不指向共享 checkout。

---

## 10. 复现步骤（完整命令）

```bash
# 1) 一键跑探针（baseline + patched 两次编译 + 4 样本）
cd /home/nick/workspace/01a248f4-4cee-7e29-9b88-c81ee6fc26d5
bash roe-probe/scripts/run-probe.sh
cat /home/nick/.gopi/sessions/01a248f4-4cee-7e29-9b88-c81ee6fc26d5/probe-results.txt

# 2) payload 手算（复算 basic_info/player0/requested）
python3 roe-probe/scripts/payload-math.py "/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205/Peasant Rebellion.h3m"

# 3) 共享 checkout 未污染核对
cd /home/nick/workspace/h3m-i18n/h3mtxt-fork
sha256sum -c /home/nick/workspace/01a248f4-4cee-7e29-9b88-c81ee6fc26d5/roe-probe/shared-checkout.sha256
git status --porcelain
```

### 关于源码基线的说明（可复现性的关键）

本分支 cut 点 `bf3d55b` 在 GCC 13 下**编不过**（缺后续 `4267fe2` 的 gcc13 构建修复）。为了让 `build=0` 可复现，`run-probe.sh` 的 `copy_src()` 从共享 checkout `tar` 只读复制到会话目录作为编译基线（共享 checkout HEAD `1b915cf` 含 `4267fe2` 修复）。`4267fe2` 是**构建修复，不是 RoE 改动**；三个探针目标文件在 `bf3d55b` 与 `1b915cf` 内容完全相同（第 9 节哈希为证），所以这个基线选择不改变探针语义，只是让编译能过。

`git submodule` 未在本 CLONE 初始化，`run-probe.sh` 从共享 checkout 只读复制 `jsoncpp` / `zlib` / `zstr` 三个 submodule 到 throw-away 副本（`cp`/`tar` 只读源，从不写源）。

---

## 11. 最终边界重申

- 本报告证明的是：**只放开白名单不足以支持 RoE**——4/4 样本错误性质变化 + 字节级错位定位，证据链完整。
- 本报告**不**声称：RoE 地图的真实字段布局、任何 RoE 图"本应"能读、或 h3mtxt 已支持 RoE。
- 本报告**未**：实现 RoE、查字段规范、改共享 checkout、新建常驻脚本/服务/定时任务。
- 全部交付物是本分支 `master` 上的一个 commit；探针源码、复现脚本、实测报告均在 `roe-probe/` 下，tree 干净。
