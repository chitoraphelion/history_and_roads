#!/bin/bash
# OCR страниц djvu без текстового слоя: ddjvu → TIFF (300 dpi) → tesseract (rus).
# usage: tools/ocr_djvu.sh <file.djvu> <out_dir> [jobs]
set -euo pipefail
f="$1"; out="$2"; jobs="${3:-6}"
export TESSDATA_PREFIX="$(cd "$(dirname "$0")/.." && pwd)/data/tessdata"
export OMP_THREAD_LIMIT=1
mkdir -p "$out"
worker() {  # $1 = номер страницы, $2 = djvu, $3 = out
  local p; p=$(printf "%04d" "$1")
  [ -s "$3/p$p.txt" ] && return 0
  local tmp; tmp=$(mktemp -t ocrXXXXXX)
  ddjvu -format=tiff -page="$1" -scale=300 "$2" "$tmp.tif" 2>/dev/null || ddjvu -format=tiff -page="$1" "$2" "$tmp.tif"
  tesseract "$tmp.tif" "$3/p$p" -l rus --psm 3 >/dev/null 2>&1 || true
  rm -f "$tmp" "$tmp.tif"
}
export -f worker
n=$(djvused "$f" -e n)
# xargs дописывает номер страницы последним аргументом: $0 = djvu, $1 = out, $2 = страница
seq 1 "$n" | xargs -P "$jobs" -n 1 bash -c 'worker "$2" "$0" "$1"' "$f" "$out"
echo "done $f: $(ls "$out" | wc -l) pages"
