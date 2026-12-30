#!/usr/bin/env bash

set -euo pipefail

readonly REPO=/root/satyrn-evals
readonly PROFILES=/root/satyrn-evals-profiles
readonly RUN_ROOT=/root/satyrn-evals-runs
readonly MODEL_PATH=/root/models/Qwen3.8-27B-Q4_K_M.gguf
readonly MODEL_PARTIAL="${MODEL_PATH}.partial"
readonly MODEL_SHA256=e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520
readonly SERVER_REVISION='version: 9190 (b64739ea393b3c9d07cc9907e0a611f707838051)'

usage() {
  echo 'Usage: vast_ai_remote.sh setup | run --runs <positive-int>' >&2
  exit 2
}

load_nix() {
  export PATH="/root/.nix-profile/bin:/nix/var/nix/profiles/default/bin:$PATH"
  if [[ -f /nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh ]]; then
    # shellcheck disable=SC1091
    . /nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh
  fi
}

ensure_cgroup() {
  local filesystem
  filesystem=$(stat -fc %T /sys/fs/cgroup)
  if [[ "$filesystem" != cgroup2fs ]] || [[ ! -w /sys/fs/cgroup ]]; then
    echo 'Nono needs a writable cgroup v2 filesystem at /sys/fs/cgroup.' >&2
    echo 'Select a different Vast AI offer.' >&2
    return 1
  fi
}

install_tools() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y ca-certificates curl git xz-utils

  if ! command -v nix >/dev/null 2>&1; then
    curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install |
      sh -s -- --daemon
    load_nix
  fi

  if ! command -v devenv >/dev/null 2>&1; then
    nix-env --install --attr devenv \
      -f https://github.com/NixOS/nixpkgs/tarball/nixpkgs-unstable
  fi

  nix --version
  devenv version
}

install_repository() {
  if [[ ! -d "$REPO/.git" ]]; then
    git clone https://github.com/satyrn-ai/satyrn-evals.git "$REPO"
  else
    git -C "$REPO" fetch origin main
    git -C "$REPO" checkout main
    git -C "$REPO" pull --ff-only origin main
  fi

  cd "$REPO"
  devenv shell -- bash -c 'uv sync --frozen && uv run --frozen prek install'
}

ensure_cuda() {
  test -f /usr/lib/x86_64-linux-gnu/libcuda.so.1
  mkdir -p /run/opengl-driver/lib
  ln -sfn /usr/lib/x86_64-linux-gnu/libcuda.so.1 \
    /run/opengl-driver/lib/libcuda.so.1
}

model_checksum() {
  local path=$1
  printf '%s  %s\n' "$MODEL_SHA256" "$path" | sha256sum -c --status
}

download_fresh_model() {
  rm -f "$MODEL_PARTIAL"
  curl -fL --retry 5 --retry-delay 5 \
    --output "$MODEL_PARTIAL" \
    https://huggingface.co/lmstudio-community/Qwen3.8-27B-GGUF/resolve/main/Qwen3.8-27B-Q4_K_M.gguf
}

install_model() {
  mkdir -p /root/models
  if [[ -f "$MODEL_PATH" ]] && model_checksum "$MODEL_PATH"; then
    rm -f "$MODEL_PARTIAL"
  else
    rm -f "$MODEL_PATH"
    if [[ -f "$MODEL_PARTIAL" ]] && model_checksum "$MODEL_PARTIAL"; then
      mv "$MODEL_PARTIAL" "$MODEL_PATH"
    else
      if ! curl -fL --retry 5 --retry-delay 5 --continue-at - \
        --output "$MODEL_PARTIAL" \
        https://huggingface.co/lmstudio-community/Qwen3.8-27B-GGUF/resolve/main/Qwen3.8-27B-Q4_K_M.gguf; then
        download_fresh_model
      fi
      if ! model_checksum "$MODEL_PARTIAL"; then
        download_fresh_model
      fi
      model_checksum "$MODEL_PARTIAL"
      mv "$MODEL_PARTIAL" "$MODEL_PATH"
    fi
  fi
  printf '%s  %s\n' "$MODEL_SHA256" "$MODEL_PATH" | sha256sum -c
}

generate_profiles() {
  cd "$REPO"
  mkdir -p "$PROFILES"
  devenv shell -- uv run --frozen satyrn-evals host-profile \
    --output "$PROFILES/host-profile.json"
  devenv shell -- uv run --frozen satyrn-evals model-profile \
    --model-id qwen3.8-27b \
    --model-path "$MODEL_PATH" \
    --model-sha256 "$MODEL_SHA256" \
    --context-window 32768 \
    --output "$PROFILES/qwen3.8-27b.json"
}

qualify_case() {
  cd "$REPO"
  devenv shell -- uv run --frozen satyrn-evals qualify \
    --case agentclinic-01-home-page \
    --host-profile "$PROFILES/host-profile.json"
}

setup() {
  load_nix
  ensure_cgroup
  install_tools
  install_repository
  ensure_cuda
  cd "$REPO"
  devenv shell -- llama-server --version 2>&1 | grep -F "$SERVER_REVISION"
  install_model
  generate_profiles
  qualify_case
}

run_trials() {
  local runs=$1
  for path in \
    "$REPO/devenv.nix" \
    "$PROFILES/host-profile.json" \
    "$PROFILES/qwen3.8-27b.json" \
    "$MODEL_PATH"; do
    if [[ ! -f "$path" ]]; then
      echo "Missing setup artifact: $path" >&2
      exit 1
    fi
  done

  load_nix
  ensure_cgroup
  ensure_cuda
  cd "$REPO"
  devenv shell -- uv run --frozen satyrn-evals run \
    --case agentclinic-01-home-page \
    --provider nono \
    --host-profile "$PROFILES/host-profile.json" \
    --model-profile "$PROFILES/qwen3.8-27b.json" \
    --run-root "$RUN_ROOT" \
    --runs "$runs"
}

case "${1:-}" in
  setup)
    [[ $# -eq 1 ]] || usage
    setup
    ;;
  run)
    [[ $# -eq 3 && $2 == --runs && $3 =~ ^[1-9][0-9]*$ ]] || usage
    run_trials "$3"
    ;;
  *)
    usage
    ;;
esac
