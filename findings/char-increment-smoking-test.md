# Char-increment smoking test (2026-12-15)

## Method

- Isolated environment: `WINEPREFIX=/home/nick/.wine32-h3m-gate99`, private Xvfb `:99` (never `:0`, `:98` untouched), start script `/tmp/homm3_hd_start_gate99.sh`.
- Criterion for CRASH: `HD_CRASH_LOG.txt` exists in the run window with `size > 0` **and** `Map file = <tested map name>` (log deleted before every run; mtime in run window), matching the task constraint. NO_CRASH: process alive, map list entered (`in_list=true`), no crash log.
- Tool: `/home/nick/workspace/h3m-i18n/CRASH-DEBUG-PROJECT/tools/h3mtxt` (export .h3m → JSON; mutate one string field in raw bytes preserving all other JSON bytes; encode JSON → .h3m, encode rc=0 for all steps).
- Base JSON: `Freeport/original.h3m` exported (`md5 175168597cb8f97d0b0731868a55c953`, 4878782 B) and `Kangri/original.h3m` exported. Every mutation appends `A` characters one byte at a time to ONE field; base value bytes preserved.
- Step 0 round-trip: exported Freeport original JSON re-encoded with h3mtxt (`freeport_rt.h3m`, md5 `0a69e618328a1aba78ba09a558ee92e3`, 48231 B) — NO_CRASH.
- Evidence: per-step raw JSON under `/home/nick/.gopi/sessions/01a27630-82aa-7d0c-a4f9-0cb414c363bb/evidence/` and copied to `findings/char-increment-smoking-evidence/` (`step-000…step-031`, `summary-index.json`).

## Result table (32 gate runs, all measured)

| step | label | field bytes | src md5 (12) | result | in_list | log size | Map file in log | addr | read | ts |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | `freeport_roundtrip` | orig | 0a69e618328a | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:20:04+0800 |
| 1 | `fp_redsh_len06B` | 6 | 3ff21b39d1da | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:21:22+0800 |
| 2 | `fp_redsh_len07B` | 7 | 738a23617fab | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:22:18+0800 |
| 3 | `fp_redsh_len08B` | 8 | 81cb78114513 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:23:14+0800 |
| 4 | `fp_redsh_len09B` | 9 | de8007635e7c | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:24:09+0800 |
| 5 | `fp_redsh_len10B` | 10 | 0476b6809f91 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:25:05+0800 |
| 6 | `fp_redsh_len11B` | 11 | d69ed52806f6 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:26:00+0800 |
| 7 | `fp_redsh_len12B` | 12 | 2fd644b301d4 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:26:56+0800 |
| 8 | `fp_redsh_len13B` | 13 | 3e0452c51dac | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:27:51+0800 |
| 9 | `fp_redsh_len14B` | 14 | 394b9f31e7a3 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:28:46+0800 |
| 10 | `fp_redsh_len15B` | 15 | 35fda3786b3b | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:29:42+0800 |
| 11 | `fp_redsh_len16B` | 16 | f855e97c64ce | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:30:37+0800 |
| 12 | `fp_redsh_len17B` | 17 | 5948e38173d8 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:31:34+0800 |
| 13 | `fp_redsh_len18B` | 18 | 2b291d8426b6 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:32:29+0800 |
| 14 | `fp_redsh_len19B` | 19 | abf72c7ba7b5 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:33:24+0800 |
| 15 | `fp_redsh_len20B` | 20 | d7ab2090d955 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:34:20+0800 |
| 16 | `fp_redsh_len21B` | 21 | 72433d89e560 | CRASH | False | 9367 | fp_redsh_len21B.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:35:01+0800 |
| 17 | `fp_redsh_len21B_r2` | 21 | 72433d89e560 | CRASH | False | 9370 | fp_redsh_len21B_r2.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:36:17+0800 |
| 18 | `fp_redsh_len21B_r3` | 21 | 72433d89e560 | CRASH | False | 9370 | fp_redsh_len21B_r3.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:36:57+0800 |
| 19 | `fp_redsh_len21B_r2` | 21 | 72433d89e560 | CRASH | False | 9370 | fp_redsh_len21B_r2.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:38:17+0800 |
| 20 | `fp_redsh_len21B_r3` | 21 | 72433d89e560 | CRASH | False | 9370 | fp_redsh_len21B_r3.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:38:57+0800 |
| 21 | `fp_redsh_len22B` | 22 | e930e61e7e9f | CRASH | False | 9367 | fp_redsh_len22B.h3m | 0x0045D613 | 0x00004149 | 2026-12-15T04:39:38+0800 |
| 22 | `fp_tealsh_len20B` | 20 | 685a9911e6c1 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:40:33+0800 |
| 23 | `fp_tealsh_len21B` | 21 | 010bfda15820 | CRASH | False | 9368 | fp_tealsh_len21B.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:41:13+0800 |
| 24 | `knr_gsh_len20B` | 20 | 65ee5dfe29c0 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:42:08+0800 |
| 25 | `knr_gsh_len21B` | 21 | 2d1cc205219d | CRASH | False | 9366 | knr_gsh_len21B.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:42:49+0800 |
| 26 | `knr_gsh_len21B_r2` | 21 | 2d1cc205219d | CRASH | False | 9369 | knr_gsh_len21B_r2.h3m | 0x0045D613 | 0x00000049 | 2026-12-15T04:43:29+0800 |
| 27 | `fp_biname_len20B` | 20 | 0b1ddb94ea1b | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:44:24+0800 |
| 28 | `fp_biname_len21B` | 21 | 70339f875ad2 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:45:19+0800 |
| 29 | `fp_biname_len30B` | 30 | 43b91fd79bb6 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:46:14+0800 |
| 30 | `fp_objmsg_len21B` | 21 | 77291ac65285 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:47:09+0800 |
| 31 | `fp_objmsg_len30B` | 30 | ce4089457769 | NO_CRASH | True | 0 | - | - | - | 2026-12-15T04:48:04+0800 |
## Boundary per field/map ladder

### 1) Freeport original, `/players/red/starting_hero/name` (base 5 bytes)
- 6,7,8,9,10,11,12,13,14,15,16,17,18,19,20 B → NO_CRASH (in_list=true, log size 0). Steps 1–15.
- 21 B → CRASH: HD_CRASH_LOG.txt size 9367, `Map file = fp_redsh_len21B.h3m`, addr `0x0045D613`, read `0x00000049`. Step 16.
- Reproducibility: same file re-run steps 17, 18, 19, 20 (driver re-executed the reproduction pair; 4 runs) → all CRASH, `Map file = fp_redsh_len21B.h3m`, addr `0x0045D613`, read `0x00000049`. With step 16, 21 B CRASH 5/5.
- 22 B → CRASH, addr `0x0045D613`, read `0x00004149`. Step 21.
- Boundary: first crashing length = **21 bytes** (20 B safe on this ladder).

### 2) Freeport original, `/players/teal/starting_hero/name` (base 11 bytes, second player)
- 20 B → NO_CRASH (step 22). 21 B → CRASH (`Map file = fp_tealsh_len21B.h3m`, addr `0x0045D613`, read `0x00000049`, log 9368) step 23.
- Same boundary 21 B on a second player slot of the same map.

### 3) Kangri original, `/players/green/starting_hero/name` (base 11 bytes, another map)
- 20 B → NO_CRASH (step 24). 21 B → CRASH (`Map file = knr_gsh_len21B.h3m`, addr `0x0045D613`, read `0x00000049`, log 9366) step 25; re-run step 26 → CRASH again (2/2).
- Same boundary 21 B on a different map.

### 4) Control fields on Freeport original (NOT triggering at tested lengths)
- `/basic_info/name` (base 13 B): 20 B NO_CRASH step 27, 21 B NO_CRASH step 28, 30 B NO_CRASH step 29.
- `/objects/2014/properties/message` (base 9 B): 21 B NO_CRASH step 30, 30 B NO_CRASH step 31.

## Conclusions (constrained to measurements)

1. Step 0 of the Freeport original JSON round-trip (h3mtxt export → re-encode, no field edit) is **NO_CRASH** (`in_list=true`, crash log absent, step-000).
2. For `/players/red/starting_hero/name` on Freeport original, the first crashing incremented length is **21 bytes** (20 B NO_CRASH, 21 B CRASH). Reproduced 5/5 at 21 B (steps 16–20) with crash signature `addr=0x0045D613`, `read=0x00000049`, `Map file = fp_redsh_len21B.h3m`, and 22 B also CRASH (read `0x00004149`).
3. The 21 B boundary was observed independently on Freeport teal starting_hero (20 B NO_CRASH / 21 B CRASH) and on Kangri green starting_hero (20 B NO_CRASH / 21 B CRASH, reproduced 2/2) — so within the fields and maps tested, the boundary is **not specific to one map or one player slot** for `starting_hero/name`.
4. The two non-hero control fields tested (Freeport `/basic_info/name` up to 30 B, `/objects/2014/properties/message` up to 30 B) produced **NO_CRASH** at the tested lengths — i.e. the ≥21 B crash behavior was not reproduced on those fields in this test; a conclusion about other fields/maps is outside the measured set.
5. Note on prior work: this boundary matches the Freeport bisect in `findings/freeport-bisect.md` (starting_hero/name ≥21 B crashes, ≤20 B does not) from single-variable tests on the translated crash specimen. It is stated here only as measured in THIS run; no wider statistical claim about all maps is made from 3 ladders × 2 maps.
