# Add-Only Map Mods — 2026-12-19

9 XL 144x144 HoMM3 maps modified by **add-only**: the original map file is copied, every original
object/template/tile byte is preserved (text splice into the h3mtxt JSON, verified
`orig_objects_intact / orig_templates_intact / orig_tiles_intact = true`, h3mtxt roundtrip
payload equal), and new objects are appended using only templates already present in that map.

## Selection criterion (operator 2026-12-19 ruling)
- Prefer random / melee maps with a **short or empty description** (low edit risk, high tolerance).
- Add, do not remove or change: visible sea floats, sea chests, flotsam, mermaids, survivors,
  shipwrecks, buoys, bottles, whirlpools, sea resources, sea monsters; land chests, resources,
  artifacts, land monsters.
- Placement keeps chebyshev distance from existing objects, excludes all objects and all
  `players.<color>.main_town.coordinates ±1`; none of the 9 maps has any main_town hit.

## The 9 maps

| file | base | bytes | md5 | added | objects before → after |
|---|---|---|---|---|---|
| Bath-of-Time_addonly.h3m | Bath of Time.h3m | 115645 | f16ff494e5b782ad117d6c55efbcfee8 | 257 | 14364 → 14621 |
| Egen-Heroe_addonly.h3m | Egen Heroe.h3m | 61089 | 6916a29075434c1022f06f30be4786ae | 426 | 1647 → 2073 |
| In-Deeps-Of-Eternal-Darkness_addonly.h3m | In Deeps Of Eternal Darkness.h3m | 77612 | 6ce362a69e885188b3af10291a23af61 | 387 | 5210 → 5597 |
| Monster-Island-Ultra_addonly.h3m | Monster Island Ultra.h3m | 149378 | 03afba74fc20b2a2c07988ca81e13466 | 121 | 14633 → 14754 |
| True-Legions_addonly.h3m | True Legions.h3m | 99346 | 1e06f88bdb5880a1504bdaef8cb7d260 | 320 | 9690 → 10010 |
| Untergang_addonly.h3m | Untergang von Manni,Frosch und Schlumpf.h3m | 79434 | 816778f1403f39c69ce8911ea02c41e4 | 436 | 5110 → 5546 |
| War-of-Legions_addonly.h3m | War of Legions.h3m | 137837 | 4f6f7f5b8c64378392520a5bd5ac1c52 | 308 | 13011 → 13319 |
| Wild-world_addonly.h3m | Wild world..h3m | 142760 | cde6fabdd50479da4eb04b3a7c85c547 | 45 | 16512 → 16557 |
| luodedao_addonly.h3m | luodedao.h3m | 68244 | f21302e36d0e1d2dd8f40431aa9891a3 | 531 | 3412 → 3943 |

## Verification
- h3mtxt roundtrip rc=0 for 9/9, roundtrip md5 == output md5, payload byte-equal.
- Isolated load gate: private Xvfb `:95` + WINEPREFIX `/home/nick/.wine32-h3m-gate95`.
  Positive control `NEW_heroesportal_xied.h3m` CRASHED and was named (before batch 1, batch 1 and
  batch 2); the 9 maps loaded into the in-game scenario screen with no crash (`gate-result.json`:
  `all_pass: true`, `crashed: []`).
- Original maps untouched (originals remain in the game backup folder, read-only).

## Provenance
build script: `/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly/build_addonly.py`
gate script: `/home/nick/workspace/h3m-i18n/agentA-workspace/2026-12-20-addonly/gate/gate_addonly95.py`

## Limitations (read before playtest)
- Gate covered only the in-game SINGLE SCENARIO list / Scenario Setup loading screen. **BEGIN was never
  clicked** and no map was played; the in-game effect of the added objects (flotsam, chests, sea monsters,
  guarded content) has NOT been manually playtested.
- The gate screenshots named only the first map of each batch (batch 1: `Bath of Time`; batch 2:
  `Untergang von M.F. S.`); the other 7 maps are inferred from the whole batch loading without a crash
  and the process staying alive — not each individually named on screen.
- The positive control (`NEW_heroesportal_xied.h3m`) crashed and was named in every control round.
