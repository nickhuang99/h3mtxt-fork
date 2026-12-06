#!/usr/bin/env python3
"""byte_carrier_test.py -- the minimal repro for the byte-transparent carrier.

WHAT IT PROVES
--------------
A .h3m string field holds bytes, not text: readString16/writeString16 copy a
length prefix and the raw bytes and transcode nothing. Those bytes are normally
text in ONE single-byte ANSI code page (GBK, CP1251, ...), which is not valid
UTF-8, so a JSON carrier has to escape them reversibly or the whole toolchain
breaks at the parser.

Three claims, each measured, no mock:

  1. NON-ASCII (positive): a map whose name is GBK bytes d3 a2 d0 db ce de b5 d0
     ('英雄无敌') becomes a JSON document that is valid UTF-8 and that python's
     strict json.load accepts; writing that JSON back to .h3m reproduces the
     name bytes EXACTLY (and nothing else changes).
  2. ASCII (negative control): an all-ASCII map round-trips byte-identically, so
     a failure in 1 cannot be blamed on the carrier changing unrelated bytes.
  3. The carrier is injective: a byte >= 0x80 is `\\udcNN` and NOT the genuine
     character U+00NN, so a legitimately UTF-8 map is not silently rewritten.

Run:  python3 tests/byte_carrier_test.py [--h3mtxt PATH] [--fixture MAP.h3m]
Exit: 0 = all checks pass; 1 = a check failed; 2 = the fixture/binary is missing.
"""

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_BINARY = os.path.join(ROOT, "build-native", "src", "h3mtxt", "h3mtxt")
# An existing SoD map the repository already tracks, so this test adds no binary
# to the tree (a .h3m is a blob; the recipe is the artifact). Its name is pure
# ASCII, which is exactly what the negative control needs; the non-ASCII case is
# produced by SPLICING the GBK bytes into the name field of a copy.
DEFAULT_FIXTURE = os.path.join(ROOT, "doc", "tutorial", "test_map.h3m")

# The 8 GBK bytes of '英雄无敌'. Written as bytes, not as a str: the point is
# that the map stores bytes and nothing in this tool may re-interpret them.
GBK_NAME_BYTES = bytes.fromhex("d3a2d0dbcedeb5d0")
GBK_NAME_TEXT = GBK_NAME_BYTES.decode("gbk")

# Name field layout for the map formats this test accepts (AB and SoD):
#   u32 length at offset 10, then the bytes at offset 14.
NAME_LEN_OFFSET = 10
NAME_OFFSET = 14

NO_COMMENTS = "--no-comments"


def fail(message):
    print("FAIL  " + message)
    return 1


def payload_of(path):
    """The map payload: gunzip when the file is a gzip member, else the bytes."""
    with open(path, "rb") as fp:
        head = fp.read(2)
    if head == b"\x1f\x8b":
        with gzip.open(path, "rb") as gz:
            return gz.read()
    with open(path, "rb") as fp:
        return fp.read()


def read_name(payload):
    length = int.from_bytes(payload[NAME_LEN_OFFSET:NAME_LEN_OFFSET + 4], "little")
    return payload[NAME_OFFSET:NAME_OFFSET + length]


def splice_name(payload, new_name):
    """Rewrite a .h3m payload's name field, byte-count preserved in its prefix."""
    length = int.from_bytes(payload[NAME_LEN_OFFSET:NAME_LEN_OFFSET + 4], "little")
    head = payload[:NAME_LEN_OFFSET] + len(new_name).to_bytes(4, "little")
    return head + new_name + payload[NAME_OFFSET + length:]


def run(binary, src, dst, extra=()):
    proc = subprocess.run([binary] + list(extra) + [src, dst],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("h3mtxt %s -> %s failed rc=%d\n%s%s"
                           % (src, dst, proc.returncode, proc.stdout, proc.stderr))
    return proc


def carrier_to_bytes(value):
    """The inverse of the carrier h3mtxt applies to a JSON string field."""
    return value.encode("utf-8", "surrogateescape")


def bytes_to_carrier(raw):
    return raw.decode("utf-8", "surrogateescape")


# The carrier's BOUNDARY: every row is (label, JSON value, the bytes the .h3m
# field must hold). Both halves are pinned — a genuine UTF-8 character has to pass
# THROUGH untouched, and each escape shape has to land as its own byte — because
# an implementation that "just escapes everything >= 0x80" would corrupt a
# document authored in UTF-8, and one that passes everything through is the bug
# this file exists for.
BOUNDARY_TABLE = [
    ("valid-utf8-2byte", "\u00d7", b"\xc3\x97"),          # 'x' with a diaeresis-less multiplication sign
    ("valid-utf8-3byte-cjk", "\u82f1\u96c4", b"\xe8\x8b\xb1\xe9\x9b\x84"),
    ("carrier-single", "\udccb", b"\xcb"),
    ("control-0x01", "\u0001", b"\x01"),
    ("mixed", "A\udcd3B\u00e9", b"A\xd3B\xc3\xa9"),
    ("empty", "", b""),
]


def boundary_table_holds(binary, base, work, failures):
    """Each row: the JSON value must produce exactly those bytes, and re-reading
    that map must give the same JSON value back."""
    ok = True
    for label, value, want in BOUNDARY_TABLE:
        document = json.loads(json.dumps(base))
        document["basic_info"]["name"] = value
        json_path = os.path.join(work, "bound-%s.json" % label)
        map_path = os.path.join(work, "bound-%s.h3m" % label)
        back_json = os.path.join(work, "bound-%s-back.json" % label)
        with open(json_path, "w", encoding="utf-8") as fp:
            json.dump(document, fp, ensure_ascii=True)
        run(binary, json_path, map_path)
        got = read_name(payload_of(map_path))
        run(binary, back_json and map_path, back_json, [NO_COMMENTS])
        back = json.loads(open(back_json, "rb").read().decode("utf-8"))["basic_info"]["name"]
        back_bytes = carrier_to_bytes(back)
        if got != want or back_bytes != want:
            print("FAIL  boundary %-20s wrote %s (want %s), re-read %s"
                  % (label, got.hex(" ") or "(empty)", want.hex(" ") or "(empty)",
                     back_bytes.hex(" ") or "(empty)"))
            ok = False
    if ok:
        print("ok    boundary table: %d row(s) — genuine UTF-8 passes through, "
              "each escape lands as its own byte, all re-read identically"
              % len(BOUNDARY_TABLE))
    return ok


def genuine_char_is_not_aliased(binary, base, work, failures):
    """A real U+00CB must stay C3 8B; a carrier 0xCB must stay the byte CB.

    Returns True when both readings hold. Proven by writing the SAME document
    two ways and comparing the resulting map bytes.
    """
    character = "\u00cb"        # 'Ë' - a genuine, valid UTF-8 character
    carried = "\udccb"          # the carrier escape standing for the byte 0xCB
    results = {}
    for label, name_text in (("character", character), ("carrier", carried)):
        path = os.path.join(work, "alias-%s.json" % label)
        out = os.path.join(work, "alias-%s.h3m" % label)
        document = json.loads(
            open(os.path.join(work, "gbk-name.json"), "rb").read().decode("utf-8"))
        document["basic_info"]["name"] = name_text
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(document, fp, ensure_ascii=True)
        run(binary, path, out)
        results[label] = read_name(payload_of(out))
    ok = True
    if results["character"] != character.encode("utf-8"):
        print("FAIL  a genuine U+00CB produced %s, expected c3 8b"
              % results["character"].hex(" "))
        ok = False
    if results["carrier"] != b"\xcb":
        print("FAIL  the carrier \\udccb produced %s, expected cb"
              % results["carrier"].hex(" "))
        ok = False
    if ok:
        print("ok    the escape namespace does not alias genuine characters "
              "(U+00CB -> %s, \\udccb -> %s)"
              % (results["character"].hex(" "), results["carrier"].hex(" ")))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--h3mtxt", default=os.environ.get("H3MTXT", DEFAULT_BINARY))
    ap.add_argument("--fixture", default=DEFAULT_FIXTURE,
                    help="an existing .h3m (default: doc/tutorial/test_map.h3m); "
                         "the GBK case is produced by splicing its name field")
    args = ap.parse_args(argv)

    binary = os.path.abspath(args.h3mtxt)
    fixture = os.path.abspath(args.fixture)
    if not os.path.exists(binary):
        print("SKIP  no h3mtxt binary at %s (build it, or pass --h3mtxt)" % binary)
        return 2
    if not os.path.exists(fixture):
        print("SKIP  no fixture map at %s (pass --fixture)" % fixture)
        return 2

    work = tempfile.mkdtemp(prefix="byte-carrier-")
    failures = 0
    try:
        base = payload_of(fixture)
        base_name = read_name(base)
        print("fixture   %s (%d bytes payload), name %d bytes: %s"
              % (os.path.basename(fixture), len(base), len(base_name),
                 base_name.hex(" ")))

        # ---- 1. NON-ASCII POSITIVE -------------------------------------
        # Put the GBK bytes into the name field by BYTE SPLICE (that is what a
        # code page is: bytes), then make h3mtxt carry them through JSON.
        gbk_map = os.path.join(work, "gbk-name.h3m")
        with gzip.open(gbk_map, "wb") as gz:
            gz.write(splice_name(base, GBK_NAME_BYTES))
        gbk_json = os.path.join(work, "gbk-name.json")
        run(binary, gbk_map, gbk_json, [NO_COMMENTS])

        raw_json = open(gbk_json, "rb").read()
        try:
            raw_json.decode("utf-8")
            print("ok    the JSON is valid UTF-8")
        except UnicodeDecodeError as exc:
            failures += fail("the JSON is not valid UTF-8: %s" % exc)
        try:
            document = json.loads(raw_json.decode("utf-8"))
            print("ok    strict json.load accepted the document")
        except Exception as exc:                       # noqa: BLE001 - reported
            failures += fail("strict json.load rejected the document: %s" % exc)
            document = None

        if document is not None:
            carried = document["basic_info"]["name"]
            carried_bytes = carrier_to_bytes(carried)
            if carried_bytes == GBK_NAME_BYTES:
                print("ok    carrier decodes back to the GBK bytes: %s"
                      % carried_bytes.hex(" "))
            else:
                failures += fail("carrier gave %s, expected %s"
                                 % (carried_bytes.hex(" "), GBK_NAME_BYTES.hex(" ")))
            # The escape namespace must not ALIAS a genuine character: the byte
            # 0xCB is carried as \udccb, which is a different thing from the
            # character U+00CB ('Ë', two UTF-8 bytes C3 8B). A design that used
            # \u00NN for carrier bytes would silently rewrite every legitimately
            # authored Latin-1 character; this check pins that it cannot.
            if genuine_char_is_not_aliased(binary, base, work, failures):
                failures += 0
            else:
                failures += 1

        # JSON -> .h3m must reproduce the bytes exactly.
        gbk_back = os.path.join(work, "gbk-back.h3m")
        run(binary, gbk_json, gbk_back)
        back_payload = payload_of(gbk_back)
        back_name = read_name(back_payload)
        if back_name == GBK_NAME_BYTES:
            print("ok    round trip preserved the name bytes: %s" % back_name.hex(" "))
        else:
            failures += fail("round trip changed the name: got %s, expected %s"
                             % (back_name.hex(" "), GBK_NAME_BYTES.hex(" ")))
        if back_payload == splice_name(base, GBK_NAME_BYTES):
            print("ok    the whole payload is byte-identical to the spliced input")
        else:
            failures += fail("the payload changed outside the name field")

        # ---- 2. ASCII NEGATIVE CONTROL ---------------------------------
        ascii_json = os.path.join(work, "ascii.json")
        ascii_back = os.path.join(work, "ascii-back.h3m")
        run(binary, fixture, ascii_json, [NO_COMMENTS])
        run(binary, ascii_json, ascii_back)
        if payload_of(ascii_back) == base:
            print("ok    ASCII control: the map round-trips byte-identically "
                  "(%d bytes)" % len(base))
        else:
            failures += fail("ASCII control: the payload changed")

        # ---- 3. REFUSAL, NOT SILENT CORRUPTION -------------------------
        # A document whose string carries a byte that is neither valid UTF-8 nor
        # a carrier escape must be REFUSED with its offset and hex value. This
        # is the guard against errors='replace' creeping back in.
        bad_json = os.path.join(work, "bad.json")
        text = raw_json.decode("utf-8")
        # Replace the escaped carrier for 0xd3 with a raw invalid byte.
        broken = text.replace("\\udcd3", "\\udcd3").encode("utf-8")
        broken = broken.replace(GBK_NAME_BYTES[:1], b"")
        with open(bad_json, "wb") as fp:
            fp.write(broken.replace(b'"name": ""', b'"name": "\xca"', 1))
        proc = subprocess.run([binary, bad_json, os.path.join(work, "bad.h3m")],
                              capture_output=True, text=True)
        if proc.returncode != 0 and "not valid UTF-8" in (proc.stdout + proc.stderr):
            print("ok    a raw non-UTF-8 byte in the JSON is refused, naming the "
                  "offset: %s" % (proc.stderr.strip().splitlines() or ["<empty>"])[-1])
        else:
            failures += fail("a raw non-UTF-8 byte in the JSON was NOT refused "
                             "(rc=%d): %s" % (proc.returncode, proc.stderr.strip()))

        # ---- 4. BOUNDARY TABLE -----------------------------------------
        if document is not None:
            if not boundary_table_holds(binary, document, work, failures):
                failures += 1

    finally:
        shutil.rmtree(work, ignore_errors=True)

    if failures:
        print("\n%d check(s) FAILED" % failures)
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
