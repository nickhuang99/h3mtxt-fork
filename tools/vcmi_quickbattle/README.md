# tools/vcmi_quickbattle — VCMI Quick-Battle logic, ported factor by factor

A **zero-dependency python3** (stdlib only) module that reproduces the core combat
logic of the VCMI engine's "quick battle" path, ported directly from the C++ source
(`lib/battle/DamageCalculator.cpp`, `lib/battle/BattleHex.*`, `lib/battle/CBattleInfoCallback.cpp`,
`server/battles/BattleActionProcessor.cpp`, `AI/BattleAI/*`).

Built as the "second generation" of `tools/battlesim/` (the wiki-formula
approximation, left untouched — its 25 tests still pass): here every rule cites the
VCMI file and line number it came from.

## Source & license

* Upstream: **VCMI engine** — `/home/nick/workspace/vcmi` (git tree at commit
  `6901839ae`, "Merge pull request #7712 from vcmi/beta"), read-only.
* **License**: VCMI is **GNU GPL v2.0-or-later**. `hexgrid.py`, `damage.py` and
  `battle.py` are **derived works** of VCMI source files (each module's docstring
  names the files and line ranges); they are distributed under the same
  **GPL-2.0-or-later**.
* Creature stat table `creatures.json`: base numbers (attack / defense /
  damage / health / speed) were scraped from the offline Heroes 3 wiki mirror
  (`/home/nick/diabloforum/hero3`, via `tools/battlesim/extract_creatures.py`),
  because VCMI's `config/creatures/*.json` in this checkout carries only ability
  JSON — the numeric stats come from the legacy `CRTRAITS.TXT` data file, which
  is not part of the repo. **Flags and abilities** (shooter, flying, no melee
  penalty, no distance penalty, blocks retaliation, additional retaliation,
  unlimited retaliations, additional attacks + effectRange, jousting, charge
  immunity, enemy defence/attack reduction, hate list, shots, level spell
  immunity, mind immunity) were extracted **verbatim from
  `config/creatures/*.json`** and cross-checked 1:1 against the wiki table
  (141 ids, all consistent except 3 `flying` flags which VCMI has and the wiki
  did not: Devil, Arch Devil, Energy Elemental — VCMI's value is used).

## Files

| file | what it is |
|---|---|
| `hexgrid.py` | BattleHex geometry: 17×11 grid, odd-r offset coordinates, 6 directions, `getDistance`, neighbour precomputation (double-wide variants), `meleeAttackHexes`, `isToReverse`, `getAccessibility`, BFS `makeBFS` + `getFlyingReachability`, `battleGetAvailableHexes`, default battle layout (config `settings.combat.layouts.default`) |
| `damage.py` | factor-by-factor port of `DamageCalculator.cpp`: base damage, Bless/Curse, kill/overflow (`getCasualties`), all 11 attack factors and 11 defence factors, `getDamageCap`, `calculateDmgRange` |
| `battle.py` | full battle simulation: initiative order (`CMP_stack`), shooting vs melee, blocking, double attacks, retaliation accounting, wait/defend, 1-ply `AttackPossibility.damageDiff` greedy action selection, `calculateDamageReduce` bounty function |
| `cli.py` | `python3 -m tools.vcmi_quickbattle.cli in.json [-o out.json]` — JSON in, per-event + final result JSON out |
| `creatures.json` | 141 creature rows (stats + VCMI flags) |
| `tests/test_hexgrid.py` | golden values for coordinates, distance, neighbours, layout, BFS (hand-computed from BattleHex.h / BattleHexArray.cpp) |
| `tests/test_damage.py` | golden values for every factor, caps (0.05/cap 4.0, 0.025/cap 0.7), Bless/Curse, casualties, 6 hand-worked `calculateDmgRange` cases |
| `tests/test_battle.py` | the three epic scenarios (hand-calculated), initiative, double attack, retaliation, spells, CLI round-trip |
| `tests/diff_vs_battlesim.py` | quantitative comparison against `tools/battlesim/battlesim.py` on 14 scenarios |

## Usage

```bash
# all tests (87 in this module + the 25 existing battlesim tests stay green)
python3 -m unittest discover -s tools/vcmi_quickbattle/tests

# CLI: JSON → events + result (stdout or --out file)
cat > /tmp/qb.json <<'EOF'
{"sideA": [[13, 10]], "sideB": [[1, 100]]}
EOF
python3 -m tools.vcmi_quickbattle.cli /tmp/qb.json
python3 -m tools.vcmi_quickbattle.cli - <<'EOF'
{"sideA": [[2, 10]], "sideB": [[0, 40]], "heroA": {"attack": 0}, "spellsA": {"bless": "advanced"}}
EOF

# comparison against tools/battlesim
python3 tools/vcmi_quickbattle/tests/diff_vs_battlesim.py
python3 tools/vcmi_quickbattle/tests/diff_vs_battlesim.py --json
```

Input JSON keys: `sideA`, `sideB` (lists of `[creature_id_or_name, qty]`, max 7
stacks), optional `heroA`/`heroB` (`attack`, `defense`, `offence`, `archery`,
`armorer` with `basic|advanced|expert`), `spellsA`/`spellsB` (`haste`, `slow`,
`bless`, `curse`, `shield`, `airShield`, `slayer`), `formationA`/`formationB`
(`loose|tight`), `max_rounds` (default 100).

Output: `winner` (`A|B|mutual|timeout`), `rounds`, `aliveA`, `aliveB`,
`stacksA`/`stacksB` (`id`, `name`, `qty`, `hp`, `pos`), `events` (per strike:
`round`, `type` = `shot|melee|retaliation`, `attacker`, `defender`, `damage_min`,
`damage_max`, `damage`, `defender_left`, `defender_hp_left`, `strike`).

## What is ported (with VCMI line numbers)

### hexgrid.py
| ported | VCMI |
|---|---|
| BFIELD 17×11 / 187, constants | `lib/battle/BattleHex.h:20-39`, `:42-49` |
| `moveInDirection` (odd-r offset, 6 dirs) | `BattleHex.h:147-183` |
| `getDistance` | `BattleHex.h:190-206` |
| availability (not col 0/16) | `BattleHex.h:92-95` |
| `mutualPosition`, `hexagonalDirections` | `BattleHex.h:214-239` |
| neighbour precompute (6-tile, `checkAndPush` = available only) | `lib/battle/BattleHexArray.cpp:35-54`, `:69-76` |
| double-wide neighbour precompute (both sides) | `BattleHexArray.cpp:70-98` |
| `occupiedHex`, `getHexes` | `lib/battle/Unit.cpp:180-203`, `:136-178` |
| `getSurroundingHexes` | `Unit.cpp:64-78` |
| `getClosestTile` | `lib/battle/BattleHex.cpp:22-55` |
| `meleeAttackHexes`, `isMeleeAttackPossible` | `lib/CStack.cpp:232-271` |
| `isHexInFront` / `isToReverse` | `lib/battle/CBattleInfoCallback.cpp:1940-2003` |
| `getAccessibility` (base: side columns, stacks, obstacles) | `CBattleInfoCallback.cpp:1299-1377` |
| `AccessibilityInfo::accessible` / `tileAccessibleWithGate` | `lib/battle/AccessibilityInfo.cpp:17-62` |
| `makeBFS` (BFS with obstacles, known-accessible start) | `CBattleInfoCallback.cpp:1394-1448` |
| `getFlyingReachability` | `CBattleInfoCallback.cpp:1712-1727` |
| `battleGetAvailableHexes` (dist ≤ speed) | `CBattleInfoCallback.cpp:624-655` |
| default layout positions (loose/tight) | `config/gameConfig.json:624-697`, `lib/battle/BattleLayout.cpp:54-76`, `lib/battle/BattleInfo.cpp:337-350` |
| `ReachabilityInfo::Parameters` / INFINITE_DIST | `lib/battle/ReachabilityInfo.h:28`, `lib/battle/ReachabilityInfo.cpp:17-32` |

### damage.py (all of DamageCalculator.cpp)
| function | VCMI line |
|---|---|
| `getBaseDamageSingle` (min/max, swap guard) | `DamageCalculator.cpp:27-77` |
| `getBaseDamageBlessCurse` (additive val + presence flags) | `:79-121` |
| `getBaseDamageStack` (× stack count) | `:123-130` |
| `getActorAttackBase` / `Effective` | `:133-141` |
| `getActorAttackIgnored` (ENEMY_ATTACK_REDUCTION, floor) | `:143-154` |
| `getActorAttackSlayer` (SLAYER vs KING; level power table) | `:156-186` |
| `getTargetDefenseBase` / `Effective` / `Ignored` (floor(pct×def)+1) | `:188-208` |
| `getAttackSkillFactor` (0.05, cap 4.0) | `:210-224` |
| `getAttackBlessFactor` | `:226-231` |
| `getAttackOffenseArcheryFactor` | `:233-245` |
| `getAttackLuckFactor` | `:247-252` |
| `getAttackDeathBlowFactor` | `:254-259` |
| `getAttackDoubleDamageFactor` | `:261-269` |
| `getAttackJoustingFactor` (chargeDistance × val / 100, CHARGE_IMMUNITY) | `:271-277` |
| `getAttackFromBackFactor` (VULNERABLE_FROM_BACK + isToReverse) | `:279-286` |
| `getAttackHateCreatureFactor` | `:288-293` |
| `getAttackHateTraitFactor` | `:295-306` |
| `getAttackRevengeFactor` (sqrt) | `:308-320` |
| `getDefenseSkillFactor` (0.025, cap 0.7) | `:322-337` |
| `getDefenseArmorerFactor` | `:339-345` |
| `getDefenseMagicShieldFactor` (shield/air shield) | `:347-360` |
| `getDefenseRangePenaltiesFactor` (range > 10 → 0.5; shooter melee → 0.5 unless NO_MELEE_PENALTY) | `:362-392` |
| `battleHasDistancePenalty` / `isEnemyUnitWithinSpecifiedRange` | `CBattleInfoCallback.cpp:2018-2056` |
| `getDefenseObstacleFactor` (walls only — returns 0 in field battles) | `:394-406` |
| `getDefenseUnluckyFactor` | `:408-413` |
| `getDefenseBlindParalysisFactor` | `:415-419` |
| `getDefenseForgetfulnessFactor` | `:421-441` |
| `getDefensePetrificationFactor` | `:443-450` |
| `getDefenseMagicFactor` (Magic Elemental vs lvl-spell-immune) | `:452-464` |
| `getDefenseMindFactor` (Psychic Elemental vs mind-immune) | `:466-478` |
| `getAttackFactors` (11, fixed order) / `getDefenseFactors` (11, fixed order) | `:480-512` |
| `getCasualties` (firstHPleft + overflow) | `:514-531` |
| `getDamageCap` (DAMAGE_RECEIVED_CAP) | `:544-554` |
| `calculateDmgRange` (1+Σattack, Π(1−def), floor, cap, kills) | `:556-595` |
| `estimate_retaliation` (bracket min/max) | `CBattleInfoCallback.cpp:1150-1191` |
| stats: `getMinDamage` / `getMaxDamage` / `getAttack` / `getDefense` / `getTotalAttacks` | `lib/battle/CUnitState.cpp:715-777` |
| health model `count` / `firstHPleft` / `damage` | `CUnitState.cpp:160-300`, `:871-893` |
| shots / `canShoot` / `isShooter` / `canShootBlocked` | `CUnitState.cpp:48-114`, `:532-545` |
| retaliations (`total`, `ableToRetaliate`, `afterNewRound` reset) | `CUnitState.cpp:115-160`, `:486-490`, `:908-926` |
| gameConfig constants | `config/gameConfig.json:606-612` |
| shooting penalty distance 10 | `lib/constants/NumericConstants.h:32` |
| skill percentages (offence 10/20/30, archery 10/25/50, armorer 5/10/15) | `config/skills.json` (`offence`, `archery`, `armorer`) |
| spell bonuses (haste 3/5, slow −25/−50%, bless 0/1, curse 0/1, shield/airShield, slayer 1/2/3) | `config/spells/timed.json` |
| creature flags / hates | `config/creatures/*.json` |

### battle.py
| ported | VCMI |
|---|---|
| turn order `CMP_stack` (speed desc; tie → side, slot; attacker first) | `lib/battle/BattleInfo.cpp:987-1013` |
| 1-ply `AttackPossibility` scoring (`damageDiff`, `calculateDamageReduce`, `hpFunction`) | `AI/BattleAI/AttackPossibility.cpp:178-267` |
| `choose_action`: shooting, melee from reachable hexes, move toward nearest, wait, defend | `AI/BattleAI/BattleEvaluator.cpp:189-330`, `AI/BattleAI/PotentialTargets.cpp:23-85` |
| melee/shoot resolution: extra attacks, first-strike-less retaliation after strike 1, shots spent, BLOCKS_RETALIATION | `server/battles/BattleActionProcessor.cpp:240-462` |
| damage application + secondary targets skipped (no breath) | `BattleActionProcessor.cpp:1038-1158`, `:1557-1617` |
| `battleCanShoot` + `battleIsUnitBlocked` + `battleAdjacentUnits` | `CBattleInfoCallback.cpp:911-931`, `:984-1027`, `:2143-2170` |
| defend: +20% defense (min +1), expires at next turn | `BattleActionProcessor.cpp:161-200` |
| damage value per hit: average of min/max (deterministic stand-in for RNG) | `lib/battle/BattleInfo.cpp:622-639` (`getActualDamage`), `AttackPossibility.cpp:20-23` |
| `INEFFECTIVE_SCORE` = −100000000 (any evaluated attack beats waiting) | `AI/BattleAI/BattleExchangeVariant.h:65` |

## What is NOT ported (honest list)

| not ported | reason / where it lives in VCMI |
|---|---|
| RNG rolls (unit damage interval, luck, morale, death blow chance) | `BattleInfo.cpp:622-639`, `BattleActionProcessor.cpp:1063-1081` — replaced by the deterministic average `(min+max)//2` (the same number the AI's DamageCache uses) |
| Hero spell casting during battle (and creature spellcasting: Archangel resurrection, Genie, Lich, etc.) | `BattleActionProcessor.cpp` spell actions; `SPELLCASTER`/`RANDOM_SPELLCASTER` abilities |
| War machines (catapult, ballista, first aid tent, ammo cart, arrow towers) | `BattleActionProcessor.cpp:312-336`, `DamageCalculator.cpp:43-72` |
| Siege: walls, moat, gate, wall penalty (`getDefenseObstacleFactor` always 0), turret hexes | `CBattleInfoCallback.cpp:261-276`, `:1321-1377` |
| Battlefield obstacles (quicksand, fire wall, mines, force field) and `CObstacleInstance` | `lib/battle/CObstacleInstance.cpp` |
| Dragon breath / two-hex attack / three-headed attack (collateral targets) | `lib/battle/CBattleInfoCallback.cpp:1890-1938`, `AttackPossibility.cpp` collateral branch |
| Secondary effects of attacks: life drain, soul steal, fire shield, death stare, petrify/stone gaze, aging, fear, acid breath, spell after attack, luck/morale rolls | `BattleActionProcessor.cpp:1579-1616` and ability implementations |
| Creature specials: `REBIRTH`, `RETURN_AFTER_STRIKE`, `MANA_CHANNELING`, `ENCHANTER`, `HEALER`, `HP_REGENERATION`, `SPELL_LIKE_ATTACK` (Lich), `TWO_HEX_ATTACK_BREATH`, `THREE_HEADED_ATTACK`, `CATAPULT_*` | `config/creatures/*.json` abilities list |
| `getAttackRevengeFactor` is implemented but no creature has REVENGE in core data (HotA Haspid mod only) | `DamageCalculator.cpp:308-320` |
| `getAttackHateTraitFactor`: implemented, but no core creature uses HATES_TRAIT (needs a defender trait field; not in creatures.json) | `DamageCalculator.cpp:295-306` |
| `getActorAttackSlayer`: implemented with a level-power table that is 0 in core data (timed.json slayer has no `power`) | `DamageCalculator.cpp:156-186`, `CSpellHandler.cpp:330-333` |
| Hero specialty bonuses (bonus damage chance, specialty% to attack/defense), artifacts, morale/luck skill values applied as flags | `DamageCalculator.cpp` reads them via bonuses; out of scope |
| Multi-hex creatures' full surrounding-hex double-wide precompute is ported, but the AI movement target choice is simplified to "closest reachable hex to the nearest enemy" | `AI/BattleAI/BattleExchangeVariant.cpp:325-420` (`findMoveTowardsUnreachable`, multiplier logic) |
| `LIMITED_SHOOTING_RANGE` and `NO_RETALIATION`/`SIEGE_WEAPON` bonuses: the fields exist and are honoured; no core creature sets them except via spells | — |
| Real engine verification: results are hand-verified against the C++ arithmetic, not run against a live `vcmiserver` | see "Plan B" below |

## Limitations (read before trusting a number)

1. **Deterministic damage.** The engine rolls RNG and averages up to 10 rolls
   (`BattleInfo.cpp:622-639`). We use `(dmg_min + dmg_max) // 2` per strike.
   That is the same figure the AI's DamageCache uses, so the AI's *decisions*
   match, but the *outcome* of a real game is a distribution around it (± a few
   creatures per hit). Do not read exact survivors as "what Heroes 3 will do".
2. **One-ply greedy AI.** The real BattleAI simulates several turns ahead
   (`BattleEvaluator.cpp:556-700`), uses a threat map and exchange variants; here
   each stack takes the highest `damageDiff` attack, otherwise moves toward the
   nearest enemy. Outcomes for multi-stack battles can differ from VCMI's AI.
3. **Creature stats from the wiki** (health, attack, defense, dmg, speed) rather
   than from VCMI's CRTRAITS (not in the repo). Flags come from VCMI JSON.
4. **No hero spells cast mid-battle** — spells are applied as start-of-battle
   bonuses on all stacks of that side (haste/slow/bless/curse/shield/airShield/
   slayer). Mass/area spells and damage spells are out of scope.
5. **No obstacles** are generated, so the battlefield is always empty except for
   stacks (layout `obstaclesAllowed` ignored).
6. Floating point: the port reproduces C++ `double` arithmetic with Python
   floats. We saw a real floor artifact— 100 Halberdier attacking 10 Archangel
   (`adv 24`, `defenseMultiplier*24 = 0.6000000000000001`, `1 - that =
   0.3999999999999999`, base 200 × 0.3999999999999999 = 79.99999999999999 →
   floor 79 instead of 80; measured `(79, 119)`). C++ does the identical float ops (DamageCalculator.cpp:322-337,
   575-582), so it is faithfully reproduced, not a bug. Any golden value that
   lands on such a boundary must be hand-checked against the C++ float math.

## Quantitative comparison vs `tools/battlesim` (14 scenarios)

`python3 tools/vcmi_quickbattle/tests/diff_vs_battlesim.py`
(real output):

```
10 Archangel vs 100 Halberdier                   vcmi: A r1   A10   B0    | battlesim: A r1   A10   B0    | match
10 Archer vs 40 Pikeman                          vcmi: B r5   A0    B30   | battlesim: B r5   A0    B30   | match
20 Titan vs 20 Black Dragon                      vcmi: B r7   A0    B1    | battlesim: A r10  A1    B0    | DIFF
100 Pikeman vs 100 Pikeman                       vcmi: B r8   A0    B20   | battlesim: B r8   A0    B19   | match
10 Marksman vs 20 Pikeman                        vcmi: A r5   A10   B0    | battlesim: A r5   A10   B0    | match
10 Crusader vs 30 Pikeman                        vcmi: A r2   A9    B0    | battlesim: A r2   A9    B0    | match
10 Griffin vs 30 Pikeman                         vcmi: B r6   A0    B12   | battlesim: B r6   A0    B11   | match
5 Devil vs 40 Pikeman                            vcmi: A r2   A5    B0    | battlesim: A r2   A5    B0    | match
10 Cavalier vs 30 Pikeman                        vcmi: A r2   A10   B0    | battlesim: A r2   A10   B0    | match
10 Swordsman vs 30 Swordsman                     vcmi: B r2   A0    B28   | battlesim: B r2   A0    B28   | match
10 Monk vs 40 Pikeman                            vcmi: A r4   A10   B0    | battlesim: A r4   A10   B0    | match
10 Titan vs 20 Titan                             vcmi: B r7   A0    B17   | battlesim: B r7   A0    B17   | match
10 Archangel (+hero attack 5) vs 100 Halberdier  vcmi: A r1   A10   B0    | battlesim: A r1   A10   B0    | match
10 Archer (bless advanced) vs 40 Pikeman         vcmi: B r5   A0    B24   | battlesim: B r5   A0    B24   | match

total=14 winner_match=13 winner_diff=1 rounds_exact=13 alive_exact=11
```

**The one winner difference is meaningful, not noise**: `20 Titan vs 20 Black
Dragon` flips because VCMI includes **hate by default** (Titan hates Black Dragon
+50%, Black Dragon hates Titan +50% — `config/creatures/tower.json`, `dungeon.json`,
`DamageCalculator.cpp:288-293`) while `battlesim.quick_battle(use_hate=False)`
defaults hate OFF. With hate off in the VCMI port too, the port gives
`A 9 rounds, 2 left` — still different from battlesim's `10 rounds, 1 left`
because the port also applies: real hex movement (BD speed 15 strikes first at
round 1 instead of the scalar distance), the shooter's melee penalty waived for
Titan (NO_MELEE_PENALTY), and the per-strike `(min+max)//2` averaging.

Other measured differences: 3 of 14 scenarios differ in survivor counts
(Pikeman 100v100 → 20 vs 19; Griffin → 12 vs 11; the Titan-vs-BD flip) while
round counts agree in 13/14. The old `battlesim` model is a scalar-distance
abstraction (`START_DISTANCE=13`, one global distance counter) with wiki
formula but no hex grid, no per-hex blocking, no per-unit movement, no hate by
default; the port has real hex geometry, real blocking (shooters blocked in
melee), and VCMI's real bonus set.

## Plan B / Plan C assessment

### Plan B — link VCMI's own `libvcmi` + `libBattleAI` (C++ shell or ctypes)

**What exists on this machine (measured):**
* Built libraries: `/home/nick/workspace/vcmi-install/lib/vcmi/libvcmi.so`
  (206 MB, ELF x86-64, debug_info, built 2024-10-31), `libvcmiqt.so`,
  `/home/nick/workspace/vcmi-install/lib/vcmi/AI/libBattleAI.so` (8.7 MB),
  plus `vcmiserver` / `vcmiclient` binaries.
* A full VCMI build tree at `/home/nick/workspace/vcmi/map_build` (7.4 GB) with
  `lib/`, `AI/`, etc. — so relinking against current headers is possible.
* `test/mock/BattleFake.h|.cpp` (215 lines) drives `lib/battle` units through
  gmock (`UnitMock`, `BonusBearerMock`) without a client — the intended
  "headless" hook; `test/battleAI/SpellTargetsEvaluatorTest.cpp` shows how AI
  classes are exercised.
* VCMI data dir exists at `/home/nick/workspace/vcmi-install/share/vcmi/config`
  (note: the installed config is the same ability-only creature JSON — numeric
  stats still need the game's `CRTRAITS.TXT`/LOD data in
  `~/.wine32/drive_c/GOG Games/HoMM 3 Complete/Data`).
* VCMI sources need `VCMI_LIB_NAMESPACE_BEGIN` etc. (Global.h) + boost + tbb;
  a standalone `g++ t.cpp` against `BattleHex.h` does not compile without the
  PCH/Global.h include chain.

**Feasibility judgement:**
* *C++ harness linked against the built `libvcmi.so`*: **feasible but heavy**
  — the obstacle is not compiling one file, it is initialising `GameLibrary`
  (needs the game data path, `settings.json`, `config/`), constructing a battle
  (`BattleInfo::setupBattle` or the `test/mock` fakes), and linking against a
  200 MB library with the current ABI (headers must match the 2024 build or you
  rebuild — see 7.4 GB `map_build`). Estimated cost: **hours** (multi-core link
  + data setup), plus the mock path needs gtest/gmock. **Not worth it for phase 1**
  (it would only give a reference oracle for a handful of golden numbers).
* *ctypes binding*: **not practical** — `libvcmi.so` exposes C++ mangled symbols
  with no `extern "C"` ABI; ctypes would need a hand-written `extern "C"` shim
  compiled against VCMI headers, which is the same build as above plus an ABI
  wrapper.
* **Cheaper oracle that already exists**: `DamageCalculator.cpp` is a pure
  function of bonus values — we could compile **just** `DamageCalculator.cpp`
  + a tiny mock `CBattleInfoCallback` (like `test/mock`), ~10 files, no game
  data. That is the recommended **phase-2** step if a golden-value oracle is
  needed (estimate 30–60 min, no data dir).

### Plan C — `AI/MMAI/BAI/v13` (neural battle AI, 26 files)

Measured: `AI/MMAI/BAI/v13` has 26 files (`BAI.cpp`, `battlefield.cpp`,
`encoder.cpp`, `state.cpp`, `action.cpp`, `hex.cpp`, `stack.cpp`, `render.cpp`,
`attack_log.h`, `player_stats.cpp`, `supplementary_data.cpp`, + headers and a
JSON `ERMU_to_picture.json`), part of the newer **MMAI** module
(`AI/MMAI/BAI`), CMake target separate from `BattleAI`.

**Verdict: not worth borrowing for quick-battle balance work.** It is a neural
network policy/value model (state → tensor → model evaluation via
`model/NNModel` and `NNModelStochastic`) whose behaviour depends on trained
weights and its own battlefield encoding; it gives no interpretable damage
numbers, cannot be re-derived in Python from source alone without the trained
model, and is designed for full battle control (with spells, abilities) rather
than the deterministic damage model we need. A future phase could use it as a
*second opinion* on "who wins" only if a trained model file ships with VCMI
mods — out of scope here.

## Second-phase suggestions

1. **Oracle**: compile a minimal `DamageCalculator.cpp` + mock `CBattleInfoCallback`
   harness (no game data) and diff 10k random bonus vectors against `damage.py`
   to prove factor-by-factor equality.
2. **Multi-turn search**: add a depth-2/3 minimax (or the real
   `BattleExchangeEvaluator` exchange variant, `BattleExchangeVariant.cpp:616+`)
   so multi-stack outcomes match BattleAI more closely.
3. **Creature specials**: add `SPELLCASTER`/`SPELL_AFTER_ATTACK`/`LIFE_DRAIN`/
   `FIRE_SHIELD`/`TWO_HEX_ATTACK_BREATH`/`REBIRTH` from `BattleActionProcessor.cpp`
   (they are localized in `applyBattleEffects`, L1557-1617).
4. **Obstacles & siege**: port `CObstacleInstance` placement + wall penalty
   (`getDefenseObstacleFactor` becomes non-zero), then map `tools/battlesim`
   `day1sim` outputs onto the new simulator for map-balance (the caller interface
   `quick_battle(sideA, sideB, heroA, heroB, spellsA, spellsB, max_rounds)`
   signature already matches; it is the same function name/signature).
5. **Map integration**: replace the `battlesim.quick_battle` call inside
   `day1sim.py` (not done here — `tools/battlesim` must stay untouched) with a
   thin adapter; quantify balance shift over the 4 demo maps.
6. **Luck/morale**: sample from `config/gameConfig.json` `goodLuckChance` /
   `badLuckChance` with a seeded RNG for distribution outputs instead of a single
   average.

## Reproduce

```bash
cd /home/nick/workspace/01a2b536-5968-75e1-89d4-2fbcb3fece8a
python3 -m unittest discover -s tools/vcmi_quickbattle/tests   # 87 tests, OK
python3 -m unittest discover -s tools/battlesim/tests           # 25 tests, OK
python3 -m tools.vcmi_quickbattle.cli /tmp/qb.json
python3 tools/vcmi_quickbattle/tests/diff_vs_battlesim.py
```
