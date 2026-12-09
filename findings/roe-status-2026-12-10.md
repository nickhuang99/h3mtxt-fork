# h3mtxt RoE (0x0E) 工具链状态盘点 — 2026-12-10

作者：agent A（session 9f02e537），操作员 2026-12-09 20:15 指令 T6。
所有数字为实测，命令与原始输出附后。

## 结论（一句话）

RoE (0x0E, Restoration of Erathia) 读写支持**已经实现并上线，且在 `gh/roe-support` 分支可用**：
正确二进制（md5 `4a77b5dc58bd9d33d338c6deff85716e`）对 RoE 样本
`Peasant Rebellion.h3m` 读 rc=0、写 rc=0、解压后 payload 逐字节 md5 相同
（`c9ac8d4e1e2a9609c542b03cd82af817`，12841 字节）。
但它**没有合并进 `gh/main` 或 `gh/utf8-carrier`**——"三分支都有 RoE"的说法不成立。

## 1. 三分支一致性核对（实测）

远端 `gh` = `ssh://git@ssh.github.com:443/nickhuang99/h3mtxt-fork.git`。

| 分支 | HEAD | 含 64651a4（完整 RoE 实现） | 说明 |
|---|---|---|---|
| `gh/main` | c326b69 | **NO** | 文档分支：`docs: document the two fork branches (utf8-carrier / roe-support)` |
| `gh/utf8-carrier` | 1b915cf | **NO** | 载体转换分支：UTF-8 直通 / `\udcNN` 转义边界 |
| `gh/roe-support` | 5d53103 | **YES** | RoE 完整实现分支，HEAD 为 `chore(verify): untrack the built verifier binaries` |
| local `master`（h3mtxt-fork 仓） | 059635a | NO | 探针提交：`probe: show RoE whitelist alone cannot enable h3mtxt (0x0e)` |
| local `dev-master` | c326b69 | NO | 与 gh/main 同 |
| origin/master（alexanderbelous 上游） | — | NO | 上游主线无 RoE |

核对命令（结果全为 `no` / `YES` 见上表）：
```
for r in refs/remotes/gh/main refs/remotes/gh/utf8-carrier; do
  git merge-base --is-ancestor 64651a4 "$r" && echo "YES $r" || echo "no $r"
done
git merge-base --is-ancestor 64651a4 refs/remotes/gh/roe-support  # YES
```

**结论**：RoE 支持在仓库里是"独立分支上线"状态，不在主干。要使用 RoE 功能，
必须用 `gh/roe-support` 分支构建，或切换到该分支的二进制。

## 2. offset83 / readBytes 缺陷：是什么、在哪出现、能否在本仓修

### 2.1 关键区分（最容易被误读的一点）

`059635a` 的探针报告证明的是：**只改格式白名单（H3MReader.cpp:11 / H3MWriter.cpp:16）
不足以启用 RoE**。在该"半成品补丁"上，4/4 RoE 样本从 `invalid MapFormat`
变成 `Failed to read an array of bytes`，报错：

```
[PROBE] readBytes failed: bytes_read_so_far=167 via_readbytes=150 requested=2171137 gcount=0
```

`requested` 是垃圾值（2171137 / 1919501856 / 66047 / 6192641），`gcount=0`，
说明字段解析偏移错位、流里根本读不到所请求的字节数。
`payload-math.py` 手算出 `basic_info=148`、`player0@148`、错位请求的 `0x00212101`。

### 2.2 但这个缺陷在完整实现里已经不存在

`64651a4`（`merge(roe): RoE(0x0E) read/write support + full regression`，
在 mapgen-research/h3mtxt-src 仓、也就是 `gh/roe-support`）是**完整实现**，
不是白名单补丁。实测同一张样本：

```
B=/home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt   # md5 4a77b5dc58bd9d33d338c6deff85716e
F="/home/nick/workspace/h3m-i18n/game-maps-full-backup-20261205/Peasant Rebellion.h3m"
"$B" "$F" /tmp/roe-repro.json        # rc=0，JSON 540080 字节，头: "format": 14, // Restoration of Erathia
"$B" /tmp/roe-repro.json /tmp/roe-repro.h3m   # rc=0
```

解压后 payload 逐字节比对（正确的口径，外层 gzip 流因压缩级别不同不能比 md5）：

```
gzip -dc "$F"            | md5sum   # c9ac8d4e1e2a9609c542b03cd82af817  -
gzip -dc /tmp/roe-repro.h3m | md5sum   # c9ac8d4e1e2a9609c542b03cd82af817  -
wc -c both                              # 12841 / 12841
```

**结论**：offset83 / readBytes 错位是"白名单补丁"这条错误路线上的缺陷，
完整实现（64651a4）已绕过它，RoE 读写逐字节无损。
因此这项**不需要在本仓再修**——它是已经解决的上游/历史问题，不是当前 open bug。

### 2.3 12 张失败样本的性质（与 682/694 的关系）

全量 694 张 RoE 备份里，682/694 读写回读字节一致（task 01a251d7 实测）。
12 张失败属同一族上游缺陷：3 invalid template_idx / 7 readBytes 族 /
1 SwitchStatement / 1 bad_alloc（见 bug 行 01a248f0 记录）。
这 12 张与白名单探针的 4 张样本不是同一批，但都是"格式 14 字段解析"边界，
正确二进制仍读不了。判定：**列为 h3mtxt 当前能力边界，不硬修**。

## 3. 二进制使用纪律（别混用）

| 二进制 | md5 | 用途 | 状态 |
|---|---|---|---|
| `mapgen-research/h3mtxt-src/verify/h3mtxt` | `4a77b5dc58bd9d33d338c6deff85716e` | RoE + 载体正确的成品 | **正确，用这个** |
| `h3mtxt-fork/build-native/src/h3mtxt/h3mtxt` | `edcd485786...`（旧值） | build-native 版 | **错误**：带 `\udcNN` 载体问题，对 RoE 报 invalid MapFormat |

本报告所有实测均用 md5 `4a77b5dc` 的版本。

## 4. edit_map.py 与 SOP 可用性

- `h3mtxt-fork/tools/edit_map.py`：SPAN 元数据改写工具，2026-12-09 已用于 A 改图
  （1 Age of Fears.h3m 3 处改动，工具自检 1/1 verified BY BYTES）。
- SOP：`/home/nick/.gopi/sessions/9f02e537-86d0-4a04-ada9-9d38e5cc0d8e/artifacts/sop-span-mapgen/SOP.md`
  （6239 字节，记忆 #40477）。仍是元数据改造型造图，非从零布局生成。

## 5. 待办 / 建议

1. 若需要 RoE 功能进入主干，把 `gh/roe-support` 合并进 `gh/main`——这是一次
   ref move，需操作员拍板，本报告不擅自执行。
2. 12 张 RoE 失败样本维持"能力边界"清单，不作为 bug 追踪（上游字段解析，
   非本项目可修）。
3. 使用 h3mtxt 一律核对 md5 = `4a77b5dc58bd9d33d338c6deff85716e`。
