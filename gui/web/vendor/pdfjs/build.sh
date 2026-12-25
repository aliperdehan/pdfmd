#!/bin/sh
# Rebuilds pdf.js and pdf.worker.js (Mozilla's PDF.js, Apache-2.0) from the published package pdfjs-dist, whose checksum is compared first.
# Needs node, npm and openssl, only to build, and the esbuild of ../cm (run ../cm/build.sh once). `./build.sh FOLDER` takes a package that is unpacked already.
set -eu
cd "$(dirname "$0")"
VERSION=5.4.54
SHA512="TBAiTfQw89gU/Z4LW98Vahzd2/LoCFprVGvGbTgFt+QCB1F+woyOPmNNVgLa6djX9Z9GGTnj7qE1UzpOVJiINw=="
work=$(mktemp -d)
mkdir "$work/node_modules"
if [ $# -gt 0 ]; then
  ln -s "$(cd "$1" && pwd)" "$work/node_modules/pdfjs-dist"
else
  (cd "$work" && npm pack --silent "pdfjs-dist@$VERSION" > /dev/null)
  [ "$(openssl dgst -sha512 -binary "$work/pdfjs-dist-$VERSION.tgz" | openssl base64 -A)" = "$SHA512" ] || { echo "the package is not the one that was published" >&2; exit 1; }
  tar -xzf "$work/pdfjs-dist-$VERSION.tgz" -C "$work"
  mv "$work/package" "$work/node_modules/pdfjs-dist"
fi
cp entry.js worker-entry.js "$work/"
esbuild="$PWD/../cm/node_modules/.bin/esbuild"
# The oldest browsers it is made for; without a target a tool of the bundle would write what they cannot read.
set -- --bundle --minify --format=iife --target=safari16.4,chrome110,firefox115 --legal-comments=none --log-level=error
"$esbuild" "$work/entry.js" "$@" --global-name=pdfjs --outfile="$PWD/pdf.js"
"$esbuild" "$work/worker-entry.js" "$@" --outfile="$PWD/pdf.worker.js"
cp "$work/node_modules/pdfjs-dist/wasm/openjpeg_nowasm_fallback.js" .
wc -c pdf.js pdf.worker.js openjpeg_nowasm_fallback.js
echo "the scratch folder $work can go"
