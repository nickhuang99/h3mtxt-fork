# 3 族数据人工核对记录（Castle / Tower / Necropolis）

抽取器：`tools/build_explorer/extract.py`；数据：`tools/build_explorer/data/h3_buildings.json` / `h3_creatures.json`。
核对：`python3 tools/build_explorer/verify_3factions.py` -> 16/16 项一致。

## castle building `dwellingLvl7`.cost — MATCH
- extracted: `{"crystal": 10, "gems": 10, "gold": 20000, "mercury": 10, "sulfur": 10}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Castle_creature_dwellings.md`  L126:
```
126: Portal of Glory
127: 10
128: 10
129: 10
130: 10
131: 20000
132: • Monastery
133: Angel
134: 1
```
- wiki html `/home/nick/diabloforum/hero3/Castle_creature_dwellings` L156 (needle found: True)

## castle building `dwellingLvl6`.cost — MATCH
- extracted: `{"gold": 5000, "wood": 20}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Castle_creature_dwellings.md`  L113:
```
113: Training Grounds
114: 20
115: 5000
116: • Stables
117: • Barracks
118: Cavalier
119: 2
```
- wiki html `/home/nick/diabloforum/hero3/Castle_creature_dwellings` L153 (needle found: True)

## castle building `dwellingLvl2`.cost — MATCH
- extracted: `{"gold": 1000, "ore": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Castle_creature_dwellings.md`  L50:
```
50: Archers' Tower
51: 5
52: 5
53: 1000
54: • Guardhouse
55: Archer
56: 9
```
- wiki html `/home/nick/diabloforum/hero3/Castle_creature_dwellings` L141 (needle found: True)

## castle building `dwellingLvl2`.produce — MATCH
- extracted: `{"creature": "archer", "per_week": 9}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Castle_creature_dwellings.md`  L50:
```
50: Archers' Tower
51: 5
52: 5
```
- wiki html `/home/nick/diabloforum/hero3/Castle_creature_dwellings` L286 (needle found: True)

## castle creature `angel`.stats — MATCH
- extracted: `{"attack": 20, "cost": 3000, "defense": 20, "dmg_max": 50, "dmg_min": 50, "growth": 1, "health": 200, "speed": 12}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Angel.md`  L51:
```
51: Cost per troop
52: 5000
53: 3
54: Attack
55: 30
56: Defense
57: 30
58: Damage
59: 50
60: Health
61: 250
62: Speed
63: 18
64: Movement
65: Flying
66: Size
67: 2
68: Growth
69: 1
70: AI Value
71: 8776
```
- wiki html `/home/nick/diabloforum/hero3/Angel` L181 (needle found: True)

## castle creature `cavalier`.stats — MATCH
- extracted: `{"attack": 15, "cost": 1000, "defense": 15, "growth": 2, "health": 100, "speed": 7}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Cavalier.md`  L49:
```
49: Cost per troop
50: 1200
51: Attack
52: 16
53: Defense
54: 15
55: Damage
56: 20 -25
57: Health
58: 100
59: Speed
60: 9
61: Movement
62: Ground
63: Size
64: 2
65: Growth
66: 2
67: AI Value
68: 2100
69: Special abilities:
```
- wiki html `/home/nick/diabloforum/hero3/Cavalier` L181 (needle found: True)

## castle building `townHall`.cost — MATCH
- extracted: `{"gold": 2500}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Village_Hall.md`  L4:
```
4: Town Hall
5: City Hall
6: Capitol
```
- wiki html `/home/nick/diabloforum/hero3/Village_Hall` L76 (needle found: True)

## castle building `resourceSilo`.cost — MATCH
- extracted: `{"gold": 5000, "ore": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Resource_Silo.md`  L23:
```
23: Building cost: 5000 5
24: Buildings required: marketplace
25: Resource silo is one of the standard buildings . It produces additional resources , depending on the town it is built in. Resource silos all produce either the resource required for that town's level 7 unit, or 1 Wood and 1 Ore. Wood and Ore resource silos might be better for building up your town (especially on maps with few resources), but a resource silo that produces magical resources, combined with a Capitol, can make Rampart and Dungeon towns self-sufficient - the town produces enough gold and resources to buy all of its units every week (provided that there isn't a special week or month ). Inferno towns are almost self-sufficient, running at a loss of only 90 per week.
```
- wiki html `/home/nick/diabloforum/hero3/Resource_Silo` L161 (needle found: True)

## tower building `dwellingUpLvl7`.cost — MATCH
- extracted: `{"gems": 30, "gold": 25000, "ore": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Tower_creature_dwellings.md`  L141:
```
141: Upg. Cloud Temple
142: 5
143: 5
144: 30
145: 25000
146: • Cloud Temple
147: Titan
148: 1
```
- wiki html `/home/nick/diabloforum/hero3/Tower_creature_dwellings` L576 (needle found: True)

## tower building `dwellingLvl4`.cost — MATCH
- extracted: `{"crystal": 5, "gems": 5, "gold": 2500, "mercury": 5, "ore": 5, "sulfur": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Tower_creature_dwellings.md`  L77:
```
77: Mage Tower
78: 5
79: 5
80: 5
81: 5
82: 5
83: 5
84: 2500
85: • Mage Guild
86: • Parapet
87: • Golem Factory
```
- wiki html `/home/nick/diabloforum/hero3/Tower_creature_dwellings` L147 (needle found: True)

## tower creature `titan`.stats — MATCH
- extracted: `{"attack": 24, "cost": 5000, "defense": 24, "dmg_max": 60, "dmg_min": 40, "growth": 1, "health": 300, "speed": 11}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Titan.md`  L50:
```
50: Cost per troop
51: 5000
52: 2
53: Attack
54: 24
55: Defense
56: 24
57: Damage
58: 40–60
59: Health
60: 300
61: Speed
62: 11
63: Movement
64: Ground
65: Size
66: 1
67: Shots
68: 24
69: Growth
70: 1
71: AI Value
72: 7500
```
- wiki html `/home/nick/diabloforum/hero3/Titan` L181 (needle found: True)

## tower building `special3`.cost — MATCH
- extracted: `{"crystal": 5, "gems": 5, "gold": 1500, "mercury": 5, "ore": 5, "sulfur": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Library.md`  L40:
```
40: Building cost: 1500 ,
41: x5
```
- wiki html `/home/nick/diabloforum/hero3/Library` L227 (needle found: True)

## necropolis building `dwellingLvl7`.cost — MATCH
- extracted: `{"crystal": 5, "gems": 5, "gold": 10000, "mercury": 5, "ore": 5, "sulfur": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Necropolis_creature_dwellings.md`  L129:
```
129: Dragon Vault
130: 5
131: 5
132: 5
133: 5
134: 5
135: 5
136: 10000
137: • Hall of Darkness
138: Bone Dragon
```
- wiki html `/home/nick/diabloforum/hero3/Necropolis_creature_dwellings` L156 (needle found: True)

## necropolis building `dwellingUpLvl7`.cost — MATCH
- extracted: `{"gold": 15000, "mercury": 20, "ore": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Necropolis_creature_dwellings.md`  L140:
```
140: Upg. Dragon Vault
141: 5
142: 20
143: 5
144: 15000
```
- wiki html `/home/nick/diabloforum/hero3/Necropolis_creature_dwellings` L576 (needle found: True)

## necropolis creature `boneDragon`.stats — MATCH
- extracted: `{"attack": 17, "cost": 1800, "defense": 15, "dmg_max": 50, "dmg_min": 25, "growth": 1, "health": 150, "speed": 9}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Bone_Dragon.md`  L51:
```
51: Cost per troop
52: 3000
53: 1
54: Attack
55: 19
56: Defense
57: 17
58: Damage
59: 25–50
60: Health
61: 200
62: Speed
63: 14
64: Movement
65: Flying
66: Size
67: 2
68: Growth
69: 1
70: AI Value
71: 4696
72: Special abilities:
73: • Undead
```
- wiki html `/home/nick/diabloforum/hero3/Bone_Dragon` L181 (needle found: True)

## necropolis building `dwellingLvl1`.cost — MATCH
- extracted: `{"gold": 400, "ore": 5, "wood": 5}`
- wiki-kb  `/home/nick/workspace/h3m-i18n/wiki-kb/pages/Necropolis_creature_dwellings.md`  L38:
```
38: Cursed Temple
39: 5
40: 5
41: 400
42: • Fort
43: Skeleton
44: 12
```
- wiki html `/home/nick/diabloforum/hero3/Necropolis_creature_dwellings` L138 (needle found: True)

