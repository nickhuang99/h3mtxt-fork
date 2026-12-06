#include <h3mtxt/Medea/JsonWriterImpl.h>
#include <h3mtxt/Medea/ArrayElementsWriter.h>
#include <h3mtxt/Medea/FieldsWriter.h>
#include <h3mtxt/JsonCommon/JsonByteString.h>

#include <algorithm>
#include <iterator>
#include <ostream>
#include <ranges>

// Process-wide switch for the `// ...` comments (see setCommentsEnabled in the
// header). A file-scope flag rather than a member: the writer object is built
// per document, while the choice is a whole-run decision made by main().
static bool g_comments_enabled = true;

namespace Medea_NS::Detail_NS
{
  namespace
  {
    constexpr std::string_view getEscapeSequence(char c) noexcept
    {
      switch (c)
      {
      case '"':
        return "\\\"";
      case '\\':
        return "\\\\";
      case '/':
        return "\\/";
      case '\b':
        return "\\b";
      case '\f':
        return "\\f";
      case '\n':
        return "\\n";
      case '\r':
        return "\\r";
      case '\t':
        return "\\t";
      default:
        return {};
      }
    }
  }

  void JsonWriterImpl::beforeWriteElementOrField()
  {
    const bool needs_newline = !is_single_line_ || !comment_.empty();
    if (has_members_in_scope_)
    {
      stream_.put(',');
      // Append a space if the next element will be written on the same line.
      if (!needs_newline)
      {
        stream_.put(' ');
      }
    }
    flushComments();
    // Write a newline character and indent, if needed.
    if (needs_newline)
    {
      writeNewline();
    }
  }

  void JsonWriterImpl::writeBool(bool value)
  {
    static constexpr std::string_view kFalseStr = "false";
    static constexpr std::string_view kTrueStr = "true";

    const std::string_view str = value ? kTrueStr : kFalseStr;
    stream_.write(str.data(), str.size());
    has_members_in_scope_ = true;
  }

  void JsonWriterImpl::writeInt(std::intmax_t value)
  {
    std::string int_str = std::to_string(value);
    stream_.write(int_str.data(), int_str.size());
    has_members_in_scope_ = true;
  }

  void JsonWriterImpl::writeUInt(std::uintmax_t value)
  {
    std::string int_str = std::to_string(value);
    stream_.write(int_str.data(), int_str.size());
    has_members_in_scope_ = true;
  }

  void JsonWriterImpl::writeString(std::string_view value)
  {
    stream_.put('"');
    // Byte-transparent carrier (see h3mtxt/JsonCommon/JsonByteString.h): the
    // document must be valid UTF-8 even when the raw bytes behind it are text
    // in a single-byte ANSI code page. Every byte that cannot take part in a
    // valid UTF-8 sequence is written as the lone-low-surrogate escape
    // \udcNN, which the reader maps back to exactly that byte; control bytes
    // without a short escape are written as \u00NN. Nothing is ever dropped
    // or replaced, and the round trip is byte-for-byte.
    std::size_t index = 0;
    const std::size_t size = value.size();
    while (index < size)
    {
      const unsigned char byte = static_cast<unsigned char>(value[index]);
      if (byte < 0x80)
      {
        const std::string_view escape_seq = getEscapeSequence(static_cast<char>(byte));
        if (!escape_seq.empty())
        {
          stream_.write(escape_seq.data(), escape_seq.size());
        }
        else if (byte < 0x20)
        {
          std::string control_escape = "\\u00";
          control_escape += JsonByteString_NS::hexDigit(byte >> 4);
          control_escape += JsonByteString_NS::hexDigit(byte);
          stream_.write(control_escape.data(), control_escape.size());
        }
        else
        {
          stream_.put(static_cast<char>(byte));
        }
        ++index;
        continue;
      }
      const std::size_t sequence_length = JsonByteString_NS::utf8SequenceLength(value, index);
      if (sequence_length == 0)
      {
        std::string byte_escape(1, '\\');
        JsonByteString_NS::appendByteEscape(byte, byte_escape);
        stream_.write(byte_escape.data(), byte_escape.size());
        ++index;
        continue;
      }
      stream_.write(value.data() + index, sequence_length);
      index += sequence_length;
    }
    stream_.put('"');
    has_members_in_scope_ = true;
  }

  void JsonWriterImpl::writeNull()
  {
    static constexpr std::string_view kNullStr = "null";
    stream_.write(kNullStr.data(), kNullStr.size());
    has_members_in_scope_ = true;
  }

  void JsonWriterImpl::writeNewline()
  {
    stream_.put('\n');
    std::fill_n(std::ostream_iterator<char>(stream_), indent_, ' ');
  }

  void JsonWriterImpl::beginAggregate(char bracket)
  {
    stream_.put(bracket);
    indent_ += 2;
    has_members_in_scope_ = false;
  }

  void JsonWriterImpl::endAggregate(char bracket)
  {
    const bool has_unflushed_comments = !comment_.empty();
    flushComments();
    // Sanity check.
    if (indent_ >= 2)
    {
      indent_ -= 2;
    }
    if (has_unflushed_comments || ((!is_single_line_) && has_members_in_scope_))
    {
      writeNewline();
    }
    stream_.put(bracket);
    // We've just finished writing an object/array, so the outer aggregate (whether it's an object or an array)
    // has at least 1 element.
    has_members_in_scope_ = true;
  }

  void JsonWriterImpl::writeFieldName(std::string_view field_name)
  {
    constexpr std::string_view kSeparator = ": ";
    beforeWriteElementOrField();
    writeString(field_name);
    stream_.write(kSeparator.data(), kSeparator.size());
  }

  void JsonWriterImpl::writeComment(std::string_view comment, bool newline)
  {
    if (!g_comments_enabled || comment.empty())
    {
      return;
    }
    if (!comment_.empty())
    {
      comment_.push_back('\n');
    }
    else
    {
      is_inline_comment_ = !newline;
    }
    comment_.append(comment);
  }

  void JsonWriterImpl::flushComments()
  {
    constexpr std::string_view kCommentPrefix = "//";

    if (comment_.empty())
    {
      return;
    }
    // Append a space unless no field has been written for this object yet.
    if (is_inline_comment_ && has_members_in_scope_)
    {
      stream_.put(' ');
    }
    bool needs_newline = !is_inline_comment_;

    for (auto part : std::views::split(comment_, '\n'))
    {
      const std::string_view part_str(part.begin(), part.end());
      if (needs_newline)
      {
        writeNewline();
      }
      stream_.write(kCommentPrefix.data(), kCommentPrefix.size());
      if (!part_str.empty())
      {
        stream_.put(' ');
        stream_.write(part_str.data(), part_str.size());
      }
      needs_newline = true;
    }
    // Clean-up.
    comment_.clear();
    is_inline_comment_ = false;
  }

  void JsonWriterImpl::writeArray(ArrayWriterPtr array_writer, const void* value, bool single_line)
  {
    const bool was_single_line = is_single_line_;
    is_single_line_ = is_single_line_ || single_line;
    beginAggregate('[');
    array_writer(ArrayElementsWriter{ *this }, value);
    endAggregate(']');
    is_single_line_ = was_single_line;
  }

  void JsonWriterImpl::writeObject(ObjectWriterPtr object_writer, const void* value, bool single_line)
  {
    const bool was_single_line = is_single_line_;
    is_single_line_ = is_single_line_ || single_line;
    beginAggregate('{');
    {
      FieldsWriter fields_writer{ *this };
      object_writer(fields_writer, value);
    }
    endAggregate('}');
    is_single_line_ = was_single_line;
  }

}

namespace Medea_NS
{
  void setCommentsEnabled(bool enabled) noexcept
  {
    g_comments_enabled = enabled;
  }

  bool commentsEnabled() noexcept
  {
    return g_comments_enabled;
  }
}
