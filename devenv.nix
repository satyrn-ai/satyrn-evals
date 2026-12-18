{ config, pkgs, ... }:

let
  # The harness needs the pinned llama.cpp server, not the newer package in the
  # locked nixpkgs. See nix/llama-cpp-b9190.nix.
  llama-cpp-b9190 = pkgs.callPackage ./nix/llama-cpp-b9190.nix { };
in

{
  languages.python = {
    enable = true;
    package = pkgs.python314;
    uv.enable = true;
  };

  packages = [
    pkgs.git
    llama-cpp-b9190
  ];

  # uv must use the interpreter that devenv pins. UV_PYTHON_DOWNLOADS=never
  # stops uv from downloading a second interpreter when a package asks for
  # another version.
  env.UV_PYTHON = "${config.languages.python.package}/bin/python3";
  env.UV_PYTHON_DOWNLOADS = "never";

  # The harness must operate this executable. The version output of any other
  # llama.cpp build does not match SOURCE.json.
  env.SATYRN_LLAMA_SERVER = "${llama-cpp-b9190}/bin/llama-server";
}
