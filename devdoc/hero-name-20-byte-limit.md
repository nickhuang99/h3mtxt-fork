<!-- doc-class: normative -->

> **⚠ 撤回 / RETRACTED（2026-12-14，行 01a27184-6df5-7d43-aa38-0e5da749b554）**
>
> 本文的「starting_hero/name >=21 字节必崩 / 20 字节硬限制」结论**已被 486 张全量实测推翻**：
> CRASH 组 19 张该字段全部 ≤20 字节（多数 5-7），PASS 组 14 张 >20 字节（最长 85，
> Final_Fantasy5_world1.h3m 85B 不崩 vs Freeport 5B 崩）。「加 20 字节硬限制」不是修复。
> 崩溃根因：**未查明**。证据：`/home/nick/.gopi/sessions/01a27184-6df5-7d43-aa38-0e5da749b554/artifacts/scan-recount.txt`
> 账本行 01a26ee2 的 briefing 已前置本撤回块（payload_revised，2026-12-14 20:01）。


# The 20-byte hero-name limit — measured, enforced, and why it is measured

**Task** `01a26ee2-d6ab-790e-8838-384e96df21a8` · measured 2026-12-13 on nick-sager.

> **2026-12-17 UPDATE — the enforced limit is now `<= 19` bytes (`NAME_MAX_BYTES = 19`).**
>
> Task `01a27cad-7874-744c-b41c-3281c1bb8864`. The 12-13 reading below
> (`<= 20` loads, 21 crashes) was a **single-map** measurement (Freeport alone).
> Engine bisection on 2026-12-17 (isolated prefix `.wine32-h3m-gate97` +
> Xvfb `:97`, never touching the operator's `.wine32` / `:0`) found a **second
> trigger condition** and tightened the safe boundary by one byte:
>
> - **Paired-map condition (12-17, 322d8f8a / b54886f1 / b662d2a2):** a map whose
>   `players/<color>/starting_hero/name` is **exactly 20 bytes**
>   (`Mage of the Mountain`, `Shu Dan Qi Sheng Hui`, `Master of the Forest`)
>   loads **NO_CRASH alone** (6/6) but **CRASHES** (3/3, `0x0045D61D`, log names
>   the map) when a partner translation map (`2e7c806a5b69449a9c735b01978f4b01-en.h3m`, Purge) is on
>   the SINGLE SCENARIO list. Field bisection (48 changed text fields) converged
>   on the single field `players/blue/starting_hero/name` (idx 4).
>   Length ladder `'A'*N`: 8 / 12 / 16 / 19 -> NO_CRASH; **20 -> CRASH**;
>   21 -> CRASH. Content-independent (`'A'*20`, digits, trailing space all crash;
>   an 8-byte value does not). 11/11 crash maps that had passed the old `<= 20`
>   guard carried a `starting_hero.name` of exactly 20 bytes.
> - **Single-map condition (12-13 / 12-14, Freeport alone):** re-tested 12-17 on
>   the Freeport `translated.h3m` ladder: 19 -> NO_CRASH, **20 -> NO_CRASH**,
>   21 -> CRASH (`0x0045D613`). Unchanged.
>
> **Can the two conditions be unified? Not from the evidence so far.** They are
> both real, measured, and differ in the partner presence and the crash signature/
> boundary. What IS unified is the *guard*: the strictest boundary that is safe
> under BOTH conditions is **`<= 19` bytes** — so `name_length_guard.py` now sets
> `NAME_MAX_BYTES = 19`, `NAME_TERMINATOR_BYTES = 0` (the 20-byte buffer holds the
> NUL terminator). The exact "20 bytes, single map alone" case remains an OPEN
> question (it did not crash on Freeport; whether another single-map partner
> could make 20 crash is unmeasured) — the guard refuses it as the conservative
> side, not as a claim that 20 alone always crashes. Recommended policy:
> **enforce `<= 19` for `starting_hero.name` everywhere**, report `heroes[]` /
> `custom_heroes[]` only (unchanged), and re-run the paired-map gate on any map
> 19 bytes or shorter if a crash still occurs.
>
> Evidence: `/home/nick/workspace/h3m-i18n/crash-bisect-20261217/REPORT.md` and
> `bis/` (55 variants + orig/tr JSON). Regression test:
> `translated-508-v2/pipeline/test_name_length_guard.py` covers
> 19 pass / 20 refuse / 21 refuse.

## The finding, in one paragraph

The HoMM3 **HD** engine copies a map's hero name into a **20-byte fixed buffer**.
A 21st byte makes it read past the end of that buffer and crash at `0x0045D613`.
The measurement that settles it is a one-directional discriminator over the
delivered corpus, cross-tabbed against the delivery's own `game_verified` verdict
(produced by loading every map into the SINGLE SCENARIO list — the exact stage
that crashes):

| container | PASS maps (485) | CRASH-ISOLATED (22) |
|---|---|---|
| `starting_hero.name` | max **20** bytes, **0** maps ≥21 | max 37 bytes, **16** maps ≥21 |
| `heroes[].name` | max 36, 9 maps ≥21 | max 37, 17 maps ≥21 |
| `custom_heroes[].name` | max 41, 12 maps ≥21 | max 39, 6 maps ≥21 |
| `placeholder_heroes[].name` | 0 (empty everywhere) | 0 |

So the buffer backs **`starting_hero.name` only**. The other two containers carry
36- and 41-byte values in maps that load perfectly, so enforcing 20 bytes on them
would refuse 21 delivered maps the engine demonstrably accepts — a rule nobody
could obey. That reading is what fixes the gate's scope, and it was taken BEFORE
the gate enforced anything (`evidence/container-vs-verdict.tsv`).

Raw evidence: `$HOME/.gopi/sessions/01a26ee2-d6ab-790e-8838-384e96df21a8/evidence/`.

## Is the 20 inclusive of a NUL terminator? — measured, and the answer is nuanced

**SUPERSEDED 2026-12-17: the enforced payload boundary is `<= 19` — see the update
block at the top.** The 12-13 text below records the earlier single-map reading. One PASS map
(`1937-1945.h3m`) carries a `starting_hero.name` of exactly **20** bytes and loads
into the scenario list; no PASS map reaches 21.

**But 20 is not sufficient either**, and saying otherwise would be a false claim:

- of the 22 CRASH-ISOLATED maps, **6 sit at exactly 20** (`哪吒闹海简单体验版`,
  `天王至尊`, `复国之路v1.0`, `The Heart of The Wood`, `火影忍者多人地图`,
  `Kangri`) — they crashed for some other reason, on signatures `0x0045D61D` /
  `0x0045D62A`;
- of the 5 CRASH maps whose signature is the `0x0045D613` address itself,
  **5 of 5 are ≥21**. That family is 100% explained by this limit.

So the honest statement is: **length ≥21 is sufficient to explain the
`0x0045D613` family, and 20 bytes is a payload limit that loads.** The gate
therefore used `<= 20` until 2026-12-17, when the paired-map condition above
showed a 20-byte payload crashing and the enforced limit became `<= 19`
(`NAME_MAX_BYTES = 19`); it does not claim to make a 19-byte name safe against
every failure path.

## The unit is BYTES

A CJK character is 2 bytes in GBK (3 in UTF-8); a CP1251 Russian letter is 1.
`len(str)` in Python is the wrong instrument, and getting that wrong is how a
22-byte name looks like an 11-character name. The gate counts the **on-disk byte
length of the string body after unescaping JSON escapes** (`\n` is one byte, not
two), because that is what h3mtxt writes and what the engine copies.

The regression test pins this directly: `test_multibyte_name_is_measured_in_bytes`
asserts that 12 CJK characters are 24 bytes and are REFUSED.

## Where the gate sits, and what it does with a violation

Two layers, both importing the ONE criterion (`name_length_guard.py`):

1. **`pipeline.py`'s writeback path**, inside `process_one`, on the document about
   to be encoded — i.e. **before any byte reaches disk**:

   ```python
   try:
       NLG.enforce(patched, name)
   except NLG.NameTooLong as e:
       rec['verdict'] = 'HERO_NAME_TOO_LONG'
       rec['hero_name_violations'] = e.violations
       rec['product_written'] = False
       sys.stderr.write(e.render() + '\n')
       return rec
   ```

   The row's manifest entry then carries `product_written: false`, so no
   downstream verifier goes looking for a file that was never written.

2. **`name_retranslate.py --apply`**, the constrained re-translation writer, runs
   the same `enforce` before its `h3mtxt` encode.

The SYS_PROMPT of both the pipeline and the re-translator now carries the budget
(rule 6 / rule 1), so a translator is TOLD the limit rather than having its output
clipped afterwards.

### Two fake fixes this refuses to make

- **TRUNCATION.** `Imperial Japanese Expeditionary Force` cut to 20 bytes is
  `Imperial Japanese Ex`; a CJK name cut at 20 bytes can split a UTF-8 sequence
  into an illegal one. So an over-long name is re-derived under a budget. The
  re-translator asks the model at `budget`, `budget-1`, `budget-2` on successive
  rounds, and only as a last floor drops WHOLE WORDS from the front
  (`shrink_whole_words`, recorded per field as `shrunk_whole_words`) — which is
  the same choice the prompt's rule 3 asks a translator to make. In this run that
  floor was reached **0 times**: all 20 rewrites came from the model.
- **EXCLUSION.** Dropping the too-long maps from the delivery is not a fix; all
  16 are still delivered.

## The 20 corrected fields

`evidence/11-before-after.md` carries the table; summary of the shapes:

| before (bytes) | after (bytes) | how |
|---|---|---|
| `Imperial Japanese Expeditionary Force` (37) | `Xianfeng Emperor` (16) | the source hero is 咸丰, so the epithet was wrong |
| `Chen Kai-Wen Mao Allied Army` (28) | `Hong Xiuquan Army` (17) | source is 洪秀全 |
| `Major General Liu Xiaowu` (24) | `Maj. Gen. Liu Xiaowu` (20) | standard abbreviation |
| `White-Browed Eagle King` (23) | `White-Browed Eagle` (18) | drop the rank noun |
| `Holy Envoy of Lingjiu Palace` (28) | `Envoy of Lingjiu` (16) | drop the palace |
| `The Pope -- the real Saga` (25) | `Pope of True Saga` (17) | rewrite the clause |

Every value is a complete-word English name; none is a fragment.

## Verification (all readings in the evidence directory)

| what | command | reading |
|---|---|---|
| before | `python3 name_length_guard.py scan /home/nick/diabloforum/maps/2026-12-13` | **20** fields >20 bytes, 507 maps, 0 unreadable (`01-scan-before.tsv`) |
| after | same, on the same directory | **0** fields >20 bytes, 507 maps, 0 unreadable, rc=0 (`09-scan-after-delivery.txt`) |
| structure | h3mtxt re-read of each rewritten map | 16/16 `rc=0` (`06-structure-and-assemble.txt`) |
| pipeline refuses | `python3 pipeline_refusal_demo.py` | `HERO_NAME_TOO_LONG`, field named, `product_written: false`, 0 products (`12-pipeline-refusal.txt`) |
| pipeline RED | same with `H3M_NAME_MAX_BYTES=999` | verdict `PASS`, product WRITTEN — the defect (`13-pipeline-redgreen.txt`) |
| unit test | `python3 test_name_length_guard.py` | 9 tests OK (`04-redgreen.txt`); RED at limit 999: 5 failures |

The file-byte delta is small and signed in both directions (`fixed-sha256.json`):
`-4` bytes (`太平天国之民族危机挑战版`) to `+12` bytes (`灭鬼记`,
`第二章中部：宫古岛疑云` ×2). A shorter name does not always mean a smaller file,
because a name repeated in `heroes[]` keeps its own copy; the delta therefore
records the whole document, not just the gated field. `07-scan-after.tsv`
re-measures the assembled corpus instead of trusting the arithmetic.

## What this does NOT cover (honest)

- The 6 CRASH-ISOLATED maps at exactly 20 bytes are NOT fixed by this work; their
  signatures are `0x0045D61D`/`0x0045D62A`, different failure paths.
- The delivery was corrected; the **game's Maps directory was not touched** (the
  operator is running a live test against it). Installing these 16 files is a
  separate, operator-approved step.
- `heroes[]` / `custom_heroes[]` long names are REPORTED by `scan --all`, not
  enforced, on the measurement above. If a future HD build copies them too, the
  remedy is to re-measure and move them into `HERO_NAME_PARENTS` — not to widen
  the rule on a hunch.

## The acceptance reading is the ENTRY POINT's exit status, not one function's rec

`process_one` returning `HERO_NAME_TOO_LONG` with `product_written: false` proves
the gate fires. It does **not** prove the pipeline *fails*: a caller that runs
`pipeline.py` the way the operator runs it reads a process exit status, and a run
that recorded one bad row and exited 0 would still be a silent pass. So the
acceptance case is driven through `pipeline.main()` itself
(`evidence/pipeline_exitcode_demo.py`, reading `21-pipeline-exitcode.txt`):

| run | manifest row | products on disk | exit status |
|---|---|---|---|
| limit = 20 (shipped) | `HERO_NAME_TOO_LONG`, field `players.red.starting_hero.name`, 21 bytes | **0** | **1** |
| `H3M_NAME_MAX_BYTES=999` (gate off) | `PASS`, `product_written: true` | 1 | 0 |

The refusal reaches stderr with the map, the field, the byte count and the
remedy; `main`'s own contract (`return 0 if manifest['failed'] == 0 else 1`) is
what turns the row into the non-zero status, so the operator's shell sees it.

## The 16 maps are 16, not 10 — and that is a MEASUREMENT, not a substitution

The briefing sized this work as "10 maps / 14 fields". Re-scanned whole, the
delivery directory carries **16 maps / 20 fields** over 20 bytes
(`evidence/20-scope-reconciliation.txt`): 15 of the 16 are in the
CRASH-ISOLATED set and one (`Lunar Moth.h3m`, 23 bytes) is not, which is why a
reading taken only from the crash table under-counts. Both numbers are the same
measurement taken over different populations, and the wider one is the one the
acceptance criterion states ("全量扫描 0 违反"), so all 16 were re-translated. The
briefing's own figure is what a crash-list-driven census yields; the corpus-wide
scan yields 16, and the corpus-wide scan is what has to reach zero.

## The game's Maps directory: read-only, and it still holds the over-long names

Nothing in this run wrote to it — the pipeline snapshots that directory around
every batch and compares (`game dir untouched (before == after): True` in
`02-refusal-demo.txt` / `21-pipeline-exitcode.txt`), and the corrected files were
installed into the DELIVERY directory only. Checked directly, the 16 in-game
files still carry their over-long names (`evidence/22-game-dir-16-state.txt`, 16
of 16 REFUSED), so the fix is **not** live in the game: installing it is the
operator's separate step, and a report claiming otherwise would be false.
