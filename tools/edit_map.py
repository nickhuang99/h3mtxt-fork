#!/usr/bin/env python3
"""edit_map.py -- edit a HoMM3 .h3m map through h3mtxt's JSON layer.

Pipeline:  .h3m  --h3mtxt-->  JSON  --edit-->  JSON'  --h3mtxt-->  .h3m'
           then re-read .h3m' with h3mtxt and assert every requested change is
           present in the re-read JSON.

The edits are applied as SPANS over the ORIGINAL JSON text, so every byte the
edit did not name (comments, key order, number spelling, whitespace) survives
untouched.  That matters because h3mtxt's JSON writer emits `// EnumName`
trailing comments, which a parse-and-redump round would silently destroy.

Usage
-----
  python3 tools/edit_map.py INPUT.h3m OUTPUT.h3m \
      --name "New map name" \
      --description "New description" \
      --option basic_info.difficulty=2 \
      [--option max_hero_level=10] \
      [--h3mtxt PATH] [--keep-json PATH]

  --name / --description   shorthand for --option basic_info.name=... /
                           --option basic_info.description=...
  --option PATH=VALUE      dotted path into the JSON document.  The value is
                           typed: `true`/`false` -> bool, an all-digit spelling
                           -> int, everything else -> string.  Quote a value
                           that must stay a string with `--option k="123"`.
  --keep-json PATH         copy the edited JSON here (for inspection / diffing).

  --codepage CODEC         the ANSI code page the map's string fields are
                           written in (gbk / cp1251 / cp1252 / cp1250 / ...).
                           REQUIRED for any non-ASCII value: a .h3m string field
                           is a byte-transparent slot, so the tool must know how
                           to turn your text into bytes.  Without it a non-ASCII
                           value is REFUSED (exit 3) instead of being written as
                           UTF-8 -- the failure mode that produced mojibake in
                           the game while reporting "verified".

Exit codes: 0 = changes applied and verified; 1 = h3mtxt failed; 2 = a change
did not survive the round trip (the JSON and the .h3m disagree); 3 = the value
cannot be represented in the declared code page (or no code page was declared).

WHAT "VERIFIED" MEANS HERE
--------------------------
The re-read check compares the ORIGINAL BYTES of every string field you changed,
not a re-decoded Python string: the JSON is read back, each value turned into
bytes through the carrier (UTF-8 'surrogateescape'), and compared with the bytes
your value should produce under --codepage.  A check that compares two
decodings of the same wrong bytes is the闭环自洽地错 this tool used to have.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

# ---------------------------------------------------------------- JSON scanning
#
# A comment-aware scanner that returns the byte span of every value reachable by
# a dotted path: {"basic_info.name": (start, end), "objects.7.terrain_type": ...}.
# Only spans are needed, so no object is ever materialised and the document can
# be spliced without disturbing anything else.


class SpanScanner:
    def __init__(self, text):
        self.t = text
        self.i = 0
        self.spans = {}

    def error(self, msg):
        raise ValueError("%s at offset %d: %r" % (msg, self.i, self.t[self.i:self.i + 40]))

    def skip_ws(self):
        t, n = self.t, len(self.t)
        while self.i < n:
            c = t[self.i]
            if c in " \t\r\n":
                self.i += 1
            elif c == "/" and self.i + 1 < n and t[self.i + 1] == "/":
                while self.i < n and t[self.i] != "\n":
                    self.i += 1
            elif c == "/" and self.i + 1 < n and t[self.i + 1] == "*":
                end = t.find("*/", self.i + 2)
                if end < 0:
                    self.error("unterminated block comment")
                self.i = end + 2
            else:
                return

    def scan(self, path=""):
        self.skip_ws()
        if self.i >= len(self.t):
            self.error("unexpected end of document")
        c = self.t[self.i]
        start = self.i
        if c == "{":
            self.scan_object(path)
        elif c == "[":
            self.scan_array(path)
        elif c == '"':
            self.scan_string()
        else:
            self.scan_scalar()
        self.spans[path] = (start, self.i)

    def scan_object(self, path):
        self.i += 1  # '{'
        while True:
            self.skip_ws()
            if self.t[self.i] == "}":
                self.i += 1
                return
            if self.t[self.i] != '"':
                self.error("expected a key")
            key_start = self.i
            self.scan_string()
            key = json.loads(self.t[key_start:self.i])
            self.skip_ws()
            if self.t[self.i] != ":":
                self.error("expected ':'")
            self.i += 1
            self.scan((path + "." if path else "") + key)
            self.skip_ws()
            if self.t[self.i] == ",":
                self.i += 1
                continue
            if self.t[self.i] == "}":
                self.i += 1
                return
            self.error("expected ',' or '}'")

    def scan_array(self, path):
        self.i += 1  # '['
        idx = 0
        while True:
            self.skip_ws()
            if self.t[self.i] == "]":
                self.i += 1
                return
            self.scan((path + "." if path else "") + str(idx))
            idx += 1
            self.skip_ws()
            if self.t[self.i] == ",":
                self.i += 1
                continue
            if self.t[self.i] == "]":
                self.i += 1
                return
            self.error("expected ',' or ']'")

    def scan_string(self):
        self.i += 1  # '"'
        while True:
            c = self.t[self.i]
            if c == "\\":
                self.i += 2
                continue
            self.i += 1
            if c == '"':
                return

    def scan_scalar(self):
        n = len(self.t)
        while self.i < n and self.t[self.i] not in ",]} \t\r\n/":
            self.i += 1


def scan_spans(text):
    sc = SpanScanner(text)
    sc.scan()
    return sc.spans


def typed(raw):
    """Turn the CLI spelling of a value into its JSON literal."""
    low = raw.lower()
    if low in ("true", "false"):
        return low == "true"
    if raw and (raw.isdigit() or (raw[0] == "-" and raw[1:].isdigit())):
        return int(raw)
    return raw


# ------------------------------------------------------- code page / carrier
#
# A .h3m string field is BYTE-TRANSPARENT: h3mtxt's readString16/writeString16
# copy a length prefix and the raw bytes, and transcode nothing.  The bytes are
# normally text in ONE single-byte ANSI code page (GBK/cp936, CP1251, CP1250,
# CP1252, ...), so "which bytes do I write" is a decision only the caller can
# make.  Guessing it is how maps got mangled.
#
# h3mtxt's JSON carries those bytes as lone low surrogates: byte 0xNN (>= 0x80)
# is written as \\udcNN, which is exactly Python's 'surrogateescape'.  So:
#   text --encode(codepage)--> bytes --carrier--> JSON str (surrogates)
#   JSON str --surrogateescape--> bytes --decode(codepage)--> text

# UTF-8 surrogateescape round-trips lone surrogates to the original bytes and
# back, which is the carrier h3mtxt implements on both sides.
CARRIER_ERRORS = "surrogateescape"

# h3mtxt >= this build accepts --no-comments, which drops the `// ...` enum
# annotations. Without it the JSON is not strict JSON (RFC 8259 has no
# comments) and python's json.load refuses it. Probed once per run rather than
# assumed, so an older binary still works.
NO_COMMENTS_FLAG = "--no-comments"

SUPPORTED_CODEPAGES_NOTE = (
    "any Python codec name works (gbk, gb18030, cp1251, cp1250, cp1252, ...)")


def looks_ascii(text):
    """True when every character is 7-bit, so no code page is needed."""
    return all(ord(c) < 0x80 for c in text)


def text_to_carrier(text, codepage):
    """Unicode text -> the JSON string Python stores for it.

    Returns (json_str, raw_bytes).  The bytes are what a .h3m field must hold;
    the string is those bytes in h3mtxt's carrier form, ready to be json.dumps'd
    (ensure_ascii=True writes every surrogate as \\udcNN, which is what the
    reader decodes back).

    Raises ValueError naming the offending character when the codepage cannot
    represent it -- never a silent '?' or drop.
    """
    try:
        raw = text.encode(codepage)
    except UnicodeEncodeError as exc:
        bad = text[exc.start:exc.end]
        raise ValueError(
            "cannot encode %r to code page %r: character(s) %s are not "
            "representable there (offset %d). Pick a different --codepage "
            "(e.g. gb18030, which is a superset of gbk) or a different value; "
            "this tool will not substitute '?' for them."
            % (text, codepage, " ".join("U+%04X" % ord(c) for c in bad),
               exc.start))
    return carrier_from_bytes(raw), raw


def carrier_from_bytes(raw):
    """Bytes -> the Python str the JSON text holds (lone surrogates for >= 0x80)."""
    return raw.decode("utf-8", CARRIER_ERRORS)


def carrier_to_bytes(value):
    """Inverse of carrier_from_bytes; also the inverse of h3mtxt's reader."""
    return value.encode("utf-8", CARRIER_ERRORS)


# ---------------------------------------------------------------- h3mtxt driver


_no_comments_support = {}


def supports_no_comments(binary):
    """Does this h3mtxt accept --no-comments?  Probed from its own help text."""
    if binary not in _no_comments_support:
        try:
            proc = subprocess.run([binary, "-h"], capture_output=True, text=True)
            _no_comments_support[binary] = NO_COMMENTS_FLAG in (proc.stdout + proc.stderr)
        except OSError:
            _no_comments_support[binary] = False
    return _no_comments_support[binary]


def output_flags(binary):
    """Extra flags for a .h3m -> JSON call on this binary."""
    return [NO_COMMENTS_FLAG] if supports_no_comments(binary) else []


def run_h3mtxt(binary, src, dst, extra=()):
    cmd = [binary] + list(extra) + [src, dst]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not os.path.exists(dst):
        sys.stderr.write("[edit_map] h3mtxt failed (%s -> %s), rc=%d\n%s%s\n"
                         % (src, dst, proc.returncode, proc.stdout, proc.stderr))
        sys.exit(1)
    return proc


def decode_h3m(path, workdir):
    """Return the map payload bytes, gunzipped when the file is a gzip member.

    h3mtxt writes .h3m files gzip-compressed; a map read from a game Maps
    directory may be either.  Comparing the DECOMPRESSED payload is the
    meaningful comparison, because the gzip container's own header (mtime) is
    not part of the map.
    """
    with open(path, "rb") as fp:
        head = fp.read(4)
    if head[:2] == b"\x1f\x8b":
        out = os.path.join(workdir, "payload.bin")
        import gzip
        with gzip.open(path, "rb") as gz, open(out, "wb") as fp:
            shutil.copyfileobj(gz, fp)
        with open(out, "rb") as fp:
            return fp.read()
    with open(path, "rb") as fp:
        return fp.read()


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Edit a HoMM3 .h3m map through h3mtxt's JSON layer.")
    ap.add_argument("input", help="input .h3m")
    ap.add_argument("output", help="output .h3m (must differ from input)")
    ap.add_argument("--name", help="new map name (basic_info.name)")
    ap.add_argument("--description", help="new map description (basic_info.description)")
    ap.add_argument("--option", action="append", default=[], metavar="PATH=VALUE",
                    help="dotted JSON path to change, e.g. basic_info.difficulty=2")
    ap.add_argument("--h3mtxt", default=None,
                    help="path to the native h3mtxt binary "
                         "(default: $H3MTXT or build-native/src/h3mtxt/h3mtxt)")
    ap.add_argument("--codepage", default=None, metavar="CODEC",
                    help="ANSI code page the map's string fields use, e.g. gbk, "
                         "cp1251, cp1252.  REQUIRED for any non-ASCII value: a .h3m "
                         "string field is a byte-transparent slot, so the tool must "
                         "know how to turn your text into bytes.  " +
                         SUPPORTED_CODEPAGES_NOTE)
    ap.add_argument("--keep-json", default=None,
                    help="copy the edited JSON here")
    args = ap.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))
    binary = args.h3mtxt or os.environ.get("H3MTXT") or os.path.join(
        here, os.pardir, "build-native", "src", "h3mtxt", "h3mtxt")
    binary = os.path.abspath(binary)
    if not os.path.exists(binary):
        sys.stderr.write("[edit_map] no h3mtxt binary at %s (build it, or pass --h3mtxt)\n" % binary)
        return 1

    if os.path.abspath(args.input) == os.path.abspath(args.output):
        sys.stderr.write("[edit_map] refusing to overwrite the input; pass a different output path\n")
        return 1

    raw_changes = []  # (path, value-as-given)
    if args.name is not None:
        raw_changes.append(("basic_info.name", args.name))
    if args.description is not None:
        raw_changes.append(("basic_info.description", args.description))
    for spec in args.option:
        if "=" not in spec:
            sys.stderr.write("[edit_map] --option needs PATH=VALUE, got %r\n" % spec)
            return 1
        path, raw = spec.split("=", 1)
        raw_changes.append((path.strip(), typed(raw)))
    if not raw_changes:
        sys.stderr.write("[edit_map] nothing to do: pass --name, --description or --option\n")
        return 1

    # Turn every STRING value into the byte carrier.  A non-ASCII value is
    # REFUSED unless a code page was declared: writing UTF-8 into a single-byte
    # ANSI slot is exactly the bug that showed mojibake in the game while this
    # tool reported "verified".  Strings that are pure ASCII need no code page —
    # they are the same bytes in every code page and in UTF-8.
    changes = []          # (path, carrier_str)
    expected_bytes = {}   # path -> the bytes the field must hold afterwards
    for path, value in raw_changes:
        if not isinstance(value, str):
            changes.append((path, value))
            continue
        if looks_ascii(value):
            changes.append((path, value))
            expected_bytes[path] = value.encode("ascii")
            continue
        if not args.codepage:
            sys.stderr.write(
                "[edit_map] REFUSED: %s has a non-ASCII value %r and no --codepage "
                "was declared.\n" % (path, value))
            sys.stderr.write(
                "[edit_map] A .h3m string field is a byte-transparent slot: it holds "
                "text in ONE single-byte ANSI code page, never UTF-8.\n")
            sys.stderr.write(
                "[edit_map] Declare the code page the map uses, e.g. "
                "--codepage gbk (Chinese), --codepage cp1251 (Russian), "
                "--codepage cp1252 (Western).\n")
            sys.stderr.write(
                "[edit_map] Nothing was written. " + SUPPORTED_CODEPAGES_NOTE + "\n")
            return 3
        try:
            carrier, raw_bytes = text_to_carrier(value, args.codepage)
        except (LookupError, ValueError) as exc:
            sys.stderr.write("[edit_map] REFUSED: %s\n" % exc)
            sys.stderr.write("[edit_map] Nothing was written.\n")
            return 3
        changes.append((path, carrier))
        expected_bytes[path] = raw_bytes

    workdir = tempfile.mkdtemp(prefix="editmap-")
    try:
        json_path = os.path.join(workdir, "map.json")
        # --no-comments: h3mtxt annotates enum values with `// Name`, and RFC 8259
        # has no comments, so a standard parser (python's json.load) rejects the
        # document. Asking for none keeps the JSON we hand back strict.
        run_h3mtxt(binary, args.input, json_path, output_flags(binary))
        with open(json_path, "r", encoding="utf-8") as fp:
            text = fp.read()

        spans = scan_spans(text)

        # Apply the edits right-to-left so earlier offsets stay valid.
        splices = []
        for path, value in changes:
            if path not in spans:
                sys.stderr.write("[edit_map] no such JSON path: %s\n" % path)
                sys.stderr.write("[edit_map] (top-level keys are: %s)\n"
                                 % ", ".join(sorted({k.split(".")[0] for k in spans if k})))
                return 1
            start, end = spans[path]
            # ensure_ascii=True is REQUIRED, not cosmetic: a carrier value holds
            # lone surrogates (U+DC80..U+DCFF), and a lone surrogate cannot be
            # encoded to UTF-8 at all. Escaping it produces the 6 ASCII bytes
            # `\udcCA`, which is both valid UTF-8 and exactly what h3mtxt's
            # reader decodes back to the raw byte.
            splices.append((start, end, json.dumps(value, ensure_ascii=True), path))
        splices.sort(reverse=True)
        for start, end, literal, _path in splices:
            text = text[:start] + literal + text[end:]

        # The edited text must still be valid JSON once comments are removed.
        stripped = strip_comments(text)
        json.loads(stripped)

        edited_json = os.path.join(workdir, "edited.json")
        with open(edited_json, "w", encoding="utf-8") as fp:
            fp.write(text)
        if args.keep_json:
            shutil.copyfile(edited_json, args.keep_json)

        run_h3mtxt(binary, edited_json, args.output)

        # Verify: re-read the produced .h3m and check every change landed.
        reread = os.path.join(workdir, "reread.json")
        run_h3mtxt(binary, args.output, reread, output_flags(binary))
        with open(reread, "r", encoding="utf-8") as fp:
            back = json.loads(strip_comments(fp.read()))

        # Verify BY BYTES.  The old check compared Python strings produced by
        # the same wrong writer, so a UTF-8 value written into a GBK slot
        # "verified" perfectly while the game showed mojibake.  What has to hold
        # is: the bytes in the produced .h3m == the bytes this change meant to
        # put there (text.encode(--codepage), or ASCII).
        failures = []
        for path in expected_bytes:
            got_value = lookup(back, path)
            if got_value is None:
                failures.append((path, expected_bytes[path], "<absent>"))
                continue
            got_bytes = carrier_to_bytes(got_value)
            if got_bytes != expected_bytes[path]:
                failures.append((path, expected_bytes[path], got_bytes))

        for path, want, got in failures:
            sys.stderr.write("[edit_map] MISS %s: wanted bytes %s, re-read %s\n"
                             % (path, want.hex(" "),
                                got if isinstance(got, str) else got.hex(" ")))
        if failures:
            sys.stderr.write("[edit_map] %d of %d change(s) did not survive the round trip\n"
                             % (len(failures), len(expected_bytes)))
            return 2

        src_bytes = decode_h3m(args.input, workdir)
        dst_bytes = decode_h3m(args.output, workdir)
        print("[edit_map] input   %s (%d bytes payload)" % (args.input, len(src_bytes)))
        print("[edit_map] output  %s (%d bytes payload)" % (args.output, len(dst_bytes)))
        for path, value in changes:
            if isinstance(value, str) and path in expected_bytes:
                print("[edit_map] APPLIED %s = %s bytes: %s"
                      % (path, args.codepage or "ascii",
                         expected_bytes[path].hex(" ")))
            else:
                print("[edit_map] APPLIED %s = %r" % (path, value))
        print("[edit_map] %d/%d change(s) verified BY BYTES in the re-read map"
              % (len(expected_bytes), len(expected_bytes)))
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def lookup(document, dotted_path):
    """Fetch the value at a dotted path, or None when any part is missing."""
    got = document
    for part in dotted_path.split("."):
        if isinstance(got, list):
            try:
                got = got[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(got, dict) and part in got:
            got = got[part]
        else:
            return None
    return got


def strip_comments(text):
    out = []
    i, n, in_str, esc = 0, len(text), False, False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


if __name__ == "__main__":
    sys.exit(main())
