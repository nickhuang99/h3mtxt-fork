#include <h3mtxt/H3Writer/H3MWriter/H3MWriter.h>

#include <h3mtxt/Map/Army.h>
#include <h3mtxt/Map/Coordinates.h>
#include <h3mtxt/Map/HeroArtifacts.h>
#include <h3mtxt/Map/SecondarySkill.h>

#include <stdexcept>

namespace h3m
{
  H3MWriter::H3MWriter(std::ostream& stream, MapFormat map_format):
    H3WriterBase{ stream },
    map_format_{ map_format }
  {
    if (map_format != MapFormat::RestorationOfErathia &&
        map_format != MapFormat::ArmageddonsBlade &&
        map_format != MapFormat::ShadowOfDeath)
    {
      throw std::invalid_argument("H3MWriter: invalid MapFormat");
    }
  }

  // [roe-patch] Artifact identifiers are 1 byte in RoE and 2 bytes in AB/SoD.
  void H3MWriter::writeArtifactId(ArtifactType value) const
  {
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      writeData(static_cast<std::uint8_t>(value));
    }
    else
    {
      writeData(static_cast<std::int16_t>(value));
    }
  }

  void H3MWriter::writeData(const std::string& value) const
  {
    writeString32(value);
  }

  void H3MWriter::writeData(const Army& value) const
  {
    // [roe-patch] RoE creature ids are 1 byte; write each slot explicitly so
    // the format-aware writeCreature() is used instead of the base template.
    for (const auto& slot : value.slots)
    {
      writeCreature(slot);
    }
  }

  void H3MWriter::writeData(const Coordinates& value) const
  {
    writeData(value.x);
    writeData(value.y);
    writeData(value.z);
  }

  void H3MWriter::writeData(const HeroArtifacts& value) const
  {
    // Misc5 is ignored for MapFormat::RestorationOfErathia and MapFormat::ArmageddonsBlade.
    // [roe-patch] Artifact slots are 1 byte in RoE (2 in AB/SoD).
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      for (std::size_t i = 0; i < countArtifactSlots(map_format_); ++i)
      {
        writeArtifactId(value.equipped.data[i]);
      }
    }
    else
    {
      writeSpan(std::span{ value.equipped.data }.first(countArtifactSlots(map_format_)));
    }
    writeData(safeCastVectorSize<std::uint16_t>(value.backpack.size()));
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      for (const ArtifactType artifact : value.backpack)
      {
        writeArtifactId(artifact);
      }
    }
    else
    {
      writeSpan(std::span{ value.backpack });
    }
  }

  void H3MWriter::writeData(const SecondarySkill& secondary_skill) const
  {
    writeData(secondary_skill.type);
    writeData(secondary_skill.level);
  }
}
