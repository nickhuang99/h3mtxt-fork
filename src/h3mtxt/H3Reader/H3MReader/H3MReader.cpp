#include <h3mtxt/H3Reader/H3MReader/H3MReader.h>

#include <stdexcept>

namespace h3m
{
  H3MReader::H3MReader(std::istream& stream, MapFormat map_format):
    H3ReaderBase{ stream },
    map_format_{ map_format }
  {
    // [roe-patch 1/4] allow Restoration of Erathia (0x0E) maps.
    if (map_format != MapFormat::RestorationOfErathia &&
        map_format != MapFormat::ArmageddonsBlade &&
        map_format != MapFormat::ShadowOfDeath)
    {
      throw std::invalid_argument("H3MReader: invalid MapFormat");
    }
  }

  ArtifactType H3MReader::readArtifactId() const
  {
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      const std::uint8_t raw = readInt<std::uint8_t>();
      // [roe-patch] VCMI readArtifact(): 0xff is the "no artifact" marker in RoE.
      return (raw == 0xff) ? ArtifactType::None : static_cast<ArtifactType>(raw);
    }
    return static_cast<ArtifactType>(readInt<std::int16_t>());
  }
}
