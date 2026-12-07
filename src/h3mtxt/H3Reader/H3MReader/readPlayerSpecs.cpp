#include <h3mtxt/H3Reader/H3MReader/H3MReader.h>
#include <h3mtxt/Map/PlayerSpecs.h>

namespace h3m
{
  namespace
  {
    PlayerSpecs::HeroInfo readPlayerSpecsHeroInfo(const H3MReader& reader)
    {
      PlayerSpecs::HeroInfo hero;
      hero.type = reader.readEnum<HeroType>();
      hero.name = reader.readString32();
      return hero;
    }
  }

  MainTown H3MReader::readMainTown() const
  {
    MainTown main_town;
    main_town.generate_hero = readBool();
    main_town.town_type = readEnum<TownType>();
    main_town.coordinates = readCoordinates();
    return main_town;
  }

  StartingHero H3MReader::readStartingHero() const
  {
    StartingHero starting_hero;
    starting_hero.type = readEnum<HeroType>();
    if (starting_hero.type != HeroType{0xFF})
    {
      starting_hero.portrait = readEnum<HeroPortrait>();
      starting_hero.name = readString32();
    }
    return starting_hero;
  }

  PlayerSpecs H3MReader::readPlayerSpecs() const
  {
    PlayerSpecs player;
    player.can_be_human = readBool();
    player.can_be_computer = readBool();
    // [roe-patch] VCMI readPlayerInfo(): if neither human nor computer can play, only the
    // two booleans are serialized; the rest is a fixed unused block. Sizes are cumulative
    // by level: RoE 6, +AB 6, +SoD 1. Without this branch we consume those bytes as real
    // fields and desynchronise every following player/structure (template_idx garbage).
    if (player.can_be_human == Bool{false} && player.can_be_computer == Bool{false})
    {
      std::size_t skip = 0;
      if (map_format_ == MapFormat::RestorationOfErathia || map_format_ == MapFormat::ArmageddonsBlade ||
          map_format_ == MapFormat::ShadowOfDeath)
      {
        skip += 6;  // levelROE
      }
      if (map_format_ == MapFormat::ArmageddonsBlade || map_format_ == MapFormat::ShadowOfDeath)
      {
        skip += 6;  // levelAB
      }
      if (map_format_ == MapFormat::ShadowOfDeath)
      {
        skip += 1;  // levelSOD
      }
      player.unused_if_unplayable.makeExplicit();
      std::byte* const data = player.unused_if_unplayable.data();
      const std::span<std::byte> unused_bytes{ data, skip };
      readBytes(unused_bytes);
      player.num_unused_if_unplayable = static_cast<std::uint8_t>(skip);
      return player;
    }
    player.behavior = readEnum<PlayerBehavior>();
    if (map_format_ == MapFormat::ShadowOfDeath)
    {
      player.has_customized_alignments = readInt<std::uint8_t>();
    }
    // [roe-patch 5/5] RoE serialises 1 byte of town types, AB/SoD 2 (h3m-The-Corpus.txt:
    // "[uint8] town_conflux (bitfield with 1 LSB bit)  #only if AB/SOD"). Reading 2 bytes
    // on RoE shifts every following field by one and desynchronises the whole player block.
    if (map_format_ == MapFormat::RestorationOfErathia)
    {
      BitSet<2> alignments{};
      alignments.data[0] = readInt<std::uint8_t>();
      player.allowed_alignments.bitset = alignments;
    }
    else
    {
      player.allowed_alignments.bitset = readBitSet<2>();
    }
    player.allow_random_alignment = readInt<std::uint8_t>();
    const bool has_main_town = readBool();
    if (has_main_town)
    {
      // [roe-patch 2/4] RoE has no generate_hero / town_type byte before the
      // coordinates: vcmi's readPlayerInfo gates both on features.levelAB and
      // reads only posOfMainTown for RoE (MapFormatH3M.cpp, readPlayerInfo).
      if (map_format_ == MapFormat::RestorationOfErathia)
      {
        MainTown roe_main_town;
        roe_main_town.generate_hero = true;
        roe_main_town.coordinates = readCoordinates();
        player.main_town = roe_main_town;
      }
      else
      {
        player.main_town = readMainTown();
      }
    }
    player.has_random_heroes = readBool();
    player.starting_hero = readStartingHero();
    // [roe-patch 3/4] The placeholder-hero block (one byte + a count + a list) is
    // AB/SoD only: vcmi's readPlayerInfo wraps it in `if (features.levelAB)`.
    if (map_format_ != MapFormat::RestorationOfErathia)
    {
      player.num_nonspecific_placeholder_heroes = readInt<std::uint8_t>();
      const std::uint32_t num_heroes = readInt<std::uint32_t>();
      player.heroes.reserve(num_heroes);
      for (std::uint32_t i = 0; i < num_heroes; ++i)
      {
        player.heroes.push_back(readPlayerSpecsHeroInfo(*this));
      }
    }
    return player;
  }
}
