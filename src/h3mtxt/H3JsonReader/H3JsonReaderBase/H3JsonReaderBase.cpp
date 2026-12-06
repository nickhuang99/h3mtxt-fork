#include <h3mtxt/H3JsonReader/H3JsonReaderBase/H3JsonReaderBase.h>

#include <h3mtxt/JsonCommon/JsonByteString.h>

#include <json/json.h>

#include <stdexcept>

namespace h3json
{
  namespace Detail_NS
  {
    void checkArraySize(const Json::Value& value, std::size_t n)
    {
      if (!value.isArray())
      {
        throw std::runtime_error("readH3mJson(): expected array, got " + value.toStyledString());
      }
      if (value.size() != n)
      {
        throw std::runtime_error("readH3mJson(): expected array of " + std::to_string(n) +
                                 " elements, got an array of " + std::to_string(value.size()) + " elements");
      }
    }

    void readEnumBitmaskImpl(const Json::Value& value,
                             std::span<std::uint8_t> bitset_bytes,
                             const std::string_view* field_names)
    {
      for (std::size_t byte_idx = 0; byte_idx < bitset_bytes.size(); ++byte_idx)
      {
        std::uint8_t byte {};
        for (std::uint8_t bit_index_in_byte = 0; bit_index_in_byte < 8; ++bit_index_in_byte)
        {
          const std::size_t bit_idx = byte_idx * 8 + bit_index_in_byte;
          const bool bit = readField<bool>(value, field_names[bit_idx]);
          h3m::Detail_NS::setBit(byte, bit_index_in_byte, bit);
        }
        bitset_bytes[byte_idx] = byte;
      }
    }
  }

  const Json::Value& getJsonField(const Json::Value& value, std::string_view field_name)
  {
    return value[field_name];
  }

  const Json::Value& JsonReader2Base::getField(std::string_view field_name) const
  {
    return getJsonField(value_, field_name);
  }

  // NOTE: these two are whole-class specializations, so their members are ordinary
  // (non-template) member functions -- the `template<>` prefix the upstream code used is
  // only valid when JsonReader2<bool> is merely an explicit member specialization.
  bool JsonReader2<bool>::operator()() const
  {
    if (!value().isBool())
    {
      throw std::runtime_error("JsonReader: expected bool, got " + value().toStyledString());
    }
    return value().asBool();
  }

  std::string JsonReader2<std::string>::operator()() const
  {
    if (!value().isString())
    {
      throw std::runtime_error("JsonReader: expected std::string, got " + value().toStyledString());
    }
    // The JSON text carries H3M string fields through the byte-transparent
    // carrier defined in h3mtxt/JsonCommon/JsonByteString.h: a lone low
    // surrogate \udcNN stands for the raw byte 0xNN, and every other byte is
    // the byte itself. Decoding here (rather than keeping jsoncpp's UTF-8) is
    // what makes the JSON <-> .h3m round trip byte-for-byte; a byte that
    // cannot be represented is an error naming its offset and hex value.
    return JsonByteString_NS::decodeFromJson(value().asString());
  }
}
