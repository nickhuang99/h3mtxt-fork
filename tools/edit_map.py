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

Exit codes: 0 = changes applied and verified; 1 = h3mtxt failed; 2 = a change
did not survive the round trip (the JSON and the .h3m disagree).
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


# ---------------------------------------------------------------- h3mtxt driver


def run_h3mtxt(binary, src, dst):
    proc = subprocess.run([binary, src, dst], capture_output=True, text=True)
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

    changes = []  # (path, value)
    if args.name is not None:
        changes.append(("basic_info.name", args.name))
    if args.description is not None:
        changes.append(("basic_info.description", args.description))
    for spec in args.option:
        if "=" not in spec:
            sys.stderr.write("[edit_map] --option needs PATH=VALUE, got %r\n" % spec)
            return 1
        path, raw = spec.split("=", 1)
        changes.append((path.strip(), typed(raw)))
    if not changes:
        sys.stderr.write("[edit_map] nothing to do: pass --name, --description or --option\n")
        return 1

    workdir = tempfile.mkdtemp(prefix="editmap-")
    try:
        json_path = os.path.join(workdir, "map.json")
        run_h3mtxt(binary, args.input, json_path)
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
            splices.append((start, end, json.dumps(value, ensure_ascii=False), path))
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
        run_h3mtxt(binary, args.output, reread)
        with open(reread, "r", encoding="utf-8") as fp:
            back = json.loads(strip_comments(fp.read()))

        failures = []
        for path, value in changes:
            got = back
            ok = True
            for part in path.split("."):
                if isinstance(got, list):
                    try:
                        got = got[int(part)]
                    except (ValueError, IndexError):
                        ok = False
                        break
                elif isinstance(got, dict) and part in got:
                    got = got[part]
                else:
                    ok = False
                    break
            if not ok or got != value:
                failures.append((path, value, got if ok else "<absent>"))

        for path, value, got in failures:
            sys.stderr.write("[edit_map] MISS %s: wanted %r, re-read %r\n"
                             % (path, value, got))
        if failures:
            sys.stderr.write("[edit_map] %d of %d change(s) did not survive the round trip\n"
                             % (len(failures), len(changes)))
            return 2

        src_bytes = decode_h3m(args.input, workdir)
        dst_bytes = decode_h3m(args.output, workdir)
        print("[edit_map] input   %s (%d bytes payload)" % (args.input, len(src_bytes)))
        print("[edit_map] output  %s (%d bytes payload)" % (args.output, len(dst_bytes)))
        for path, value in changes:
            print("[edit_map] APPLIED %s = %r" % (path, value))
        print("[edit_map] %d/%d change(s) verified in the re-read JSON"
              % (len(changes), len(changes)))
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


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
