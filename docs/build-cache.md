# Update the build cache manually

Satyrn Evals stores build outputs in the public `satyrn-evals` Cachix cache.
Devenv downloads from this cache. CI uploads new Linux outputs after a
trusted build. macOS outputs use the manual steps below. Use this guide when a
supported machine must build and upload the pinned llama.cpp package manually.

The cache separates outputs by operating system and processor architecture. A
Linux build does not populate the macOS cache. An Intel Mac build does not
populate the Apple Silicon cache. Linux builds use CUDA. macOS builds use
Metal.

The cache is public for downloads. Do not put credentials, tokens, or personal
data in a build that you upload.

## Prerequisites

Install [Nix and devenv](https://devenv.sh/getting-started/) on the machine
that will build the package. Use an Apple Silicon Mac to update the macOS
arm64 variant.

In the [Cachix dashboard](https://app.cachix.org/), open the `satyrn-evals`
cache. Create an auth token with **Read and write** access. Give the token a
description such as `local macOS build`. Cachix shows the token only once.
Do not use the GitHub Actions secret for local development. Create a separate
token so that you can revoke it without stopping CI.

## Build the package

1. Clone the repository and select the revision that you intend to publish.

   ```bash
   git clone https://github.com/satyrn-ai/satyrn-evals.git
   cd satyrn-evals
   git switch main
   ```

   If you update the cache for a pull request, select its branch instead of
   `main`.

2. Enter the development shell.

   ```bash
   devenv shell
   ```

   The first cold build compiles llama.cpp. The shell also prepares the locked
   grader environment when the case workspace exists.

3. Print the version and make sure that it matches the pin.

   ```bash
   version="$(llama-server --version 2>&1)"
   printf '%s\n' "$version"
   printf '%s\n' "$version" | grep -q '9190 (b64739e'
   ```

   If the command returns a nonzero exit code, do not upload the package. The
   build does not match the pinned build `9190` and commit `b64739e`. When
   `src/satyrn_evals/SOURCE.json` names another pin, use its build number and
   commit in the `grep` pattern.

## Upload the package

1. Create a temporary Cachix configuration and authenticate the CLI inside
   the development shell.

   ```bash
   cachix_config_dir="$(mktemp -d)"
   cachix_config="$cachix_config_dir/cachix.dhall"
   cachix -c "$cachix_config" authtoken --stdin
   cachix -c "$cachix_config" doctor --cache satyrn-evals
   ```

   When `authtoken` reads standard input, paste the local token, press Enter,
   and press Ctrl-D. Do not put the token on the command line. This keeps it
   out of shell history and process arguments. The temporary configuration
   does not replace a token that you configured for another cache. Do not
   write the token in the repository or share it.

2. Upload llama.cpp and its runtime dependencies.

   ```bash
   llama_package="${SATYRN_LLAMA_SERVER%/bin/llama-server}"
   cachix -c "$cachix_config" push satyrn-evals "$llama_package"
   ```

   Cachix skips outputs that already exist in the cache or its upstream
   caches. A successful push returns exit code 0.

3. Remove the temporary configuration, which contains the local token.

   ```bash
   rm "$cachix_config"
   rmdir "$cachix_config_dir"
   ```

4. Revoke the local token in the Cachix dashboard when you no longer need it.

## Configure the cache on a multi-user Nix installation

The `devenv.nix` file sets `cachix.pull = [ "satyrn-evals" ];`. Devenv
supplies the cache URL and public key from `cachix.pull` at runtime. With the
default multi-user Nix configuration, the Nix daemon ignores the cache URL and
public key that a user without the required privileges passes.

Ask an administrator to add these lines to `/etc/nix/nix.conf`:

```text
extra-substituters = https://satyrn-evals.cachix.org
extra-trusted-public-keys = satyrn-evals.cachix.org-1:tc2chIjDTYEItkmdEfTC6uEpj5sZ7K2aVH11qRtcQ4s=
```

After you change `/etc/nix/nix.conf`, restart the Nix daemon. On a Linux
system that uses systemd, run:

```bash
sudo systemctl restart nix-daemon
```

If your system does not use systemd, use the restart procedure for your
platform.

Do not add your user to `trusted-users`. Users in `trusted-users` have privileges
comparable to root access. See the
[Nix manual](https://nix.dev/manual/nix/stable/command-ref/conf-file.html#conf-trusted-users).

## Make sure that the cache supplies the package

On another machine with the same operating system and processor architecture,
enter the development shell:

```bash
devenv shell
```

The output must contain `Downloading llama-cpp-b9190` instead of a llama.cpp
source build. A machine that already has the package in its local Nix store
does not download it again. Use another machine or a fresh CI runner for this
check. Do not delete local Nix store paths to force a download.
