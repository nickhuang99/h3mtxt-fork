<!-- doc-class: normative -->
# Product naming: a map's own title, not its source file name

**The rule.** A translated map's PRODUCT file name is derived from the map's own
`basic_info.name` after translation, not from the source `.h3m` file name. A
source name that is already ASCII keeps its existing spelling byte for byte
(renaming it would orphan a product the game menu already lists); a source name
that is not ASCII takes an ASCII slug of its translated title, falling back to
the opaque `zh-<md5[:8]>` handle when the title is absent or unspellable.

One implementation, `translated-508-v2/pipeline/pipeline.py`:

| symbol | answers |
|---|---|
| `ascii_stem(name, md5)` | an ASCII spelling of the SOURCE FILE NAME (injective via `~xx` escapes) |
| `map_title(doc_bytes)` | the `basic_info.name` text carried by an h3mtxt document |
| `title_slug(title, md5)` | that title as an ASCII, human-readable stem |
| `product_stem(name, md5, title)` | **the decision**: ASCII name → `ascii_stem`; otherwise → `title_slug` |

`process_one()` calls `product_stem(name, md5, map_title(patched))`, where
`patched` is the document about to be encoded — so the product is named after
the bytes it is about to carry, not after what the source used to say.

## The defect this closes

The 2026-12-13 delivery (`/home/nick/diabloforum/maps/2026-12-13`, 508 maps) had
nine maps under Cyrillic source names while the maps themselves already said
English:

```
'Заря Халифата.h3m'          -> title 'Zarya Halifata'
'Кладбище драконов.h3m'      -> title "Dragon's Lair"
'Лунный Мотылёк.h3m'         -> title '{Lunar Moth}'
'Мир Архангелов.h3m'         -> title 'Might of the Archangels'
'Нити Судьбы. Часть III.h3m' -> title 'In the Name of Fate. Part III'
'Нити Судьбы. Часть IV.h3m'  -> title 'Initiation of Fate IV part'
'Сглаз дракона.h3m'          -> title "The dragon's eye."
'Собрание магов.h3m'         -> title 'MAGIC DUEL'
'приключения lu4kycat.h3m'   -> title "lu4kycat's adventures"
```

Nothing in the pipeline read the title before naming the product: `ascii_stem()`
answered `zh-<md5[:8]>` for every non-ASCII name, and the delivery tooling then
used the SOURCE name as the delivered file name.

## Two measured traps

**`node[3]`, not `node[1]:node[2]`.** catalog's string node is
`('str', start, end, body)` where `start`/`end` INCLUDE the quotes
(`catalog._string`) and `body` is the bytes between them. Slicing the document
with the span hands the slugger a title wrapped in `"`, and the product name
came out as `"Dragon's Lair"`-with-quotes before that was fixed.

**A title cannot be injective, and does not need to be.** Two maps may share a
title. `place_product()` already refuses to overwrite a target whose bytes
differ, so a collision costs a content-addressed suffix on the second product,
never a lost one. Injectivity is a property of `ascii_stem()`'s escape encoding;
a human-readable slug buys readability instead, deliberately.

## Repairing a delivery that already landed

`translated-508-v2/pipeline/normalize_delivery_names.py` applies the SAME rule
(`product_stem`) to a directory that is already delivered, so a batch can be
repaired without re-translating it:

```bash
python3 normalize_delivery_names.py --dir DIR            # dry run (default)
python3 normalize_delivery_names.py --dir DIR --apply    # rename + rewrite manifest
```

It proves, per file, that md5 and size are identical before and after (a rename,
never a rewrite), refuses a target that holds different bytes, rewrites ONLY the
`filename` column of `manifest.tsv` (asserting every other cell of every other
column is unchanged, so a rename cannot desynchronize the ledger), and writes the
old→new map as the rollback record.

## Regression

`python3 translated-508-v2/pipeline/test_title_naming.py` — the minimal
reproduction is a Cyrillic source name plus an English title, asserted to yield
an ASCII stem that is not the `zh-<md5>` handle; it pins all nine delivered
cases, the ASCII-name-is-untouched rule, the fallback, ASCII-ness across seven
non-Latin scripts, the quote-strip, and the delivery leg's refusal to overwrite.
`test_injective_naming.py` (the sibling apostrophe/backtick change) still passes
unchanged — this change defers to `ascii_stem` for ASCII names rather than
re-implementing it.
