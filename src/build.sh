#!/usr/bin/env bash
# build.sh TOOLS   TOOLS is a folder with three@0.180.0, cannon-es@0.20.0 and esbuild installed; writes showpiece/assets/real.js
set -e; HERE="$(cd "$(dirname "$0")" && pwd)"; cp "$HERE/real.js" "$1/entry.js"; cp "$HERE/more.js" "$HERE/life.js" "$HERE/far.js" "$HERE/words.js" "$1/"; cp "$HERE/film.js" "$1/film-entry.js"; cd "$1"
node node_modules/esbuild/bin/esbuild entry.js --bundle --minify --format=iife --target=es2022 --legal-comments=none \
  --banner:js="/* Showpiece real. Contains three.js (c) three.js authors and cannon-es (c) Stefan Hedman and contributors, both MIT licence: see LICENSES.txt */" --outfile="$HERE/../showpiece/assets/real.js"
node node_modules/esbuild/bin/esbuild film-entry.js --bundle --minify --format=iife --target=es2022 --legal-comments=none --banner:js="/* Showpiece film: real footage as a place the visitor moves through */" --outfile="$HERE/../showpiece/assets/film.js"
