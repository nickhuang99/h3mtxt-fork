<!-- doc-class: normative -->
# Hero-name guard tightened to 19 bytes — 2026-12-17 evidence and scan

**Task** `01a27cad-7874-744c-b41c-3281c1bb8864` · measured on nick-sager.

## What changed

`translated-508-v2/pipeline/name_length_guard.py`: `NAME_MAX_BYTES = 19`
(was 20), `NAME_TERMINATOR_BYTES = 0`. `pipeline.py` / `name_retranslate.py`
prompts and comments updated to the 19-byte payload (20-byte buffer including
the NUL terminator). `test_name_length_guard.py` covers **19 pass / 20 refuse /
21 refuse**.

## Two trigger conditions (both measured; NOT unified)

1. **Pair condition (12-17, isolated `.wine32-h3m-gate97` + Xvfb `:97`):**
   `starting_hero.name` of exactly **20 bytes** — `'Mage of the Mountain'`
   (322d8f8a3c8004593bd53536ba93d035), `'Shu Dan Qi Sheng Hui'` (b54886f1…),
   `'Master of the Forest'` (b662d2a2…) — NO_CRASH alone (6/6), CRASH (3/3,
   0x0045D61D) when partner `2e7c806a5b69449a9c735b01978f4b01-en.h3m` (Purge) is
   on the SINGLE SCENARIO list. Ladder `'A'*N`: 8/12/16/19 NO_CRASH; 20 CRASH;
   21 CRASH. 48-field bisection converged to `players/blue/starting_hero/name`.
2. **Single-map condition (12-13/12-14, retested 12-17 Freeport alone):**
   19 NO_CRASH, 20 NO_CRASH, 21 CRASH (0x0045D613).

**Recommendation**: unify the *guard* at the strict bound safe under both:
**`<= 19` bytes** for `starting_hero.name` (`heroes[]`/`custom_heroes[]` stay
report-only). The two *crash conditions* cannot be unified from current evidence
(20 alone does not crash Freeport; partner presence is unmeasured for other
pairs) — treat 20..21 bytes as a risk zone and re-gate any 19-or-shorter map if a
crash recurs.

## Full delivery scan, 2026-12-15 / 16 / 17 (READ-ONLY, maps untouched)

Command:
```
python3 translated-508-v2/pipeline/name_length_guard.py scan --max-bytes 19 \
  /home/nick/diabloforum/maps/2026-12-15 \
  /home/nick/diabloforum/maps/2026-12-16 \
  /home/nick/diabloforum/maps/2026-12-17
```
Result: `scanned 1503 map(s); 4 hero-name field(s) > 19 byte(s); 0 unreadable`,
exit 2. All 4 are `starting_hero.name`, all exactly **20 bytes**, all `enforced`
scope, all already in the delivery dirs (md5 matches the 12-16/12-17 manifests):

| map | dir | md5 | field | 20B value | suggested <=19 rewrite |
|---|---|---|---|---|---|
| `A Journey to the Unknown 2.0.h3m` | 2026-12-16 | b8db9970d1c393a9aa0e206a4f50f273 | players.pink.starting_hero.name | `Shi You Lan Shi Xing` | `Shi You Lan Xing` (16) |
| `Ancient World.h3m` | 2026-12-16 | 02b78001ba7f7ce663d42276089b99cd | players.pink.starting_hero.name | `Ze Qi Duo Wei Luo Xu` | `Ze Qi Duo Wei Lu` (16) |
| `Inquisition Chronicles Part 1.h3m` | 2026-12-17 | b32d207cd5cd37cd9e83dfefbbf3ab1f | players.purple.starting_hero.name | `Wan Jian Kao Duo Jiu` | `Wan Jian Kao Jiu` (16) |
| `Kol'tso lzhi.h3m` | 2026-12-17 | a77203b383f04edb2839da4626318bf9 | players.blue.starting_hero.name | `Shu Dan Qi Sheng Hui` | `Shu Dan Qi Sheng` (16) |

(2026-12-15: 527 maps, 0 fields >19. The 6 CRASH-ISOLATED maps at 20 bytes from
2026-12-13 remain the same 20-byte question; see devdoc/hero-name-20-byte-limit.md.)
