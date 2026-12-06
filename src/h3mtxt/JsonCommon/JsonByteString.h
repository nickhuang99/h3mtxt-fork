#pragma once

// Byte-transparent carrier for H3M / H3C string fields.
//
// WHY THIS FILE EXISTS
// --------------------
// A string field of a .h3m / .h3c map is a BYTE-TRANSPARENT slot: H3ReaderBase's
// readString16()/readString32() read a length prefix and then exactly that many
// raw bytes, and H3WriterBase's writeString16()/writeString32() write a length
// prefix and the bytes back. No codecvt / codepage / iconv anywhere: whatever
// bytes the map holds are the bytes that leave the reader, and vice versa.
//
// Those bytes are normally text in a SINGLE-BYTE ANSI code page (GBK/cp936,
// CP1251, CP1250, CP1252, ...). A JSON document, however, must be valid UTF-8.
// Writing such bytes raw into the JSON text produces a document that is NOT
// valid UTF-8: `python3 -c "import json; json.load(open(p))"` raises
// UnicodeDecodeError, so every consumer of h3mtxt's JSON on a pre-existing map
// was broken at the parser, before it could look at a single field.
//
// THE CARRIER
// -----------
// One rule, applied by BOTH sides (writer and reader), so the round trip is
// byte-for-byte:
//
//   a byte 0xNN >= 0x80 that cannot take part in a valid UTF-8 sequence
//     ->  the JSON escape  \udcNN   (a LONE LOW SURROGATE, U+DC00 | 0xNN)
//
//   bytes 0x00..0x1F that have no short JSON escape
//     ->  the JSON escape  \u00NN
//
//   everything else (valid UTF-8, and the short escapes \" \\ \/ \b \f \n \r \t)
//     ->  written / read VERBATIM
//
// Why a lone low surrogate and not \u00NN for the high bytes: a UTF-8 sequence
// encoding U+D800..U+DFFF is itself invalid, so the pass-through namespace can
// never contain one — the escape namespace and the verbatim namespace are
// DISJOINT, and the mapping is injective. \u00NN would alias the genuine
// characters U+0080..U+00FF and silently rewrite them.
//
// The U+DC80..U+DCFF convention is exactly Python's 'surrogateescape', so a
// python consumer gets the original bytes back with
// `s.encode('utf-8', 'surrogateescape')` and produces them with
// `b.decode('utf-8', 'surrogateescape')`.
//
// What this is NOT: no code page is guessed, nothing is ever dropped or
// replaced, and an input byte that cannot be represented is an ERROR that names
// its offset and its hex value (decodeFromJson throws). The choice of code page
// — which Unicode character a given byte means — belongs to the CALLER (e.g.
// tools/edit_map.py --codepage), never to this file.

#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <string_view>

namespace JsonByteString_NS
{
  inline char hexDigit(unsigned nibble) noexcept
  {
    static constexpr char kHex[] = "0123456789ABCDEF";
    return kHex[nibble & 0x0F];
  }

  // Length of the complete, well-formed UTF-8 sequence that starts at
  // s[index], or 0 when no such sequence starts there. Overlong forms,
  // surrogates and code points above U+10FFFF are rejected — they are exactly
  // the shapes that would collide with the escape namespace below.
  inline std::size_t utf8SequenceLength(std::string_view s, std::size_t index) noexcept
  {
    if (index >= s.size())
    {
      return 0;
    }
    const auto byte_at = [&s](std::size_t i) -> unsigned
    {
      return static_cast<unsigned char>(s[i]);
    };
    const unsigned first = byte_at(index);
    if (first < 0x80)
    {
      return 1;
    }
    std::size_t continuation_count = 0;
    std::uint32_t code_point = 0;
    std::uint32_t code_point_min = 0;
    if ((first & 0xE0) == 0xC0)
    {
      continuation_count = 1;
      code_point = first & 0x1F;
      code_point_min = 0x80;
    }
    else if ((first & 0xF0) == 0xE0)
    {
      continuation_count = 2;
      code_point = first & 0x0F;
      code_point_min = 0x800;
    }
    else if ((first & 0xF8) == 0xF0)
    {
      continuation_count = 3;
      code_point = first & 0x07;
      code_point_min = 0x10000;
    }
    else
    {
      return 0;
    }
    if (index + continuation_count >= s.size())
    {
      return 0;
    }
    for (std::size_t k = 1; k <= continuation_count; ++k)
    {
      const unsigned next = byte_at(index + k);
      if ((next & 0xC0) != 0x80)
      {
        return 0;
      }
      code_point = (code_point << 6) | (next & 0x3F);
    }
    if (code_point < code_point_min || code_point > 0x10FFFF)
    {
      return 0;
    }
    if (code_point >= 0xD800 && code_point <= 0xDFFF)
    {
      return 0;
    }
    return continuation_count + 1;
  }

  // Appends the escape spelling (WITHOUT the leading backslash) that carries
  // raw byte `value` (>= 0x80) into a JSON string literal, e.g. 0xCA -> "udcCA".
  inline void appendByteEscape(unsigned char value, std::string& out)
  {
    out += 'u';
    out += 'd';
    out += 'c';
    out += hexDigit(value >> 4);
    out += hexDigit(value);
  }

  // Inverse of the writer's rule, applied to the byte string jsoncpp produced
  // for a JSON string literal:
  //   * a well-formed UTF-8 sequence passes through untouched (this keeps
  //     genuinely UTF-8-authored documents working);
  //   * the three-byte encoding of U+DC80..U+DCFF (ED B2 80 .. ED B3 BF) is a
  //     carrier escape and becomes the single byte 0x80..0xFF it stands for;
  //   * anything else is INVALID UTF-8 in a JSON document, and is refused with
  //     the offset and the hex value — never dropped, never replaced, never
  //     re-interpreted under a guessed code page.
  inline std::string decodeFromJson(std::string_view value)
  {
    std::string result;
    result.reserve(value.size());
    std::size_t index = 0;
    while (index < value.size())
    {
      const auto byte_at = [&value](std::size_t i) -> unsigned
      {
        return static_cast<unsigned char>(value[i]);
      };
      const unsigned first = byte_at(index);
      // Carrier escape: the (invalid as UTF-8) encoding of a lone low surrogate.
      if (first == 0xED && index + 2 < value.size() && (byte_at(index + 1) == 0xB2 || byte_at(index + 1) == 0xB3) &&
          (byte_at(index + 2) & 0xC0) == 0x80)
      {
        const unsigned high = (byte_at(index + 1) == 0xB2) ? 0x80 : 0xC0;
        result += static_cast<char>(high | (byte_at(index + 2) & 0x3F));
        index += 3;
        continue;
      }
      const std::size_t length = utf8SequenceLength(value, index);
      if (length == 0)
      {
        std::string message = "JSON string is not valid UTF-8 at byte offset " + std::to_string(index) + " (0x";
        message += hexDigit(first >> 4);
        message += hexDigit(first);
        message += "); expected a UTF-8 sequence or the carrier escape \\udc";
        message += hexDigit(first >> 4);
        message += hexDigit(first);
        throw std::runtime_error(message);
      }
      result.append(value.data() + index, length);
      index += length;
    }
    return result;
  }
}
