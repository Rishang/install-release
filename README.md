<p align="center">
  <img src="./.github/images/banner.png" alt="Install Release — easily install any release" width="100%" />
</p>
<p align="center">
  <em>CLI to install any CLI</em>
  <br><br>
  <a href="https://shields.io/">
    <img src="https://img.shields.io/badge/Python-3.10_to_3.15-xx.svg" alt="Python Version" />
  </a>
  <a href="https://pepy.tech/project/install-release">
    <img src="https://static.pepy.tech/personalized-badge/install-release?period=total&units=international_system&left_color=black&right_color=orange&left_text=Downloads" alt="Downloads" />
  </a>
</p>

<br>




**Install Release** gives you the `ir` command to install and keep single-binary CLI tools updated on Linux, macOS, and WSL. It works with GitHub, GitLab, and Forgejo-powered Codeberg releases, and supports mise/aqua registry entries and Docker images.

This can be any tool you want to install, which is pre-compiled for your device and present on a supported provider.


<a href="#getting-started"><img src=".github/images/demo.gif" alt="ir CLI demo: install gron from GitHub, glab from GitLab and terraform from the mise registry, list and remove tools" width="100%" /></a>

> INFO: It's mainly for installing tools that are not directly available officially by package managers like `apt, yum, pacman, brew` etc.

<p align="center">
  <img src=".github/images/flow.png" alt="How it works" width="800">
</p>

## Highlights

#### [GitHub, GitLab, and Codeberg releases](#install-tool-from-github-gitlab-and-codeberg-releases-)

`ir` is mainly built for installing CLI tools straight from GitHub, GitLab, or Codeberg releases. Codeberg support uses its Forgejo-compatible API. Give `ir` a repository URL, and it finds the right release asset for your system.

```bash
# Install from GitHub
ir get https://github.com/denoland/deno

# Install from GitLab
ir get https://gitlab.com/gitlab-org/cli -n glab

# Install from Codeberg (Forgejo)
ir get https://codeberg.org/forgejo/forgejo

# Install from a self-hosted GitLab or Forgejo instance
ir get gitlab@gitlab.example.com/group/subgroup/mytool
ir get forgejo@git.example.com/owner/mytool
```

#### [Package mode (`--pkg`)](#install-as-system-package-debrpmappimage-)

Some tools ship better as `.deb`, `.rpm`, or `AppImage` packages. Use `--pkg` when you want `ir` to install that package instead of picking a standalone binary.

```bash
# Install any package from GitHub releases
ir get https://github.com/redis/RedisInsight --pkg
```

#### Extra providers

- [mise/aqua](#install-tool-via-mise-registry-): Install tools from registry metadata.

```bash
# Install from mise/aqua registry
ir get mise@terraform
```

- [Docker](#install-docker-image-as-a-cli-tool-): Run container images like local CLIs.

```bash
# Install from Docker image (with custom name)
ir get docker@mcr.microsoft.com/azure-cli -n az
```
<!-- Table of content -->

## Table of Contents 📚

- [Highlights](#highlights)
- [Getting started ⚡](#getting-started)
  - [Installation](#installation)
  - [Manage your tools](#manage-your-tools)
- [Example usage `ir --help` 💡](#example-usage-ir---help-)
  - [Install completion for cli 🎠](#install-completion-for-cli-)
  - [Install tool from GitHub, GitLab, and Codeberg releases 🌈](#install-tool-from-github-gitlab-and-codeberg-releases-)
    - [Self-hosted GitLab and Forgejo instances 🏠](#self-hosted-gitlab-and-forgejo-instances-)
    - [Install as system package (deb/rpm/appimage) 📦](#install-as-system-package-debrpmappimage-)
  - [Install tool via mise registry 🧩](#install-tool-via-mise-registry-)
  - [Install Docker image as a CLI tool 🐳](#install-docker-image-as-a-cli-tool-)
  - [Install specific release asset from GitHub, GitLab, or Codeberg releases 🔦](#install-specific-release-asset-from-github-gitlab-or-codeberg-releases-)
    - [Method 1: Interactive Selection (Recommended)](#method-1-interactive-selection-recommended)
    - [Method 2: Command-line Flag](#method-2-command-line-flag)
  - [List installed tools 📋](#list-installed-tools-)
  - [Show info about an installed tool ℹ️](#show-info-about-an-installed-tool-️)
  - [Remove installed release ❌](#remove-installed-release-)
  - [Update all previously installed tools to the latest version 🕶](#update-all-previously-installed-tools-to-the-latest-version-)
    - [Update a specific installed tool](#update-a-specific-installed-tool)
    - [Update installed system packages 📦](#update-installed-system-packages-)
  - [Pull state templates for installing tools 📄](#pull-state-templates-for-installing-tools-)
  - [Hold Update to specific installed tool ✋](#hold-update-to-specific-installed-tool-)
  - [Configure tool installation path 🗂️](#configure-tool-installation-path)
  - [Configure updates for pre-release versions 🔌](#configure-updates-for-pre-release-versions-)
  - [Configure provider tokens for higher rate limits 🔑](#configure-provider-tokens-for-higher-rate-limits-)


## Getting started



### Installation

#### Option 1: Standalone binary (recommended)

One-line install (Linux x86_64/aarch64, macOS Apple Silicon/Intel) — detects your platform, installs `ir` into `~/bin` and prints the PATH setup for your shell:

```bash
curl -fsSL https://raw.githubusercontent.com/Rishang/install-release/main/install.sh | bash
```

Or do it manually: download the latest binary for your platform from [GitHub Releases](https://github.com/Rishang/install-release/releases) — no Python required.
Assets are named `install-release-<os>-<arch>`: `linux-x86_64`, `linux-aarch64`, `darwin-aarch64` (Apple Silicon) and `darwin-x86_64` (Intel).

Requires [libmagic](https://github.com/ahupp/python-magic#installation) as a runtime dependency.

```bash
# Linux x86_64
mkdir -p ~/bin
curl -Lo ~/bin/ir https://github.com/Rishang/install-release/releases/latest/download/install-release-linux-x86_64
chmod +x ~/bin/ir

# Register it under the name `ir` so `ir upgrade` updates ~/bin/ir
# (otherwise upgrades go to ~/bin/install-release instead)
~/bin/ir get https://github.com/Rishang/install-release -n ir

# Bash
# echo 'export PATH="$HOME/bin:$PATH"' >> ~/.bashrc 

# Zsh
# echo 'export PATH="$HOME/bin:$PATH"' >> ~/.zshrc 

# Fish
# echo 'set -gx PATH $HOME/bin $PATH' >> ~/.config/fish/config.fish 
```

> **Note:** If you already ran `ir upgrade` before registering with `-n ir`, a stale `install-release` entry may exist. Remove it with `ir rm install-release` to avoid duplicate rows in `ir ls` and double upgrades.

#### Option 2: pip install

**Prerequisites:**

- Python 3.10 or higher
- pip
- [libmagic](https://github.com/ahupp/python-magic#installation)

```bash
pip install -U install-release
```

---

**Set up the PATH for shell (e.g. ~/.bashrc or ~/.zshrc):**

Tools installed via `ir` will be installed to `~/bin` by default. 

```bash
export PATH="$HOME/bin:$PATH" 
```

If you want to change the installation path, you can use the `ir config --path <path>` flag.

---

### Manage your tools

Example: Installing [deno (Rust-based JavaScript runtime)](https://github.com/denoland/deno) directly from its GitHub releases:

```bash
# Usage: ir get [GITHUB-URL or GITLAB-URL or CODEBERG-URL or gitlab@<HOST>/<OWNER>/<REPO>
#                or forgejo@<HOST>/<OWNER>/<REPO> or mise@<TOOL> or docker@<IMAGE-URI>]

# GitHub URL
❯ ir get https://github.com/denoland/deno

# mise registry
❯ ir get mise@terraform

# Docker image with latest tag
❯ ir get docker@hashicorp/terraform:latest
```

Verify the installation:

```bash
❯ which deno
~/bin/deno

❯ deno --version
deno 1.46.3 ...
```

Once installed, you can manage your tools with these simple commands:

- **List**: `ir ls` — See all installed tools and versions.
- **Update**: `ir upgrade` — Upgrade all installed tools to their latest releases, or use `ir upgrade <name>` for a specific tool.
- **Remove**: `ir rm deno` — Remove a tool from your system.

For more details, check the [Table of Contents](#table-of-contents-).


## Example usage `ir --help` 💡

```
# Help page

❯ ir --help
Usage: ir [OPTIONS] COMMAND [ARGS]...

  GitHub / GitLab / Codeberg / Mise / Docker release installer based on your system (Linux/MacOS).

Options:
  --install-completion   Install completion for the current shell.
  --show-completion      Show completion for the current shell, to copy it or customize the installation.
  --help                 Show this message and exit.

Commands:
  get      | Install CLI tool from GitHub/GitLab/Codeberg releases, mise registry or Docker image
  upgrade  | Upgrade all installed CLI tools from their repositories
  ls       | List all installed CLI tools
  info     | Show info about an installed CLI tool
  rm       | Remove any installed CLI tool
  config   | Set configs for Install-Release
  state    | Show the current stored state of Install-Release
  pull     | Install tools from the remote install-release state URL
  hold     | Keep an installed CLI tool's updates on hold.
  me       | Update the Install-Release tool.
```

For sub-command help use: `ir <sub-command> --help`

Example: `ir get --help`

#### Install completion for cli 🎠

```bash
# ir --install-completion [SHELL: bash|zsh|fish|powershell]
# Example for zsh:
ir --install-completion zsh
```

#### Install tool from GitHub, GitLab, and Codeberg releases 🌈

Use a repository URL in one of these forms:

```text
https://github.com/<owner>/<repo>
https://gitlab.com/<owner>/<repo>
https://codeberg.org/<owner>/<repo>
```

Codeberg is powered by Forgejo, so `ir` accesses Codeberg releases through the Forgejo-compatible API. Codeberg tools are recorded in `ir`'s state and can be managed with `ir ls`, `ir info`, `ir upgrade`, and `ir rm` like tools from GitHub and GitLab.

##### Self-hosted GitLab and Forgejo instances 🏠

Self-hosted instances are addressed with a provider prefix, which tells `ir` which API the domain speaks (https is assumed):

```text
gitlab@<host>/<owner>/<repo>
forgejo@<host>/<owner>/<repo>
```

```bash
# Self-hosted GitLab (GitLab subgroups are supported)
❯ ir get gitlab@gitlab.example.com/group/subgroup/mytool

# Self-hosted Forgejo / Gitea
❯ ir get forgejo@git.example.com/owner/mytool
```

Self-hosted tools are recorded in state under their prefixed form, so `ir ls`, `ir info`, `ir upgrade`, and `ir rm` work on them like any other tool. See [provider tokens](#configure-provider-tokens-for-higher-rate-limits-) for authenticating against a private instance.

GitHub example:

```bash
❯ ir get "https://github.com/ahmetb/kubectx"

📑 Repo     : ahmetb/kubectx
🌟 Stars    : 13295
✨ Language : Go
🔥 Title    : Faster way to switch between clusters and namespaces in kubectl

                    📦 Available Assets for kubectx
┏━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━┓
┃ Asset ID ┃ Filename                           ┃ Size (MB) ┃ Downloads ┃
┡━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━┩
│ 1        │ kubectx_v0.9.4_linux_x86_64.tar.gz │ 1.0       │ 43811     │
└──────────┴────────────────────────────────────┴───────────┴───────────┘

                              🚀 Install: kubectx
┏━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━┓
┃ Name    ┃ Selected Item                      ┃ Version ┃ Size Mb ┃ Downloads ┃
┡━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━┩
│ kubectx │ kubectx_v0.9.4_linux_x86_64.tar.gz │ v0.9.4  │ 1.0     │ 43811     │
└─────────┴────────────────────────────────────┴─────────┴─────────┴───────────┘
Install selected tool? [Y/n/ Asset ID]: y
 INFO     Downloaded: 'kubectx_v0.9.4_linux_x86_64.tar.gz' at /tmp/dn_kubectx_ph6i7dmk                                                               utils.py:159
 INFO     install /tmp/dn_kubectx_ph6i7dmk/kubectx /home/noobi/bin/kubectx                                                                  core.py:132
 INFO     Installed: kubectx
```

```
# checking if kubectx is installed
❯ which kubectx
/home/noobi/bin/kubectx

❯ kubectx --version
0.9.4
```

##### Install as system package (deb/rpm/appimage) 📦

If the release asset files provide a package file for your system, you can install tools as a system package (deb/rpm/appimage) instead of a standalone binary by using the `--pkg` flag.

This is useful for tools that provide `.deb`, `.rpm` or `appimage` releases that might need other system package dependencies to work.

```bash
# Example installation of RedisInsight, a dashboard to manage Redis
❯ ir get https://github.com/redis/RedisInsight --pkg
```

#### Install tool via mise registry 🧩

Some tools (like Terraform, Packer, etc.) don't publish platform-specific binaries on GitHub releases — they host their own download URLs instead. For these tools, `ir` can resolve the correct download URL via the [mise](https://mise.jdx.dev/) / [aqua](https://aquaproj.github.io/) registry using the `mise@` prefix.

```bash
# Usage: ir get mise@<tool-name>
❯ ir get mise@terraform

# Install a specific version (inline or via --tag)
❯ ir get mise@terraform:v1.12.0
❯ ir get mise@terraform -t v1.12.0
```

> **Note:** Installing a specific version (`-t` / `--tag`, or `mise@<tool>:<version>`) puts the tool on hold, so `ir upgrade` skips it. Run `ir hold --unset <name>` to get updates again.

```
                     Install terraform (via mise/aqua)
┏━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Tool      ┃ Version  ┃ File                     ┃ URL                              ┃
┡━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ terraform │ v1.12.0  │ terraform_1.12.0_linu... │ https://releases.hashicorp.c...  │
└───────────┴──────────┴──────────────────────────┴──────────────────────────────────┘
Install selected tool? [Y/n]: y
```

Tools installed via `mise@` are also tracked by `ir ls` and upgraded with `ir upgrade` just like GitHub/GitLab tools.

> **Note:** The mise provider currently only supports tools with **HTTP-based** download URLs in the aqua registry. Tools that use `github_release` type assets should be installed directly via their GitHub URL (`ir get <github-url>`) instead.

#### Install Docker image as a CLI tool 🐳

`ir` can wrap any Docker image as a local CLI tool using the `docker@` prefix. It pulls the image, detects its entrypoint, and writes an executable wrapper script to `~/bin/<toolname>` that proxies all invocations through `docker run`.

```bash
# Usage: ir get docker@<image>[:<tag>]
❯ ir get docker@hashicorp/terraform

# Install a specific tag (inline or via --tag)
❯ ir get docker@hashicorp/terraform:1.7.0
❯ ir get docker@hashicorp/terraform -t 1.7.0

# Custom tool name
❯ ir get docker@mcr.microsoft.com/azure-cli -n az

# Pass extra docker run options (e.g. volume mounts, env vars)
❯ ir get docker@alpine:latest -n alpine --docker-opts "-v $HOME/data:/data"
```

```
         Install terraform (via Docker)
┏━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┓
┃ Tool      ┃ Image                 ┃ Tag    ┃
┡━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━┩
│ terraform │ hashicorp/terraform   │ latest │
└───────────┴───────────────────────┴────────┘
Install selected tool? [Y/n]: y
```

- **Latest tags** (`latest`) are checked for updates via digest comparison during `ir upgrade` — only re-pulled when the remote image has changed.
- **Pinned tags** (e.g. `1.7.0`) are held from auto-upgrade (`ir upgrade --force` does not touch them); re-run `ir get docker@<image>:<tag>` to re-pull.
- The wrapper mounts the current directory into the container at `/tmp/cmd`, so the tool sees your local files.
- **Extra Docker options (`--docker-opts`)**: You can pass additional flags to `docker run` (e.g. `-v` volume mounts or `-e` environment variables) via `--docker-opts`.
  - The value is inserted into the `/bin/sh` wrapper as-is, so it's raw shell (paths with spaces must be quoted).
  - The options are persisted in state and reused on `ir upgrade`.
  - Re-running `ir get` without `--docker-opts` preserves the previously saved options. To clear them, pass an explicit empty string (`--docker-opts ""`).

### Install specific release asset from GitHub, GitLab, or Codeberg releases 🔦

In rare cases where install-release does not automatically find the correct release file for your system, you can manually specify the release file name. There are two ways to do this:

##### Method 1: Interactive Selection (Recommended)

During the installation prompt, review the available release assets and type the asset ID you want to install:

```bash
❯ ir get https://github.com/ekzhang/bore

📑 Repo     : ekzhang/bore
🌟 Stars    : 8234
✨ Language : Rust
🔥 Title    : A simple CLI tool for making tunnels to localhost

                    📦 Available Assets for bore
┏━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━┓
┃ Asset ID ┃ Filename                                        ┃ Size (MB) ┃ Downloads ┃
┡━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━┩
│ 1        │ bore-v0.4.0-x86_64-unknown-linux-musl.tar.gz    │ 1.2       │ 1523      │
│ 2        │ bore-v0.4.0-x86_64-unknown-linux-gnu.rpm        │ 1.3       │ 845       │
│ 3        │ bore-v0.4.0-x86_64-unknown-linux-gnu.tar.gz     │ 1.1       │ 234       │
│ 4        │ bore-v0.4.0-x86_64-apple-darwin.dmg             │ 1.2       │ 456       │
│ 5        │ bore-v0.4.0-x86_64-apple-darwin.tar.gz          │ 1.2       │ 1523      │
└──────────┴─────────────────────────────────────────────────┴───────────┴───────────┘

                              🚀 Install: bore
┏━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━┓
┃ Name ┃ Selected Item                            ┃ Version ┃ Size Mb ┃ Downloads ┃
┡━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━┩
│ bore │ bore-v0.4.0-x86_64-unknown-linux-musl... │ v0.4.0  │ 1.2     │ 1523      │
└──────┴──────────────────────────────────────────┴─────────┴─────────┴───────────┘

Path: /home/noobi/bin
Install selected tool? [Y/n/ Asset ID]: 3
```

The tool will automatically parse the selected filename into keywords and store them for future upgrades.

##### Method 2: Command-line Flag

You can also specify the release file name directly using the `-f` / `--file` flag:

```bash
❯ ir get [GITHUB-URL or GITLAB-URL or CODEBERG-URL] -f [release asset filename]
```

Example: Installing the bore tool from GitHub with the release file name `bore-v0.4.0-arm-unknown-linux-musleabi.tar.gz`. Here, the keywords generated are: `bore, arm, linux, musleabi, tar`

```bash
❯ ir get https://github.com/ekzhang/bore -f bore-v0.4.0-arm-unknown-linux-musleabi.tar.gz
```

**How it works:**
- The tool parses the release file name into keywords (removing version numbers and the last file extension)
- These keywords are stored in the state file to match the correct release file during future tool upgrades
- This ensures consistent upgrades to the same release variant

> Note: If `install-release` fails to identify the correct release package for your system, please raise a GitHub issue to help improve the tool.

#### List installed tools 📋

```bash
❯ ir ls

                       Installed tools
┏━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Name      ┃ Version ┃ Url                                  ┃
┡━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ terrascan │ v1.15.2 │ https://github.com/tenable/terrascan │
│ gron      │ v0.7.1  │ https://github.com/tomnomnom/gron    │
│ kubectx   │ v0.9.4  │ https://github.com/ahmetb/kubectx    │
└───────────┴─────────┴──────────────────────────────────────┘
```

#### Show info about an installed tool ℹ️

```bash
❯ ir info kubectx

                Info: kubectx
┏━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Name    ┃ Description                            ┃ Url                              ┃
┡━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ kubectx │ Faster way to switch between clusters  │ https://github.com/ahmetb/kubectx │
│         │ and namespaces in kubectl              │                                  │
└─────────┴────────────────────────────────────────┴──────────────────────────────────┘
```

#### Remove installed release ❌

```bash
# Remove installed release

❯ ir rm gron

INFO     Removed: gron
```

#### Update all previously installed tools to the latest version 🕶
    
```bash
❯ ir upgrade

Fetching: https://github.com/tenable/terrascan#terrascan
Fetching: https://github.com/ahmetb/kubectx#kubectx

Following tools will be upgraded:

terrascan

Upgrade these tools (Y/n): y

Updating: terrascan, v1.15.0 => v1.15.2
 INFO     Downloaded: 'terrascan_1.15.2_Linux_x86_64.tar.gz' at /tmp/dn_terrascan_0as71a6v
 INFO     install /tmp/dn_terrascan_0as71a6v/terrascan ~/bin/terrascan
 INFO     Installed: terrascan

Progress... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100% 0:00:00
```
    
##### Update a specific installed tool

To upgrade only one installed tool, provide its name:

```bash
❯ ir upgrade zen
```

##### Update installed system packages 📦
    
If you have tools installed as packages (deb/rpm/appimage), `ir upgrade` first asks to upgrade binaries (press Enter for yes), and once those are done it asks separately whether to upgrade the pending packages (sudo is asked for deb/rpm packages only; AppImages install without it). To upgrade only packages, run:
    
```bash
❯ ir upgrade --pkg
```
    
This will prompt for sudo permissions when deb/rpm packages need upgrading.

#### Pull state templates for installing tools 📄

You can push your state to somewhere like GitHub and use it on any other device to sync the tools installed via ir.

```bash
❯ ir pull --url https://raw.githubusercontent.com/Rishang/dotFiles/main/templates/install-release/state.json
```

#### Hold Update to specific installed tool ✋

In case you want to hold an update for a specific tool, you can use the `hold {tool-name}` command which will pause updates for that tool.

Example: Keep tool named [k9s](https://github.com/derailed/k9s) update on hold:

```bash
❯ ir hold k9s
 INFO     Update on hold for, k9s to True
```

You can list tools on hold updates by using the `ls --hold` command:

```bash
❯ ir ls --hold
             Installed tools kept on hold
┏━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Name ┃ Version ┃ Url                               ┃
┡━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ k9s  │ v0.26.7 │ https://github.com/derailed/k9s   │
└──────┴─────────┴───────────────────────────────────┘
```

In case you want to remove the update hold for a specific tool, you can use the `hold --unset {tool-name}` command:

```
❯ ir hold --unset k9s
 INFO     Update on hold for, k9s to False
```

#### Configure tool installation path

```bash
❯ ir config --path ~/.local/bin

INFO   Updated path to:  ~/.local/bin
INFO   Done
```

#### Configure updates for pre-release versions 🔌

This is useful when you want to install pre-release versions of tools like beta or alpha releases. By default, it is set to `False`, in which case it will only check for the latest stable release.

```bash
❯ ir config --pre-release

# Turn it off again
❯ ir config --no-pre-release
```

#### Configure provider tokens for higher rate limits 🔑

> For GitHub:

```bash
❯ ir config --github-token [your github token]

INFO: Updated GitHub token
INFO: Done.
```

> For GitLab:

```bash
❯ ir config --gitlab-token [your gitlab token]

INFO: Updated GitLab token for gitlab.com
INFO: Done.
```

> For Codeberg/Forgejo:

Use a Codeberg access token when authenticated API access or a higher rate limit is needed.

```bash
❯ ir config --codeberg-token [your codeberg token]

INFO: Updated Codeberg/Forgejo token for codeberg.org
INFO: Done.
```

> For self-hosted instances:

GitLab and Forgejo tokens are stored per host, so a private instance's token is never sent to the public one. Add `--host` to write the token for a specific instance; without it, `--gitlab-token` targets `gitlab.com` and `--codeberg-token` targets `codeberg.org`.

```bash
❯ ir config --gitlab-token [your token] --host gitlab.example.com

INFO: Updated GitLab token for gitlab.example.com
INFO: Done.
```

Hosts are registered automatically the first time you install from them, so `ir config --host` only needs a token when the instance requires authentication.

> Upgrading from an earlier version:

Older versions stored a single token string per provider. On first run, `ir` converts it to the per-host form and keeps your existing token under `gitlab.com` / `codeberg.org` — no action needed, you will just see a one-time warning:

```text
WARNING  Config format changed: 'gitlab_token' is now a per-host map; migrated your token to host 'gitlab.com'.
```

## `install.sh` packages

Select `install.sh` during `ir get` to install or upgrade script-based tools. `ir rm` runs `uninstall.sh` only if the repository ships one; otherwise it warns and removes only `ir` state.

Use `-f install.sh` to force installing via a repository's `install.sh` script. The script decides which version it installs. Many always install the latest, even when you pass `-t`.
