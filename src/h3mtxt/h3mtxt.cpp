#include <h3mtxt/H3JsonReader/readH3Json.h>
#include <h3mtxt/H3JsonWriter/H3CJsonWriter/writeH3cJson.h>
#include <h3mtxt/H3JsonWriter/H3MJsonWriter/writeH3mJson.h>
#include <h3mtxt/H3Reader/parseh3.h>
#include <h3mtxt/Medea/Medea.h>
#include <h3mtxt/H3Writer/H3CWriter/writeh3c.h>
#include <h3mtxt/H3Writer/H3MWriter/writeh3m.h>
#include <h3mtxt/Map/Constants/MapFormat.h>

#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace fs = std::filesystem;

// Command-line flags accepted alongside the two positional paths. They exist so
// that a consumer needing strict JSON does not have to post-process h3mtxt's
// output: --no-comments drops the `// ...` annotations (RFC 8259 has no
// comments, so any standard JSON parser rejects them), and --help prints the
// usage text.
namespace
{
  constexpr std::string_view kFlagNoComments = "--no-comments";
  constexpr std::string_view kFlagHelp = "--help";
  constexpr std::string_view kFlagHelpShort = "-h";
  constexpr std::string_view kFlagVersion = "--version";
}

namespace
{
  // Obtain the version number from H3MTXT_VERSION preprocessor variable.
  // H3MTXT_VERSION is configured in CMakeLists.txt to match the CMake project version.
  #define H3MTXT_STRINGIFY_IMPL(x) #x
  #define H3MTXT_STRINGIFY(x) H3MTXT_STRINGIFY_IMPL(x)
  #ifdef H3MTXT_VERSION
    #define H3MTXT_VERSION_STR H3MTXT_STRINGIFY(H3MTXT_VERSION)
  #else
    #define H3MTXT_VERSION_STR ""
  #endif
  // Version number of h3mtxt, or an empty string if H3MTXT_VERSION is not defined.
  constexpr std::string_view kProgramVersion = H3MTXT_VERSION_STR;
  #undef H3MTXT_VERSION_STR
  #undef H3MTXT_STRINGIFY
  #undef H3MTXT_STRINGIFY_IMPL

  // Checks if the input file is a (possibly gzip-compressed) .h3m or .h3c file.
  // \param stream - input stream containing the file data.
  // \return true if @stream contains a (possibly gzip-compressed) .h3m or .h3c file, false otherwise.
  bool isH3File(std::istream& stream)
  {
    constexpr char kGzipFirstByte = 0x1F;
    const int first_byte = stream.peek();
    switch (first_byte)
    {
    case kGzipFirstByte:
    case static_cast<std::uint8_t>(h3m::MapFormat::RestorationOfErathia):
    case static_cast<std::uint8_t>(h3m::MapFormat::ArmageddonsBlade):
    case static_cast<std::uint8_t>(h3m::MapFormat::ShadowOfDeath):
      return true;
    default:
      return false;
    }
  }

  // Contents of the input file.
  struct Input
  {
    std::variant<h3m::Map, h3m::Campaign> data;
    // True if the input file is a JSON document, false otherwise.
    bool is_json {};
  };

  // Reads the input file.
  Input readInput(std::istream& stream)
  {
    if (isH3File(stream))
    {
      return Input{ .data = h3m::parseh3(stream), .is_json = false };
    }
    return Input{ .data = h3json::readH3Json(stream), .is_json = true };
  }

  // Writes the output file.
  void writeOutput(std::ostream& stream, const Input& input)
  {
    if (input.is_json)
    {
      if (const h3m::Map* map = std::get_if<h3m::Map>(&input.data))
      {
        h3m::writeh3m(stream, *map);
      }
      else
      {
        h3m::writeh3c(stream, std::get<h3m::Campaign>(input.data));
      }
    }
    else
    {
      if (const h3m::Map* map = std::get_if<h3m::Map>(&input.data))
      {
        h3m::writeH3mJson(stream, *map);
      }
      else
      {
        h3m::writeH3cJson(stream, std::get<h3m::Campaign>(input.data));
      }
    }
  }

  void runProgram(const fs::path& path_input, const fs::path& path_output)
  {
    std::ifstream stream(path_input, std::ios_base::in | std::ios_base::binary);
    if (!stream)
    {
      throw std::runtime_error("Failed to open: " + path_input.string());
    }
    const Input input = readInput(stream);
    stream.close();
    std::ofstream out_stream(path_output, std::ios_base::out | std::ios_base::binary);
    if (!out_stream)
    {
      throw std::runtime_error("Failed to open: " + path_output.string());
    }
    writeOutput(out_stream, input);
    out_stream.close();
  }
}

int main(int argc, char** argv)
{
  // Split the command line into flags and the two positional paths. A flag may
  // appear before, between or after them.
  bool no_comments = false;
  bool want_help = false;
  bool want_version = false;
  std::string_view paths[2];
  int path_count = 0;
  for (int i = 1; i < argc; ++i)
  {
    const std::string_view arg = argv[i];
    if (arg == kFlagNoComments)
    {
      no_comments = true;
    }
    else if (arg == kFlagHelp || arg == kFlagHelpShort)
    {
      want_help = true;
    }
    else if (arg == kFlagVersion)
    {
      want_version = true;
    }
    else if (arg.starts_with("--"))
    {
      std::cerr << "h3mtxt: unknown flag: " << arg << std::endl;
      return EXIT_FAILURE;
    }
    else if (path_count < 2)
    {
      paths[path_count++] = arg;
    }
    else
    {
      std::cerr << "h3mtxt: too many positional arguments (expected 2)" << std::endl;
      return EXIT_FAILURE;
    }
  }

  if (want_version)
  {
    std::cout << kProgramVersion << std::endl;
    return EXIT_SUCCESS;
  }

  if (want_help || path_count != 2)
  {
    std::cout << "h3mtxt " << kProgramVersion << "\n"
                 "Copyright (c) 2025-2026 Alexander Belous\n"
                 "https://github.com/alexanderbelous/h3mtxt\n"
                 "\n"
                 "Usage: h3mtxt [--no-comments] <input_path> <output_path>\n"
                 "\n"
                 "If <input_path> is a .h3m / .h3c file, the program will read it and write it as\n"
                 "a JSON document to <output_path>.\n"
                 "Otherwise, the program will attempt to read <input_path> as a JSON document\n"
                 "and then write it as a .h3m / .h3c file to <output_path>.\n"
                 "\n"
                 "The filename extension in <input_path> is not important - the program will\n"
                 "determine the format from the file data.\n"
                 "\n"
                 "String fields of a map are BYTE-TRANSPARENT slots holding text in a\n"
                 "single-byte ANSI code page. In JSON such bytes are carried as the lone-low-\n"
                 "surrogate escape \\udcNN (Python: UTF-8 'surrogateescape'), so the document stays\n"
                 "valid UTF-8 and the round trip is byte-for-byte. No code page is guessed.\n"
                 "\n"
                 "  --no-comments   omit the `// ...` annotations (RFC 8259 has no comments, so a\n"
                 "                  standard JSON parser rejects a document that carries them)\n"
                 "  --help, -h      print this text" << std::endl;
    return (want_help || path_count == 2) ? EXIT_SUCCESS : EXIT_FAILURE;
  }

  try
  {
    Medea_NS::setCommentsEnabled(!no_comments);
    runProgram(fs::path(std::string(paths[0])), fs::path(std::string(paths[1])));
  }
  catch (const std::exception& error)
  {
    std::cerr << error.what() << std::endl;
    return EXIT_FAILURE;
  }
  catch (...)
  {
    std::cerr << "Unknown error." << std::endl;
    return EXIT_FAILURE;
  }

  return EXIT_SUCCESS;
}
