{ config, pkgs, lib, inputs, ... }:

let
  # The harness needs the pinned llama.cpp server, not the newer package in the
  # locked nixpkgs. See nix/llama-cpp-b9190.nix.
  llama-cpp-b9190 = pkgs.callPackage ./nix/llama-cpp-b9190.nix { };
  # Pi comes from the pinned llm-agents input. Do not install it at runtime.
  pi = inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.pi;

  source = builtins.fromJSON (builtins.readFile ./src/satyrn_evals/SOURCE.json);

  llamaServer = "${llama-cpp-b9190}/bin/llama-server";

  graderVenv = "${config.devenv.state}/grader-venv";
  caseWorkspace = "${config.devenv.root}/cases/agentclinic-01-home-page/workspace";

  # The host-profile command reads these paths and revisions from the store
  # file. Keep the fields and the revisions aligned with the spec and SOURCE.json.
  toolchain = pkgs.writeText "satyrn-devenv-toolchain.json" (builtins.toJSON {
    schema_version = 1;
    platform = pkgs.stdenv.hostPlatform.system;
    revisions = {
      pi = source.pi.version;
      nono = source."nono-py".version;
      inference = "${source.llama_cpp.version}+${source.llama_cpp.source_commit}";
    };
    inference_executable = llamaServer;
    toolchain_paths = {
      pi = [ "${pi}/bin/pi" ];
      python = [
        "${config.languages.python.package}/bin/python3.14"
        "${config.languages.python.uv.package}/bin/uv"
      ];
      "llama.cpp" = [
        llamaServer
        "${llama-cpp-b9190}"
      ] ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ "/run/opengl-driver" ];
      shell = [ "${pkgs.bashInteractive}/bin/bash" ];
      node = [ "${pkgs.nodejs_22}/bin/node" ];
    };
  });
in

{
  cachix.pull = [ "satyrn-evals" ];

  # Apple SDK 27 supplies the current Metal headers. The locked nixpkgs already
  # provides this SDK, so the Darwin build needs no lock update.
  apple.sdk =
    if pkgs.stdenv.hostPlatform.isDarwin
    then pkgs.apple-sdk_27
    else null;

  languages.python = {
    enable = true;
    package = pkgs.python314;
    uv.enable = true;
  };

  packages = [
    pkgs.cargo
    pkgs.git
    pkgs.rustc
    llama-cpp-b9190
    pi
  ];

  # uv must use the interpreter that devenv pins. UV_PYTHON_DOWNLOADS=never
  # stops uv from downloading a second interpreter when a package asks for
  # another version.
  env.UV_PYTHON = "${config.languages.python.package}/bin/python3";
  env.UV_PYTHON_DOWNLOADS = "never";

  # The harness must operate this executable. The version output of any other
  # llama.cpp build does not match SOURCE.json.
  env.SATYRN_LLAMA_SERVER = llamaServer;

  # The host-profile command reads the fragment from this path.
  env.SATYRN_DEVENV_TOOLCHAIN = "${toolchain}";

  # Devenv prepares the grader environment from the case workspace uv.lock.
  # The host-profile command reads the environment path from this variable.
  env.SATYRN_GRADER_VENV = graderVenv;

  enterShell = ''
    if [ -f ${lib.escapeShellArg "${caseWorkspace}/uv.lock"} ]; then
      (
        cd ${lib.escapeShellArg caseWorkspace} || exit 1
        UV_PROJECT_ENVIRONMENT=${lib.escapeShellArg graderVenv} \
          ${config.languages.python.uv.package}/bin/uv sync --frozen
      )
    else
      echo ${lib.escapeShellArg "satyrn-evals: skipped grader sync: the case workspace is absent: ${caseWorkspace}"} >&2
    fi
  '';
}
