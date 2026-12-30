# The pinned llama.cpp inference server for the eval harness.
#
# The package in the locked nixpkgs targets a newer source tree and builds the
# Web UI with npm. This package builds the server and upstream tools from the
# pinned source in SOURCE.json, and it embeds the pinned build number and commit so
# that `llama-server --version` proves which source produced the executable.

{
  lib,
  autoAddDriverRunpath,
  cmake,
  cudaPackages,
  fetchurl,
  ninja,
  stdenv,
  apple-sdk_27 ? null,
}:

let
  source = lib.importJSON ../src/satyrn_evals/SOURCE.json;
  llama = source.llama_cpp;

  # SOURCE.json records the tag "b9190". CMake reads the build number as an
  # integer.
  buildNumber = lib.removePrefix "b" llama.version;

  isLinux = stdenv.hostPlatform.isLinux;
  isDarwin = stdenv.hostPlatform.isDarwin;
  platformKey =
    if isLinux then
      "linux"
    else if isDarwin then
      "macos"
    else
      throw "The pinned llama.cpp build supports only Linux and Darwin";
  effectiveStdenv = if isLinux then cudaPackages.backendStdenv else stdenv;
  darwinSdk =
    if isDarwin then
      if apple-sdk_27 == null then
        throw "The pinned llama.cpp Metal build requires Apple SDK 27"
      else
        apple-sdk_27
    else
      null;
in

effectiveStdenv.mkDerivation {
  pname = "llama-cpp";
  version = llama.version;

  __structuredAttrs = true;
  strictDeps = true;

  # The content hash comes from SOURCE.json, so a moved source tag fails the
  # build instead of silently changing it.
  src = fetchurl {
    url = llama.source_tarball;
    sha256 = llama.source_tarball_sha256;
  };

  # Compatibility include for the locked CCCL 3.5.0. Its <cub/cub.cuh> no
  # longer provides <cuda/iterator>, so cuda::discard_iterator stays
  # incomplete in this file. Newer upstream source adds the same include.
  postPatch = lib.optionalString isLinux ''
    substituteInPlace ggml/src/ggml-cuda/top-k.cu \
      --replace-fail '#include "top-k.cuh"' '#include "top-k.cuh"
#include <cuda/iterator>'
  '';

  nativeBuildInputs = [
    cmake
    ninja
  ]
  ++ lib.optionals isLinux [
    cudaPackages.cuda_nvcc
    autoAddDriverRunpath
  ];

  buildInputs =
    lib.optionals isLinux [
      cudaPackages.cccl
      cudaPackages.cuda_cudart
      cudaPackages.libcublas
    ]
    ++ lib.optionals isDarwin [
      darwinSdk
    ];

  cmakeFlags =
    map (flag: "-D${flag}") llama.build_flags.${platformKey}
    ++ [
      "-DGGML_NATIVE=OFF"
    ]
    ++ lib.optionals isLinux [
      "-DCMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real"
    ]
    ++ [
      "-DLLAMA_BUILD_NUMBER=${buildNumber}"
      "-DLLAMA_BUILD_COMMIT=${llama.source_commit}"
      "-DLLAMA_BUILD_SERVER=ON"
      "-DLLAMA_BUILD_EXAMPLES=OFF"
      "-DLLAMA_BUILD_TESTS=OFF"
      # This source builds the Web UI with npm and downloads it from a network
      # bucket. The harness uses the server API only, so it needs no web assets.
      # This source still defaults the deprecated option LLAMA_BUILD_WEBUI to ON,
      # and its tools/ui guard is "WEBUI OR UI", so both must be OFF.
      "-DLLAMA_BUILD_UI=OFF"
      "-DLLAMA_BUILD_WEBUI=OFF"
      # Curl is deprecated in this source.
      "-DLLAMA_CURL=OFF"
      # The harness uses plain HTTP on localhost, so the server needs no OpenSSL.
      "-DLLAMA_OPENSSL=OFF"
    ];
}
