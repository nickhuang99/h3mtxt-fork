#!/usr/bin/env bash
# native_roundtrip.sh -- prove the natively built h3mtxt is byte-transparent.
#
# For every map given on the command line: .h3m -> JSON -> .h3m, then compare
# the DECOMPRESSED payloads.  Container comparison is meaningless: h3mtxt writes
# .h3m as a gzip member, while a map shipped in a game Maps/ directory may be
# stored uncompressed.  The map payload is what has to match.
#
#   ./tests/native_roundtrip.sh MAP.h3m [MAP.h3m ...]
#
# Exit 0 = every map round-tripped byte-identically; 1 = at least one did not.

set -u

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
bin=${H3MTXT:-$root/build-native/src/h3mtxt/h3mtxt}
work=${TMPDIR:-/tmp}/h3mtxt-rt-$$

if [ ! -x "$bin" ]; then
    echo "no h3mtxt binary at $bin -- build it first:" >&2
    echo "  cmake -S $root -B $root/build-native -DCMAKE_CXX_COMPILER=g++-13" >&2
    echo "  cmake --build $root/build-native -j8" >&2
    exit 1
fi

mkdir -p "$work"
trap 'rm -rf "$work"' EXIT

fail=0
n=0
for src in "$@"; do
    n=$((n + 1))
    base=$(basename "$src")
    json=$work/$n.json
    back=$work/$n.h3m
    if ! "$bin" "$src" "$json"; then
        echo "FAIL  $base: h3mtxt could not read it"
        fail=1
        continue
    fi
    if ! "$bin" "$json" "$back"; then
        echo "FAIL  $base: h3mtxt could not write it back"
        fail=1
        continue
    fi

    # Decompress whichever side is a gzip member; compare payload bytes.
    for pair in "orig:$src" "back:$back"; do
        tag=${pair%%:*}
        path=${pair#*:}
        if [ "$(head -c2 "$path" | od -An -tx1 | tr -d ' \n')" = "1f8b" ]; then
            gzip -dc "$path" > "$work/$tag.bin"
        else
            cp "$path" "$work/$tag.bin"
        fi
    done

    a=$(stat -c%s "$work/orig.bin")
    b=$(stat -c%s "$work/back.bin")
    if cmp -s "$work/orig.bin" "$work/back.bin"; then
        echo "OK    $base: payload $a B, byte-identical after round trip"
    else
        echo "FAIL  $base: payload $a B -> $b B, differs at:"
        cmp -l "$work/orig.bin" "$work/back.bin" 2>&1 | head -5
        fail=1
    fi
    rm -f "$work/orig.bin" "$work/back.bin" "$json" "$back"
done

echo "----"
if [ "$fail" -eq 0 ]; then
    echo "$n/$n map(s) round-tripped byte-identically"
else
    echo "at least one map did NOT round-trip identically"
fi
exit "$fail"
