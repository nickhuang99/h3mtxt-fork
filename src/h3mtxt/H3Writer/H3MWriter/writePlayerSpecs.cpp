#include <h3mtxt/H3Writer/H3MWriter/H3MWriter.h>
#include <h3mtxt/Map/PlayerSpecs.h>

namespace h3m
{
  void H3MWriter::writeData(const MainTown& value) const
  {
    writeData(value.generate_hero);
    writeData(value.town_type);
    writeData(value.coordinates);
  }

  void H3MWriter::writeData(const StartingHero& value) const
  {
    writeData(value.type);
    if (value.type != HeroType{0xFF})
    {
      writeData(value.portrait);
      writeData(value.name);
    }
  }

  void H3MWriter::writeData(const PlayerSpecs& value) const
  {
    writeData(value.can_be_human);
    writeData(value.can_be_computer);
    // [roe-patch] Unplayable players carry a fixed unused block (VCMI readPlayerInfo).
    if (value.can_be_human == Bool{0} && value.can_be_computer == Bool{0})
    {
      if (value.num_unused_if_unplayable != 0)
      {
        const std::byte* const data = value.unused_if_unplayable.data();
        for (std::uint8_t i = 0; i < value.num_unused_if_unplayable; ++i)
        {
          writeData(data[i]);
        }
      }
      return;
    }
    writeData(value.behavior);
    if (map_format_ == MapFormat::ShadowOfDeath)
    {
      writeData(value.has_customized_alignments);
    }
    // [roe-patch] RoE allowed_alignments is 1 byte (AB/SoD 2).
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      writeData(static_cast<std::uint8_t>(value.allowed_alignments.bitset.data[0]));
    }
    else
    {
      writeData(value.allowed_alignments);
    }
    writeData(value.allow_random_alignment);
    // [roe-patch] RoE main town has only coordinates (no generate_hero/town_type),
    // preceded by the has_main_town flag just like AB/SoD.
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      writeData(static_cast<Bool>(value.main_town.has_value()));
      if (value.main_town)
      {
        writeData(value.main_town->coordinates);
      }
    }
    else
    {
      writeData(value.main_town);
    }
    writeData(value.has_random_heroes);
    writeData(value.starting_hero);
    // [roe-patch] The placeholder-hero block is AB/SoD only.
    if (map_format_ != MapFormat::RestorationOfErathia)
    {
      writeData(value.num_nonspecific_placeholder_heroes);
      writeData(safeCastVectorSize<std::uint32_t>(value.heroes.size()));
      for (const h3m::PlayerSpecs::HeroInfo& hero : value.heroes)
      {
        writeData(hero.type);
        writeData(hero.name);
      }
    }
  }
}
