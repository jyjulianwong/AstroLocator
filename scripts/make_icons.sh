#!/usr/bin/env bash
# Regenerates the favicon and app-icon set in client/public from client/brand/Earth.png
# (a 512x512 transparent globe). Needs ImageMagick (`brew install imagemagick`).
#
#   ./scripts/make_icons.sh
#
# Same set as Market-Regime-Detector and Investment-AI-Suite, plus a maskable icon:
#   favicon.ico (16, 32, 48), favicon-16x16.png, favicon-32x32.png
#   apple-touch-icon.png      180x180, opaque: iOS paints transparency black
#   android-chrome-192x192.png, android-chrome-512x512.png   transparent, purpose "any"
#   maskable-icon-512x512.png  opaque, globe inside the 80% safe zone, purpose "maskable"
set -euo pipefail
cd "$(dirname "$0")/.."

SRC="client/brand/Earth.png"
OUT="client/public"
PAPER="#E8EDEF" # the app's chart-paper background

[[ -f $SRC ]] || { echo "missing $SRC" >&2; exit 1; }
command -v magick >/dev/null || { echo "ImageMagick (magick) is required" >&2; exit 1; }

# Transparent sizes: a straight Lanczos downscale of the source.
for size in 16 32 192 512; do
  case $size in
    16 | 32) name="favicon-${size}x${size}.png" ;;
    *) name="android-chrome-${size}x${size}.png" ;;
  esac
  magick "$SRC" -filter Lanczos -resize "${size}x${size}" -strip "$OUT/$name"
done

# favicon.ico bundles three sizes; browsers pick the nearest.
magick "$SRC" -filter Lanczos -define icon:auto-resize=48,32,16 -strip "$OUT/favicon.ico"

# Opaque icons: the globe centred on the paper colour, at a fraction of the canvas.
opaque() { # size, globe size, output
  magick -size "${1}x${1}" "xc:${PAPER}" \
    \( "$SRC" -filter Lanczos -resize "${2}x${2}" \) -gravity center -composite -strip "$3"
}
opaque 180 144 "$OUT/apple-touch-icon.png"          # 80%: iOS rounds the corners itself
opaque 512 368 "$OUT/maskable-icon-512x512.png"     # 72%: inside the maskable safe zone

echo "wrote icons to $OUT:"; ls -1 "$OUT" | grep -E "favicon|icon"
