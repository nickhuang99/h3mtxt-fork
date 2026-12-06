#!/usr/bin/env python3
"""Apply the RoE probe patches to a COPY of the h3mtxt source tree.

This script never touches the shared checkout.  It is meant to be run against
the throw-away copy created by scripts/run-probe.sh in the session directory.

Probe A: open the format whitelist in H3MReader.cpp and H3MWriter.cpp for
         RestorationOfErathia (0x0E), and change nothing else.
Probe B: count bytes consumed by H3ReaderBase::readBytes/readByte; on a failed
         readBytes, print bytes_read_so_far, requested and gcount to stderr.

Exit status is non-zero if any expected anchor is missing or ambiguous, so a
silently mis-applied probe can never masquerade as a measurement.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")


def replace_once(rel: str, old: str, new: str) -> None:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"[apply-probes] {rel}: expected 1 anchor, found {count}\n---\n{old}\n---")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"[apply-probes] patched {rel}")


READER_WHITELIST_OLD = """    if (map_format != MapFormat::ArmageddonsBlade &&
        map_format != MapFormat::ShadowOfDeath)"""
READER_WHITELIST_NEW = """    if (map_format != MapFormat::RestorationOfErathia &&
        map_format != MapFormat::ArmageddonsBlade &&
        map_format != MapFormat::ShadowOfDeath)"""

WRITER_WHITELIST_OLD = """    if (map_format != MapFormat::ArmageddonsBlade &&
        map_format != MapFormat::ShadowOfDeath)"""
WRITER_WHITELIST_NEW = """    if (map_format != MapFormat::RestorationOfErathia &&
        map_format != MapFormat::ArmageddonsBlade &&
        map_format != MapFormat::ShadowOfDeath)"""

# Probe B state: add after the <stdexcept> include in H3ReaderBase.cpp.
BASE_INCLUDES_OLD = """#include <istream>
#include <stdexcept>"""
BASE_INCLUDES_NEW = """#include <cstdio>
#include <istream>
#include <stdexcept>

namespace
{
  // RoE probe: bytes consumed by H3ReaderBase before a failed readBytes.
  // Two counters are kept so the report can state which one it quotes:
  //   g_bytes_read_so_far  = readByte() singles + readBytes() bulk  (total)
  //   g_bytes_via_readbytes = readBytes() bulk only
  // std::size_t is used so the counter cannot wrap on a malformed length field.
  std::size_t g_bytes_read_so_far = 0;
  std::size_t g_bytes_via_readbytes = 0;
}"""

READBYTE_OLD = """    return static_cast<std::byte>(character);
  }

  void H3ReaderBase::readBytes(std::span<std::byte> data) const
  {
    if (!stream_ || !stream_.read(reinterpret_cast<char*>(data.data()), data.size()))
    {
      throw std::runtime_error("Failed to read an array of bytes.");
    }
  }"""

READBYTE_NEW = """    ++g_bytes_read_so_far;
    return static_cast<std::byte>(character);
  }

  void H3ReaderBase::readBytes(std::span<std::byte> data) const
  {
    const std::size_t requested = data.size();
    const bool ok = stream_ && static_cast<bool>(
      stream_.read(reinterpret_cast<char*>(data.data()), requested));
    if (!ok)
    {
      const std::streamsize gcount = stream_ ? stream_.gcount() : 0;
      std::fprintf(stderr,
        "[PROBE] readBytes failed: bytes_read_so_far=%zu via_readbytes=%zu requested=%zu gcount=%ld\\n",
        g_bytes_read_so_far, g_bytes_via_readbytes, requested, static_cast<long>(gcount));
      throw std::runtime_error("Failed to read an array of bytes.");
    }
    g_bytes_read_so_far += requested;
    g_bytes_via_readbytes += requested;
  }"""


def main() -> None:
    replace_once("src/h3mtxt/H3Reader/H3MReader/H3MReader.cpp",
                 READER_WHITELIST_OLD, READER_WHITELIST_NEW)
    replace_once("src/h3mtxt/H3Writer/H3MWriter/H3MWriter.cpp",
                 WRITER_WHITELIST_OLD, WRITER_WHITELIST_NEW)
    replace_once("src/h3mtxt/H3Reader/H3ReaderBase/H3ReaderBase.cpp",
                 BASE_INCLUDES_OLD, BASE_INCLUDES_NEW)
    replace_once("src/h3mtxt/H3Reader/H3ReaderBase/H3ReaderBase.cpp",
                 READBYTE_OLD, READBYTE_NEW)
    print("[apply-probes] all 4 anchors patched")


if __name__ == "__main__":
    main()
