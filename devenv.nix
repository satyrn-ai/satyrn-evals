{ config, pkgs, ... }:

{
  languages.python = {
    enable = true;
    package = pkgs.python314;
    uv.enable = true;
  };

  packages = with pkgs; [
    actionlint
    git
  ];

  # uv must use the interpreter that devenv pins. UV_PYTHON_DOWNLOADS=never
  # stops uv from downloading a second interpreter when a package asks for
  # another version.
  env.UV_PYTHON = "${config.languages.python.package}/bin/python3";
  env.UV_PYTHON_DOWNLOADS = "never";
}
