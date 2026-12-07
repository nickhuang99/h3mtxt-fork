#!/bin/bash
# Generate RoE (format byte 0x0E = 14) .h3m absolute-path lists, gzip-aware.
# Usage: gen_roe_list.sh <search_dir> <out_list>
set -euo pipefail
SEARCH_DIR="$1"
OUT_LIST="$2"
find "$SEARCH_DIR" -maxdepth 1 -iname "*.h3m" -print0 \
| xargs -0 -n1 -P8 sh -c '
    f="$1"
    m=$(head -c2 "$f" | od -An -tx1 | tr -d " ")
    if [ "$m" = "1f8b" ]; then
      v=$(gzip -dc "$f" 2>/dev/null | head -c1 | od -An -tu1 | tr -d " ")
    else
      v=$(head -c1 "$f" | od -An -tu1 | tr -d " ")
    fi
    [ "$v" = "14" ] && echo "$f"
  ' _ 2>/dev/null > "$OUT_LIST"
sort -o "$OUT_LIST" "$OUT_LIST"
echo "generated $(wc -l < "$OUT_LIST") RoE entries -> $OUT_LIST"
