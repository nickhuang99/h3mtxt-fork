#!/usr/bin/env python3
"""Recompute, from raw bytes alone, the offsets quoted in the RoE probe report.

No field specification is consulted: the layout parsed here is the one that is
literally implemented by H3MReader::readMapBasicInfo / readPlayerSpecs in this
checkout.  The script shows:

  * basic_info consumes 148 bytes and ends at offset 148;
  * the 24 bytes at offset 148 (start of player 0);
  * where 0x00212041 (2171137) comes from: it is the 4-byte string length the
    AB/SoD player-spec layout reads at player0 offset +6, i.e. a misaligned
    read caused by RoE's different player-spec layout.

Usage: python3 payload-math.py <path-to-h3m>
"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path


def u8(b: bytes, i: int) -> int:
    return b[i]


def u32(b: bytes, i: int) -> int:
    return struct.unpack_from("<I", b, i)[0]


def string32(b: bytes, i: int) -> tuple[str, int]:
    n = u32(b, i)
    i += 4
    return b[i:i + n].decode("latin1"), i + n


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: payload-math.py <path-to-h3m>")
    raw = Path(sys.argv[1]).read_bytes()
    payload = zlib.decompress(raw, 31) if raw[:2] == b"\x1f\x8b" else raw
    print(f"file_size={len(raw)} payload_size={len(payload)}")

    i = 0
    fmt = u32(payload, i)
    i += 4
    playable = u8(payload, i)
    i += 1
    map_size = u32(payload, i)
    i += 4
    two_levels = u8(payload, i)
    i += 1
    name, i = string32(payload, i)
    desc, i = string32(payload, i)
    difficulty = u8(payload, i)
    max_hero_level = u8(payload, i + 1)
    i += 2

    print(f"format=0x{fmt:02x} playable={playable} size={map_size} two_levels={two_levels}")
    print(f"name={name!r} desc_len={len(desc)} difficulty={difficulty} max_hero_level={max_hero_level}")
    print(f"basic_info 结束于 offset {i}  (format4+playable1+size4+twolvl1+"
          f"name4+{len(name)}+desc4+{len(desc)}+diff1+mhl1 = "
          f"{4+1+4+1+4+len(name)+4+len(desc)+1+1})")

    p0 = i
    print(f"player0 起始字节 (offset {p0}):", payload[p0:p0 + 24].hex(" "))

    # Reproduce the AB/SoD readPlayerSpecs layout (map_format != ShadowOfDeath
    # => no has_customized_alignments byte):
    #   can_be_human(1) can_be_computer(1) behavior(1)
    #   allowed_alignments bitset<2> (2) allow_random_alignment(1)
    #   has_main_town(1) ...
    j = p0
    human, computer, behavior = u8(payload, j), u8(payload, j + 1), u8(payload, j + 2)
    j += 3
    alignments = payload[j:j + 2]
    j += 2
    allow_random = u8(payload, j)
    j += 1
    has_main_town = u8(payload, j)
    j += 1
    print(f"player0: human={human} computer={computer} behavior=0x{behavior:02x} "
          f"alignments={alignments.hex(' ')} allow_random={allow_random} "
          f"has_main_town={has_main_town}")
    if has_main_town:
        # readMainTown: generate_hero(1) town_type(1) coordinates x,y,z(1 each)
        gen, town_type, x, y, z = (u8(payload, j + k) for k in range(5))
        j += 5
        print(f"  main_town: generate_hero={gen} town_type=0x{town_type:02x} coords=({x},{y},{z})")
    has_random_heroes = u8(payload, j)
    j += 1
    print(f"  has_random_heroes={has_random_heroes}")
    # readStartingHero: type(1); if != 0xFF -> portrait(1) + string32 name
    hero_type = u8(payload, j)
    j += 1
    if hero_type != 0xFF:
        portrait = u8(payload, j)
        j += 1
        length_field = u32(payload, j)
        j += 4
        print(f"  starting_hero: type=0x{hero_type:02x} portrait=0x{portrait:02x} "
              f"name_len={length_field} (0x{length_field:08x}) "
              f"name_prefix={payload[j:j + 24]!r}")
        if length_field == 2171137:
            print(f"  ==> requested=2171137=0x{length_field:08x} 复算成功："
                  "该 4 字节长度字段正是错位后读到的值")
            print("  NOTE: 2171137 = 0x00212101; 原始 briefing 写的 0x00212041 "
                  "(=2170945) 是十六进制笔误，十进制值 2171137 本身是对的")
    nph = u8(payload, j) if j < len(payload) else None
    print(f"  num_nonspecific_placeholder_heroes byte @offset {j} = {nph}")


if __name__ == "__main__":
    main()
