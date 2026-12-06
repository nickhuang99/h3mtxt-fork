# How *h3mtxt* encodes strings in JSON

## The problem

Every string field of a `.h3m` / `.h3c` file is a **byte-transparent slot**: the
reader takes a length prefix and then exactly that many raw bytes, and the writer
puts a length prefix and the same bytes back. Nothing is transcoded — there is no
code page conversion anywhere in the format.

Those bytes are, in practice, text in **one single-byte ANSI code page**:

| where the map came from | the bytes are |
| --- | --- |
| Chinese release / Chinese-authored maps | GBK (cp936) |
| Russian | CP1251 |
| Central European | CP1250 |
| Western | CP1252 |

A JSON document, on the other hand, must be **valid UTF-8** (RFC 8259, §8.1), and
GBK text is generally not. Writing those bytes raw into the JSON text produced a
document that no standard parser would accept:

```
$ h3mtxt 收复台湾.h3m out.json
$ python3 -c 'import json; json.load(open("out.json"))'
UnicodeDecodeError: 'utf-8' codec can't decode byte 0xca in position 136
```

The failure happened at the parser, before a single field could be looked at—so
every consumer of the JSON was broken on every map that was not authored in ASCII.

## The encoding

*h3mtxt* carries the bytes through JSON **losslessly**, with one rule applied on
both sides:

| what | how it is written |
| --- | --- |
| valid UTF-8 text | verbatim |
| a byte `0xNN` that cannot take part in valid UTF-8 (`NN >= 0x80`) | `\udcNN` — the lone low surrogate U+DC00 + `NN` |
| a control byte `0x00`–`0x1F` without a short escape | `\u00NN` |
| `"` `\` `/` `\b` `\f` `\n` `\r` `\t` | the usual short escapes |

So the GBK bytes `ca d5 b8 b4 cc a8 cd e5` (`收复台湾`) are written as

```
"name": "\udcca\udcd5\udcb8\udcb4\udccc\udca8\udccd\udce5"
```

and read back as exactly those eight bytes.

**Why a lone surrogate and not `\u00NN` for the high bytes.** A UTF-8 sequence
encoding U+D800…U+DFFF cannot exist — it is invalid by definition — so the escape
namespace and the pass-through namespace are **disjoint**. `\u00NN` would alias
the genuine characters U+0080…U+00FF and silently rewrite a document that was
legitimately authored in UTF-8 (`\u00cb` is the character `Ë`, two bytes `c3 8b`;
`\udccb` is the byte `cb`). They are different things and must stay different.

**No code page is guessed, and nothing is ever dropped or replaced.** A byte that
cannot be represented is an error that names its offset and its hex value.

## Consuming the JSON

### Python

The convention is exactly Python's `surrogateescape` error handler, so the
standard library does everything:

```python
import json

with open("map.json", "rb") as fp:
    document = json.loads(fp.read().decode("utf-8"))

# the raw bytes the .h3m holds:
name_bytes = document["basic_info"]["name"].encode("utf-8", "surrogateescape")
# and the text they mean, once you say which code page:
name_text = name_bytes.decode("gbk")

print(name_text)   # 收复台湾
```

Going the other way — writing a value into the document — is the same pair in
reverse:

```python
raw = "英雄无敌".encode("gbk")                                      # the bytes
document["basic_info"]["name"] = raw.decode("utf-8", "surrogateescape")  # the carrier
```

`json.dump(..., ensure_ascii=True)` is **required** here: a lone surrogate cannot
be encoded to UTF-8 at all, and `ensure_ascii=False` would raise
`UnicodeEncodeError`. With `ensure_ascii=True` every surrogate is emitted as the
six ASCII bytes `\udcNN`, which is both valid UTF-8 and what the reader decodes.

### Any other language

The rule is one loop over the *bytes* of each string:

* decoding (JSON → map): a three-byte sequence `ED B2 80` … `ED B3 BF` (the UTF-8
  encoding of U+DC80…U+DCFF) becomes the single byte `80`…`FF`; everything else
  is copied as-is; anything else that is not valid UTF-8 is an error.
* encoding (map → JSON): each byte `>= 0x80` that does not begin or continue a
  valid UTF-8 sequence becomes `\udcNN`; the rest is copied.

The reference implementation of both directions is a single header,
[`src/h3mtxt/JsonCommon/JsonByteString.h`](../src/h3mtxt/JsonCommon/JsonByteString.h).

## Comments

*h3mtxt* annotates enum values with a `// ...` comment, e.g.

```
"format": 28, // Shadow of Death
```

RFC 8259 has no comments, so **a strict JSON parser rejects a document that
carries them** — independently of the encoding above. Pass `--no-comments` when
the document is going to be consumed by a standard JSON library:

```bash
h3mtxt --no-comments in.h3m out.json
```

The comments remain enabled by default so that a human reading the JSON keeps the
annotations.

## Round trip

`h3mtxt a.h3m b.json` followed by `h3mtxt b.json c.h3m` reproduces the map
**byte for byte** (after gunzipping, which is the only thing that can differ — a
map may be gzip-compressed or not). `tests/byte_carrier_test.py` measures exactly
that, on a map whose name is GBK bytes, with an ASCII map as the control.
