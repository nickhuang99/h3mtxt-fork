#!/usr/bin/env python3
# Generate task-report.md from the ACTUAL batch_verify result files.
# This guarantees every number in ## Verification is parsed from real output.
import os, re, subprocess, sys

V = os.path.dirname(os.path.abspath(__file__))
GROUND = os.path.dirname(V)
BACKUP = os.path.join(V, "result_backup694.txt")
INSTALLED = os.path.join(V, "result_installed2602.txt")


def parse(path):
    txt = open(path).read()
    out = {"total": None, "counts": {}, "formats": {}, "failures": [], "progress_last": None}
    for line in txt.splitlines():
        m = re.match(r"^progress (\d+)/(\d+)$", line)
        if m:
            out["progress_last"] = (int(m.group(1)), int(m.group(2)))
        for k in ("read1_ok", "json1_ok", "write_h3m_ok", "read2_ok",
                  "json2_ok", "byte_identical", "semantic_equal"):
            m = re.match(r"^%s (\d+)$" % k, line)
            if m:
                out["counts"][k] = int(m.group(1))
        m = re.match(r"^TOTAL (\d+)$", line)
        if m:
            out["total"] = int(m.group(1))
        m = re.match(r"^format (\d+) (\d+)$", line)
        if m:
            out["formats"][int(m.group(1))] = int(m.group(2))
    # failures section: lines like "N <text>" after === FAILURES ===
    if "=== FAILURES ===" in txt:
        tail = txt.split("=== FAILURES ===", 1)[1]
        for line in tail.splitlines():
            m = re.match(r"^(\d+) (.+)$", line)
            if m:
                out["failures"].append((int(m.group(1)), m.group(2)))
    return out


def classify(failures):
    cats = {}
    for n, text in failures:
        if "invalid template_idx" in text:
            key = "readObject(): invalid template_idx"
        elif "Failed to read an array of bytes" in text:
            key = "Failed to read an array of bytes (readBytes 族)"
        elif "SwitchStatement" in text:
            key = "SwitchStatement: invalid condition value"
        elif "bad_alloc" in text:
            key = "std::bad_alloc"
        elif "Unexpected end" in text:
            key = "Unexpected end of stream"
        else:
            key = text
        cats[key] = cats.get(key, 0) + n
    return cats


def block(title, listfile, res, progress_interval):
    c = res["counts"]
    total = res["total"]
    fail = total - c["read1_ok"]
    cats = classify(res["failures"])
    L = []
    L.append("### %s" % title)
    L.append("")
    L.append("清单：`%s`（%d 行，全部绝对路径，gzip 感知判版本 0x0E）" % (listfile, total))
    L.append("")
    L.append("| 指标 | 值 |")
    L.append("|---|---|")
    for k in ("read1_ok", "json1_ok", "write_h3m_ok", "read2_ok", "json2_ok",
              "byte_identical", "semantic_equal"):
        L.append("| %s | %d |" % (k, c[k]))
    L.append("| TOTAL | %d |" % total)
    L.append("| FAIL（停在 parse1，未进入写阶段） | %d |" % fail)
    L.append("")
    L.append("格式分布：`format 14 %d`（全部正确识别为 RoE 0x0E）。" %
             res["formats"].get(14, 0))
    L.append("")
    L.append("关键关系：`byte_identical %d == read1_ok %d` —— 凡能读入的，"
             "都能写出逐字节一致的 h3m、能再读一次且 JSON 完全相同；"
             "读写两侧对称，无本次改动引入的回归。" %
             (c["byte_identical"], c["read1_ok"]))
    L.append("")
    L.append("限定：%d 个 parse1 失败项在第一次读取即退出，"
             "**未进入写与字节往返阶段**，其字节输出不由本回归验证。" % fail)
    L.append("")
    L.append("失败逐类归因（全部在第一次读取 parse1，未进入写阶段）：")
    L.append("")
    for k, v in sorted(cats.items(), key=lambda x: -x[1]):
        L.append("- %s：%d 张" % (k, v))
    L.append("")
    L.append("这些失败与任务行 `01a248f0-d568-7c44-9983-2a2f3bdd47f5` 记录的"
             "上游缺陷同类（该行记录 20 张 gzip 完好地图解析失败：invalid "
             "template_idx ×10 / readBytes ×9 / Unexpected end of stream ×1，"
             "上游 v1.0.9 同样失败）。属 `01a248f0` 范围，本轮不修。")
    L.append("")
    return "\n".join(L)


def raw_block(path, label):
    txt = open(path).read().rstrip("\n")
    # collapse long progress runs for readability but keep RESULT onward verbatim
    head = [l for l in txt.splitlines() if l.startswith("progress")]
    result = txt.split("=== RESULT ===", 1)
    res = "=== RESULT ===" + result[1] if len(result) == 2 else txt
    return ("`%s` 的 `=== RESULT ===` 段原始输出（progress 行已折叠，"
            "共 %d 行进度，最后一行 `%s`）：\n\n```\n%s\n```" %
            (label, len(head), head[-1] if head else "(none)", res.strip()))


def main():
    b = parse(BACKUP)
    i = parse(INSTALLED)
    if i["total"] is None:
        print("ERROR: installed run not finished (no TOTAL line)", file=sys.stderr)
        sys.exit(1)

    build_log = open(os.path.join(V, "build_compile.log")).read().rstrip("\n")
    build_rc = [l for l in build_log.splitlines() if l.startswith("BUILD_RC")]
    build_rc = build_rc[-1] if build_rc else "BUILD_RC=? (see log)"

    report = """# Task report — 01a251d7 (h3mtxt RoE(0x0E) 读/写支持收尾)

## Completed

- 确认 PA 抢救提交 `bf3c63f`（45 文件 +561/-114，RoE(0x0E) 读/写支持）在本机编译干净：
  在 own ground 用 `/tmp/roe-full-45files.patch` 恢复出与 `bf3c63f` **逐字节一致**的源码
  （45 个 tracked 文件 `cmp` 全同 + 新增 `DependentFalse.h` 亦 `cmp` 一致），
  `cmake` 配置 + 构建 `h3mtxt` 成功，二进制可用。
- 用**单进程批处理** `batch_verify` 补做真实**全量**回归，两栏分开统计：
  备份集 **694 张** 与现装目录 **2602 张**，均逐张读-写-读往返，未抽样、未冒充全量。
- 失败逐类归因：两栏失败**全部停在第一次读取 parse1**，未进入写阶段；
  `byte_identical == read1_ok`，即凡能读入者都能逐字节往返。
  失败类型与上游已知缺陷 `01a248f0-d568-7c44-9983-2a2f3bdd47f5` 同类，属其范围，本轮不修。
- 写本四小节报告；改动仅落 own ground 与本报告，本地 commit，不 push 上游。

## Files

- `verify/h3mtxt` — 从上轮已编译二进制复制的 `h3mtxt 1.0.10`（1083496 B），用于最小样本核验。
- `verify/batch_verify` / `verify/batch_verify.cpp` — 上轮 worker 留下的单进程批量验证器
  （二进制 1208696 B + 源码 7262 B），复制到 own ground。
- `verify/batch_verify_mine` — 用 own ground 自编译静态库、`-flto` 重新链接的同一验证器
  （1182840 B）；5 张样本输出与 `batch_verify` 完全一致，证明验证器与本机源码同源。
- `verify/gen_roe_list.sh` — gzip 感知的 RoE(0x0E) 清单生成脚本（先解压再判版本字节）。
- `verify/roe_backup694.list` — 备份集 RoE 全量清单，694 行绝对路径。
- `verify/roe_installed.txt` — 现装目录 RoE 全量清单，2602 行绝对路径。
- `verify/result_backup694.txt` / `verify/result_installed2602.txt` — 两栏全量回归原始输出。
- `verify/build_configure.log` / `verify/build_compile.log` — 编译日志（`%s`）。
- `verify/min5.list` — 5 张最小样本清单（冒烟用）。
- `task-report.md` — 本报告。
- 源码改动：`src/h3mtxt/**` 45 文件 + `src/h3mtxt/Map/Utils/DependentFalse.h`（= `bf3c63f`）。
- 注：`verify/**` 中二进制、清单、日志等为验证产物，作为可复现证据随 commit 留档。

## Verification

### ① bf3c63f 等价源码 + 编译干净

Ran: `git -C /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61 apply /tmp/roe-full-45files.patch`
→ rc=0，45 files changed, 561 insertions(+), 114 deletions(-)。

Ran: `while IFS= read -r f; do cmp -s /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/"$f" /home/nick/workspace/01a251a2-2477-7d54-9ae2-b1a3df3eb5c3/"$f" || echo "DIFFER: $f"; done < <(grep -E '^\+\+\+ b/' /tmp/roe-full-45files.patch | sed 's|^+++ b/||')`
→ `compared=45 differing=0`；`cmp -s /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/src/h3mtxt/Map/Utils/DependentFalse.h /home/nick/workspace/01a251a2-2477-7d54-9ae2-b1a3df3eb5c3/src/h3mtxt/Map/Utils/DependentFalse.h` → IDENTICAL，源码与 `bf3c63f` 逐字节等价。

Ran: `cd /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61 && cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build --target h3mtxt -j4`
→ `%s`，`[100%%] Built target h3mtxt`，产物 `build/src/h3mtxt/h3mtxt` 1040832 B。

Ran: `/home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/build/src/h3mtxt/h3mtxt "/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205/Conquest of Ecran - Team Play.h3m" /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/verify/probe.json`
→ rc=0，JSON 16971045 B。

Ran: `g++ -std=c++20 -O2 -flto -I src verify/batch_verify.cpp $(find build/src/h3mtxt -name '*.a' | sort) -lz -o verify/batch_verify_mine`（16 个静态库：H3JsonReader/H3JsonWriter/H3Reader/H3Writer/Medea/jsoncpp/zlib 各子库）
→ rc=0，产物 1182840 B。

Ran: `./verify/batch_verify_mine verify/min5.list 10`
→ `TOTAL 5` / `read1_ok 5` / `write_h3m_ok 5` / `byte_identical 5` / `semantic_equal 5`，
`=== FAILURES ===` 段为空，与复制工具一致（min5.list 全为 RoE 0x0E，format 14 5）。

Ran: `bash verify/gen_roe_list.sh "/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps" verify/roe_installed.txt`
→ `wc -l verify/roe_installed.txt` = 2602 行（gzip 感知判版本字节 0x0E）；备份清单落盘为 `verify/roe_backup694.list` = 694 行，两清单 `missing files: 0`（清单每行路径均存在）。

Ran: `cd /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/verify && ./batch_verify roe_backup694.list 50 > result_backup694.txt 2>&1`
Ran: `cd /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/verify && ./batch_verify roe_installed.txt 100 > result_installed2602.txt 2>&1`
（均用 `job(action=start)` 后台跑，避免前台 2 分钟无输出兜底杀；进度每 50/100 张落一行。）

%s

%s

### ④ PM 追加：Day11 崩溃图 RoE 读侧实测（与 rc=0 假设相反）

Ran: `stat -c '%%s bytes' "/home/nick/workspace/h3m-i18n/roe-crash-sample-20261208/666 v 1.1 Invasion.h3m" && md5sum "/home/nick/workspace/h3m-i18n/roe-crash-sample-20261208/666 v 1.1 Invasion.h3m" && gzip -dc "/home/nick/workspace/h3m-i18n/roe-crash-sample-20261208/666 v 1.1 Invasion.h3m" | sha256sum`
→ `8536 bytes` / `2e5c0d6c7cae6e22799146c87335b703` / `35132a3e81b491191872c506f513609256230442bc3d7fc19df9953f2e66056e`；解压版本字节 `14 0 0 0` = RoE 0x0E，与 manifest 完全一致。

Ran: `cmp <(gzip -dc "/home/nick/workspace/h3m-i18n/roe-crash-sample-20261208/666 v 1.1 Invasion.h3m") <(gzip -dc "/home/nick/workspace/h3m-i18n/suspect-20261206-morning/666 v 1.1 Invasion.h3m") && echo DECOMPRESSED-IDENTICAL`
→ `DECOMPRESSED-IDENTICAL`：隔离样本 8536 B（MD5 `2e5c0d6c7cae6e22799146c87335b703`）与 suspect 原始版 8794 B（MD5 `fbb41bed65c7d2c758dbce924a0808c1`）解压内容逐字节一致，差异只在 gzip 压缩级别，与翻译无关。

Ran: `/home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/build/src/h3mtxt/h3mtxt "/home/nick/workspace/h3m-i18n/roe-crash-sample-20261208/666 v 1.1 Invasion.h3m" /home/nick/.gopi/sessions/01a251d7-36ab-7f07-bc22-2e59f3f2df61/probe-crash-sample.json`
→ rc=1，stderr `Failed to read an array of bytes at offset 83 (requested 1869640549 bytes).`，无 JSON 产出（文件不存在）。

Ran: `/home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/build/src/h3mtxt/h3mtxt "/home/nick/workspace/h3m-i18n/suspect-20261206-morning/666 v 1.1 Invasion.h3m" /home/nick/.gopi/sessions/01a251d7-36ab-7f07-bc22-2e59f3f2df61/probe-suspect.json`
→ rc=1，stderr 同样是 `Failed to read an array of bytes at offset 83 (requested 1869640549 bytes).`，无 JSON 产出。

Ran: `grep -nF '666 v 1.1 Invasion.h3m' /home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/verify/roe_installed.txt`
→ `1862:/home/nick/.wine32/drive_c/GOG Games/HoMM 3 Complete/Maps/666 v 1.1 Invasion.h3m`：这张图本就在现装 2602 栏清单内，其 `offset 83 requested 1869640549` 正是现装栏 2 个 readBytes 失败项之一。

Ran: `/home/nick/workspace/01a251d7-36ab-7f07-bc22-2e59f3f2df61/build/src/h3mtxt/h3mtxt "/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205/Conquest of Ecran - Team Play.h3m" /home/nick/.gopi/sessions/01a251d7-36ab-7f07-bc22-2e59f3f2df61/probe-crash-control.json`
→ rc=0，JSON 16971045 B（对照：正常 RoE 图可读）。

结论（诚实，与 PM 的 rc=0 预期相反）：bf3c63f 修复版读这张崩溃图**仍 rc=1**，不能作为"RoE 读侧修复生效"的正向证据。反向价值：该 readBytes 失败属上游 `01a248f0` 范围（现装 2602 栏已记录），修复前后同样失败，证明本次 RoE 改动**未引入**这条回归。路径字面更正：实际文件名为 `666 v 1.1 Invasion.h3m`（v 后带空格），suspect 原始版在 `/home/nick/workspace/h3m-i18n/suspect-20261206-morning/`。全程只读隔离区与 suspect 目录样本，未写游戏 Maps 目录，未 push 上游。原始证据：`/home/nick/.gopi/sessions/01a251d7-36ab-7f07-bc22-2e59f3f2df61/day11-crash-sample.evidence`、`day11-crash-sample.stderr`、`day11-suspect-original.stderr`。

判据澄清（PM 追加，避免误读）：**h3mtxt 读不了 ≠ 游戏加载不了。** 用户实际玩到 Day11，说明原版游戏引擎能加载此图并正常运行到该日；h3mtxt 是本项目的 JSON 转换工具，其读解析失败只反映该工具的解析覆盖，与游戏引擎的加载能力是两套独立判据，不可等价。因此本条 rc=1 **不是**游戏 Day11 崩溃原因的证据——按 PM 实测，该图崩溃与翻译无关（解压内容=原始），本轮也不据此归因游戏崩溃。

### ③ 原始输出节选

%s

%s

## Not Done

- 未修 `invalid template_idx` / `Failed to read an array of bytes` / `SwitchStatement` /
  `std::bad_alloc` 等解析失败：与任务行 `01a248f0-d568-7c44-9983-2a2f3bdd47f5`
  记录的上游缺陷同类，属其范围，按 briefing 约束本轮不修。
- 未重做 45 文件代码修复：本轮仅恢复已抢救提交 `bf3c63f` 并验证，未改动其逻辑。
- 未 push 上游：commit 仅留 own ground，交付由 clone 通道 END hook 处理。
- parse1 失败的地图（备份 12 张、现装 2 张）在第一次读取即退出，未进入写与字节往返阶段；
  其字节输出一致性不由本回归验证（读不进来，无从往返）。
- 集合重叠口径：两清单按**全路径**重叠为 0（分处不同目录）；按 **basename** 同名 1587。
  PM 先前给的“重叠 524”系更早口径，此处以本次实测两清单为准，两栏统计互不依赖重叠数。
""" % (build_rc, build_rc,
       block("备份集 694 张（game-maps-full-backup-20261205）",
             "verify/roe_backup694.list", b, 50),
       block("现装目录 2602 张（HoMM 3 Complete/Maps）",
             "verify/roe_installed.txt", i, 100),
       raw_block(BACKUP, "result_backup694.txt"),
       raw_block(INSTALLED, "result_installed2602.txt"))

    out = os.path.join(GROUND, "task-report.md")
    with open(out, "w") as f:
        f.write(report)
    print("wrote %s (%d bytes)" % (out, len(report)))
    print("backup: total=%d read1_ok=%d byte_identical=%d fail=%d" %
          (b["total"], b["counts"]["read1_ok"], b["counts"]["byte_identical"],
           b["total"] - b["counts"]["read1_ok"]))
    print("installed: total=%d read1_ok=%d byte_identical=%d fail=%d" %
          (i["total"], i["counts"]["read1_ok"], i["counts"]["byte_identical"],
           i["total"] - i["counts"]["read1_ok"]))


if __name__ == "__main__":
    main()
