#!/bin/sh
# Build the Metal probe against the pinned llama.cpp build.
#
# Usage: ./build_metal_probe.sh /absolute/path/to/llama.cpp
set -eu

llama_root=${1:?usage: build_metal_probe.sh /absolute/path/to/llama.cpp}
here=$(cd "$(dirname "$0")" && pwd)
bin="$llama_root/build/bin"

clang -fobjc-arc -O1 -o "$here/metal_probe" "$here/metal_probe.m" \
  -I "$llama_root/ggml/include" \
  -I "$llama_root/ggml/src" \
  -I "$llama_root/ggml/src/ggml-metal" \
  -L "$bin" -lggml-metal -lggml-base \
  -Wl,-rpath,"$bin" \
  -framework Foundation -framework Metal

"$here/metal_probe"
