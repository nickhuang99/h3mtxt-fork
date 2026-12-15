<!-- doc-class: historical -->

# The new h3mtxt did not REGRESS — it is a different branch of the tree

**Task** `01a255f9-3fc5-7ae1-ae06-cd8a4f661707` · measured 2026-12-08 on nick-sager.

## The finding, in one paragraph

The two h3mtxt binaries in play were read as "old version, new version" of one
program. They are two **forks off the same upstream commit `bf3d55b`**:
`h3mtxt-fork` (local, `959dc6c` / `1b915cf`) carries the JSON byte-transport
carrier, and `mapgen-research/h3mtxt-src` (local, `5d53103`) descends from the same
`bf3d55b` **without** it — the carrier header is not "removed" from the newer
tree, it was **never in it**. So the illegal-UTF-8 JSON of the newer binary is not
a regression to file upstream; it is a missing feature that has to be **ported
forward**.

## The three measurements that settle it

**1. The carrier file's history is disjoint between the two trees.**

```bash
$ cd /home/nick/workspace/h3m-i18n/h3mtxt-fork
$ git log --oneline --all -- src/h3mtxt/JsonCommon/JsonByteString.h
959dc6c fix(json): carry a map's raw code-page bytes through JSON as \udcNN, and stop inventing UTF-8

$ cd /home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src
$ git log --oneline --all -- src/h3mtxt/JsonCommon/JsonByteString.h | wc -l
0
$ ls src/h3mtxt/JsonCommon/JsonByteString.h
ls: cannot access '.../JsonByteString.h': No such file or directory
$ git cat-file -t 959dc6c
fatal: Not a valid object name 959dc6c
```

**2. Both trees DO descend from the same upstream commit — that is why they look
like versions of one program.**

```bash
$ git merge-base --is-ancestor bf3d55b HEAD   # in EACH tree, exit 0 both times
mapgen HEAD = 5d531038bfd96e83859b6a57e6635c86a632d7a2
fork   HEAD = 1b915cf92f9ae9268e02db53deefee585c7158c8
common base = bf3d55b839ec4bf14700f2ef955007f6a8f3d8ef
```

`bf3d55b` is upstream master ("Add h3m::SecondarySkillType::None …"), an ancestor
of both. The fork then added `4267fe2` (GCC 13 build + `tools/edit_map.py`),
`959dc6c` (the carrier) and `1b915cf` (its boundary test); mapgen's tree went a
different way (`64651a4` RoE 0x0E read/write, `5d53103` …) and never met the
carrier commit.

**3. The binaries differ exactly where the source differs.** On the same map
(`full-translated-20261205/Qian.h3m`), strict decode of the emitted JSON:

| binary | md5 | strict `b.decode('utf-8')` | `\udcNN` escapes | raw ≥0x80 bytes |
|---|---|---|---|---|
| new (`mapgen …/verify/h3mtxt`) | `4a77b5dc58bd9d33d338c6deff85716e` | **FAILS** — `'utf-8' codec can't decode byte 0xbe in position 164` | 0 | 1706 |
| old (`h3mtxt-fork/build-native/…`) | `edcd485786f7530e49b3d6d0adf3a8e1` | ok | 1221 | 485 |

The illegal bytes are the map's own GBK text, written verbatim:

```
new:  "description": "\xbe\xfd\xd7\xd3\xd6\xd5\xc8\xd5\xc7\xac\xc7\xac\xa3\xac…"
old:  "description": "\udcBE\udcFD\udcD7\udcD3\udcD6\udcD5\udcC7\udcAC…"
```

`strings` on the new binary finds no carrier text at all; on the old it finds the
`-h` paragraph that documents it. A consumer that reads the new JSON as latin-1
and writes it back as UTF-8 therefore produces the GBK double-transcoding mojibake
seen downstream — a consequence of the carrier's absence, not of a codepage bug.

## What the port is (and is not)

`roe-i18n/patches/h3mtxt-json-byte-carrier.patch` re-applies the fork's carrier to
the mapgen tree — four production files plus one new header:

| file | change |
|---|---|
| `src/h3mtxt/JsonCommon/JsonByteString.h` | **new** — the carrier (from the fork, unchanged) |
| `src/h3mtxt/JsonCommon/CMakeLists.txt` | register the header in the header-only target |
| `src/h3mtxt/Medea/JsonWriterImpl.cpp` | `writeString` routes non-UTF-8 bytes through `\udcNN` |
| `src/h3mtxt/H3JsonReader/H3JsonReaderBase/H3JsonReaderBase.cpp` | string reads run `decodeFromJson` |
| `src/h3mtxt/h3mtxt.cpp` | the `-h` contract paragraph comes back |

**Deliberately not taken from the fork**: its `--no-comments` flag and its
`setCommentsEnabled` plumbing (a separate, independent defect — RFC 8259 has no
comments, so a standard parser rejects every h3mtxt document whether or not the
bytes are legal), and its GCC-13 compatibility commits (the mapgen tree already
builds under the same GCC). Those would enlarge the port without touching the
carrier contract, and a patch that changes more than it must is a patch whose
failure modes you cannot separate.

The disjointness that makes the carrier safe is in the header and is **tested**,
not assumed: `\udcNN` is a lone low surrogate, and a UTF-8 byte sequence encoding
U+D800..U+DFFF is itself illegal — so the escape namespace and the verbatim
namespace cannot overlap. Measured: rewriting a genuine `中文 name` field as real
UTF-8 bytes survives the round trip unchanged (`\xe4\xb8\xad\xe6\x96\x87` in, same
out), i.e. a document that was already correct is not rewritten.

## Reproduce

```bash
./roe-i18n/verify-json-byte-carrier.sh \
  --src /home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src \
  --maps /home/nick/workspace/h3m-i18n/full-translated-20261205 \
  --work  /home/nick/.gopi/sessions/01a255f9-3fc5-7ae1-ae06-cd8a4f661707/verify-run \
  --limit 40 \
  --control-binary /home/nick/workspace/h3m-i18n/mapgen-research/h3mtxt-src/verify/h3mtxt
```

Measured on 2026-12-08 (`--limit 40`, the first 40 maps of that corpus by name):

```
# build_seconds=21
# help_contract_paragraph=yes
# maps=40 strict_utf8_failures=0 payload_roundtrip_failures=0 maps_with_carrier_escapes=32
# control_binary=…/verify/h3mtxt control_maps=40 control_strict_utf8_failures=32
# VERDICT PASS
```

The control arm is the point: the **unpatched** binary fails strict UTF-8 on 32 of
those 40 maps, the patched one on none, and 33275 `\udcNN` escapes appear in the
patched output where the unpatched output had zero. Payload-level round trips are
identical on all 40 (gzip header fields differ per run, so the container is
decompressed before comparing).

## What this does not fix

- `--no-comments` does not exist in this tree: the emitted JSON still carries
  `// Shadow of Death`-style annotations, so `json.loads` still refuses it even
  after the patch (the `json=no-comments:` column in `results.tsv`). That is the
  fork's **other** commit and a separate task.
- The patch is applied to a **copy** of `mapgen-research/h3mtxt-src` in this run's
  evidence tree; nothing under `/home/nick/workspace/h3m-i18n/**` was written
  (Rule 6b/6c). Landing it means applying it there, or upstreaming it.
