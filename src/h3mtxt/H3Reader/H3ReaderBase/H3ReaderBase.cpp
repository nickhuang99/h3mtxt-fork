#include <h3mtxt/H3Reader/H3ReaderBase/H3ReaderBase.h>

#include <istream>
#include <sstream>
#include <stdexcept>

namespace h3m
{
  std::byte H3ReaderBase::readByte() const
  {
    using Traits = std::istream::traits_type;
    if (!stream_)
    {
      throw std::logic_error("Error in the input stream.");
    }
    const Traits::int_type character = stream_.get();
    if (character == Traits::eof())
    {
      throw std::runtime_error("Unexpected end of stream at offset " + std::to_string(bytes_read_) + ".");
    }
    ++bytes_read_;
    return static_cast<std::byte>(character);
  }

  void H3ReaderBase::readBytes(std::span<std::byte> data) const
  {
    const std::streamsize before = bytes_read_;
    if (!stream_ || !stream_.read(reinterpret_cast<char*>(data.data()), data.size()))
    {
      // [roe-patch debug] report the offset so a format divergence is locatable.
      std::ostringstream oss;
      oss << "Failed to read an array of bytes at offset " << bytes_read_
          << " (requested " << data.size() << " bytes).";
      throw std::runtime_error(oss.str());
    }
    bytes_read_ = static_cast<std::uintmax_t>(before) + static_cast<std::uintmax_t>(data.size());
  }

  H3ReaderBase::WidestUInt H3ReaderBase::readUintImpl(std::size_t width) const
  {
    std::array<std::byte, sizeof(WidestUInt)> buffer {};
    // FYI: it is guaranteed that width <= sizeof(WidestUInt). This function is private,
    // and the check has already been performed in readInt<T>().
    const std::span<std::byte> data(buffer.data(), width);
    readBytes(data);

    WidestUInt result = 0;
    WidestUInt shift = 0;
    for (std::byte byte : data)
    {
      result |= (static_cast<WidestUInt>(byte) << shift);
      shift += 8;
    }
    return result;
  }

  std::string H3ReaderBase::readString16() const
  {
    const std::size_t length = readInt<std::uint16_t>();
    std::string result;
    result.resize(length);
    readBytes(std::as_writable_bytes(std::span{ result }));
    return result;
  }

  std::string H3ReaderBase::readString32() const
  {
    const std::size_t length = readInt<std::uint32_t>();
    std::string result;
    result.resize(length);
    readBytes(std::as_writable_bytes(std::span{ result }));
    return result;
  }
}
