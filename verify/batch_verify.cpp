// Single-process batch round-trip verifier for h3mtxt RoE support.
// For each input file: h3m -> JSON -> h3m -> JSON, all in memory.
// Reports counts: read1_ok, json1_ok, write_h3m_ok, read2_ok, json2_ok,
// byte_identical (decompressed original vs decompressed round-tripped h3m),
// and map_semantic_equal. Failures are attributed by stage + exception text.
#include <h3mtxt/H3JsonReader/readH3Json.h>
#include <h3mtxt/H3JsonWriter/H3MJsonWriter/writeH3mJson.h>
#include <h3mtxt/H3Reader/parseh3.h>
#include <h3mtxt/H3Writer/H3MWriter/writeh3m.h>
#include <h3mtxt/Map/Constants/MapFormat.h>
#include <h3mtxt/Map/Map.h>

#include <zlib.h>

#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include <map>
#include <filesystem>

namespace fs = std::filesystem;

struct Stats {
  long long total = 0;
  long long read1_ok = 0, json1_ok = 0, write_ok = 0;
  long long read2_ok = 0, json2_ok = 0;
  long long byte_identical = 0, semantic_equal = 0;
  std::map<std::string, long long> failures;
};

static std::string firstBytes(const std::string& s, std::size_t n = 40) {
  return s.substr(0, n);
}


// Decompress gzip data; returns raw bytes. Throws std::runtime_error on failure.
static std::string gunzip(const std::string& in) {
  if (in.size() < 2 || static_cast<unsigned char>(in[0]) != 0x1f
      || static_cast<unsigned char>(in[1]) != 0x8b) {
    return in; // not gzip
  }
  z_stream zs{};
  if (inflateInit2(&zs, MAX_WBITS + 16) != Z_OK) throw std::runtime_error("inflateInit2 failed");
  zs.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(in.data()));
  zs.avail_in = static_cast<uInt>(in.size());
  std::string out;
  char buf[65536];
  int r;
  do {
    zs.next_out = reinterpret_cast<Bytef*>(buf);
    zs.avail_out = sizeof(buf);
    r = inflate(&zs, Z_NO_FLUSH);
    if (r != Z_OK && r != Z_STREAM_END) { inflateEnd(&zs); throw std::runtime_error("inflate failed"); }
    out.append(buf, sizeof(buf) - zs.avail_out);
  } while (r != Z_STREAM_END);
  inflateEnd(&zs);
  return out;
}

int main(int argc, char** argv) {
  if (argc < 2) {
    std::cerr << "usage: batch_verify <listfile> [progress_interval]\n";
    return 2;
  }
  std::ifstream list(argv[1]);
  if (!list) { std::cerr << "cannot open list: " << argv[1] << "\n"; return 2; }
  std::vector<std::string> files;
  std::string line;
  while (std::getline(list, line)) {
    if (!line.empty()) files.push_back(line);
  }
  long long interval = (argc >= 3) ? std::stoll(argv[2]) : 200;

  Stats st;
  // format distribution
  std::map<int, long long> format_count;

  for (const auto& path : files) {
    ++st.total;
    try {
      // ---- read1: h3m file -> bytes ----
      std::ifstream in(path, std::ios::binary);
      if (!in) { st.failures["open_input"]++; continue; }
      std::ostringstream rawbuf;
      rawbuf << in.rdbuf();
      std::string raw = rawbuf.str();
      in.close();

      // detect format from first byte (skip gzip)
      h3m::MapFormat fmt = h3m::MapFormat::RestorationOfErathia;
      std::size_t first = 0;
      if (raw.size() >= 2 && static_cast<unsigned char>(raw[0]) == 0x1f
          && static_cast<unsigned char>(raw[1]) == 0x8b) {
        // gzipped: need to detect internal format after parse
      } else {
        fmt = static_cast<h3m::MapFormat>(static_cast<unsigned char>(raw[0]));
      }

      // ---- parse h3m -> Map ----
      h3m::Map map1;
      try {
        std::istringstream is(raw);
        auto parsed = h3m::parseh3(is);
        if (const auto* m = std::get_if<h3m::Map>(&parsed)) {
          map1 = *m;
        } else {
          st.failures["parse_is_campaign"]++;
          continue;
        }
      } catch (const std::exception& e) {
        st.failures[std::string("parse1:") + e.what()]++;
        continue;
      }
      ++st.read1_ok;
      format_count[static_cast<int>(map1.format)]++;

      // ---- Map -> JSON1 ----
      std::string json1;
      try {
        std::ostringstream os;
        h3m::writeH3mJson(os, map1);
        json1 = os.str();
      } catch (const std::exception& e) {
        st.failures[std::string("json1:") + e.what()]++;
        continue;
      }
      ++st.json1_ok;

      // ---- JSON1 -> Map2 ----
      h3m::Map map2;
      try {
        std::istringstream is(json1);
        auto parsed = h3json::readH3Json(is);
        if (const auto* m = std::get_if<h3m::Map>(&parsed)) {
          map2 = *m;
        } else {
          st.failures["json1_is_campaign"]++;
          continue;
        }
      } catch (const std::exception& e) {
        st.failures[std::string("jsonread1:") + e.what()]++;
        continue;
      }

      // ---- Map2 -> h3m bytes ----
      std::string h3m2;
      try {
        std::ostringstream os;
        h3m::writeh3m(os, map2, true);
        h3m2 = os.str();
      } catch (const std::exception& e) {
        st.failures[std::string("write_h3m:") + e.what()]++;
        continue;
      }
      ++st.write_ok;

      // ---- h3m2 -> Map3 (reread) ----
      h3m::Map map3;
      try {
        std::istringstream is(h3m2);
        auto parsed = h3m::parseh3(is);
        if (const auto* m = std::get_if<h3m::Map>(&parsed)) {
          map3 = *m;
        } else {
          st.failures["parse_is_campaign2"]++;
          continue;
        }
      } catch (const std::exception& e) {
        st.failures[std::string("parse2:") + e.what()]++;
        continue;
      }
      ++st.read2_ok;

      // ---- Map3 -> JSON2 ----
      try {
        std::ostringstream os;
        h3m::writeH3mJson(os, map3);
      } catch (const std::exception& e) {
        st.failures[std::string("json2:") + e.what()]++;
        continue;
      }
      ++st.json2_ok;

      // ---- semantic equality: map1 == map3 ----
      if (map1 == map3) ++st.semantic_equal;

      // ---- byte identity on decompressed h3m bytes ----
      try {
        std::string raw_dec = gunzip(raw);
        std::string h3m2_dec = gunzip(h3m2);
        if (raw_dec == h3m2_dec) {
          ++st.byte_identical;
        } else {
          st.failures["bytes_differ"]++;
        }
      } catch (const std::exception& e) {
        st.failures[std::string("gunzip:") + e.what()]++;
      }
    } catch (const std::exception& e) {
      st.failures[std::string("outer:") + e.what()]++;
    } catch (...) {
      st.failures["outer_unknown"]++;
    }

    if (interval > 0 && st.total % interval == 0) {
      std::cout << "progress " << st.total << "/" << files.size() << "\n" << std::flush;
    }
  }

  std::cout << "=== RESULT ===\n";
  std::cout << "TOTAL " << st.total << "\n";
  std::cout << "read1_ok " << st.read1_ok << "\n";
  std::cout << "json1_ok " << st.json1_ok << "\n";
  std::cout << "write_h3m_ok " << st.write_ok << "\n";
  std::cout << "read2_ok " << st.read2_ok << "\n";
  std::cout << "json2_ok " << st.json2_ok << "\n";
  std::cout << "byte_identical " << st.byte_identical << "\n";
  std::cout << "semantic_equal " << st.semantic_equal << "\n";
  std::cout << "=== FORMATS ===\n";
  for (const auto& [fmt, cnt] : format_count) {
    std::cout << "format " << fmt << " " << cnt << "\n";
  }
  std::cout << "=== FAILURES ===\n";
  for (const auto& [k, v] : st.failures) {
    std::cout << v << " " << k << "\n";
  }
  return 0;
}
