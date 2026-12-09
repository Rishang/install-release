import logging
import os
import sys

import typer

from InstallRelease.cli_interact import (
    cache_config,
    config,
    get_info,
    hold,
    install_release_version,
    list_install,
    pull_state,
    remove,
    show_state,
)
from InstallRelease.cli_interact import (
    get as _get,
)
from InstallRelease.cli_interact import (
    upgrade as _upgrade,
)
from InstallRelease.schemas import CODEBERG_HOST, GITLAB_HOST
from InstallRelease.utils import logger, pprint


def see_help(arg: str = ""):
    pprint(
        f"This command requires arguments, use [yellow]{arg} --help[reset] to see them"
    )
    exit(1)


# cli debug type alias
__optionDebug = typer.Option(False, "--verbose", "-v", help="Enable verbose mode.")
__optionQuiet = typer.Option(False, "--quiet", "-q", help="Enable quiet mode.")
__optionForce = typer.Option(False, "--force", "-F", help="Enable force mode.")
__optionSkipPrompt = typer.Option(
    False, "--yes", "-y", help="Skip confirmation (y/n) prompt."
)


def setLogger(quite: bool | None = None, debug: bool | None = None) -> None:
    """Set logger level based on verbosity options

    Args:
        quite: Enable quiet mode (fewer messages)
        debug: Enable debug mode (more messages)
    """
    if debug:
        logger.setLevel(logging.DEBUG)
    elif quite:
        logger.setLevel(logging.ERROR)


if os.environ.get("IR_DEBUG", "").lower() == "true":
    setLogger(debug=True)

app = typer.Typer(
    help="GitHub / GitLab / Codeberg / Mise / Docker release installer based on your system (Linux/MacOS). Repo: https://github.com/Rishang/install-release",
    pretty_exceptions_enable=False,
)


@app.command()
def get(
    debug: bool = __optionDebug,
    quiet: bool = __optionQuiet,
    url: str = typer.Argument(
        None,
        help=(
            "GitHub/GitLab/Codeberg URL, gitlab@<host>/<owner>/<repo>, "
            "forgejo@<host>/<owner>/<repo>, mise@<tool>, or docker@<image>"
        ),
    ),
    tag_name: str = typer.Option(
        "", "-t", "--tag", help="Select a specific release version."
    ),
    asset_file: str = typer.Option(
        "", "-f", "--file", help="Select a specific release asset filename."
    ),
    regex: str = typer.Option(
        "", "-r", "--regex", help="Filter release assets using a regular expression."
    ),
    name: str = typer.Option(
        "",
        "-n",
        "--name",
        help="Custom name to save the tool as.",
    ),
    approve: bool = typer.Option(False, "-y", help="Approve without prompt."),
    pkg: bool = typer.Option(
        False, "--pkg", help="Install as OS package (deb/rpm/appimage)."
    ),
    docker_opts: str | None = typer.Option(
        None, "--docker-opts", help="Extra options to pass to the docker run command."
    ),
):
    """
    | Install CLI tool from GitHub/GitLab/Codeberg releases, mise registry or Docker image
    """

    setLogger(quiet, debug)
    if url is None or url == "":
        see_help("get")

    # Allow inline version: mise@terraform:v1.12.0 or docker@image:tag
    for prefix in ("mise@", "docker@"):
        if url.startswith(prefix) and ":" in url[len(prefix) :] and not tag_name:
            url, tag_name = url.rsplit(":", 1)
            break

    _get(
        url,
        version=tag_name,
        asset_file=asset_file,
        regex=regex,
        prompt=not approve,
        name=name,
        pkg=pkg,
        hold=bool(tag_name),
        docker_opts=docker_opts,
    )


@app.command()
def upgrade(
    name: str | None = typer.Argument(
        None, help="Name of a specific installed tool to upgrade."
    ),
    debug: bool = __optionDebug,
    quiet: bool = __optionQuiet,
    force: bool = __optionForce,
    skip_prompt: bool = __optionSkipPrompt,
    pkg: bool = typer.Option(
        False,
        "--pkg",
        help="Upgrade only packages (not binaries).",
    ),
):
    """
    | Upgrade all installed CLI tools from their repositories
    """
    setLogger(quiet, debug)
    _upgrade(name=name, force=force, skip_prompt=skip_prompt, packages_only=pkg)


@app.command()
def ls(
    hold: bool = typer.Option(
        False,
        "--hold",
        help="List tools that are kept on hold.",
    ),
    as_json: bool = typer.Option(
        False,
        "--json",
        help="Print installed tools as JSON for scripting.",
    ),
):
    """
    | List all installed CLI tools
    """
    list_install(hold_update=hold, as_json=as_json)


@app.command()
def info(
    name: str = typer.Argument(..., help="CLI command name"),
):
    """
    | Show info about an installed CLI tool
    """
    get_info(name)


@app.command()
def rm(
    name: str = typer.Argument(None, help="name of installed tool to remove"),
    debug: bool = __optionDebug,
):
    """
    | Remove any installed CLI tool
    """
    setLogger(debug=debug)

    remove(name)


@app.command(name="config")
def _config(
    debug: bool = __optionDebug,
    github_token: str = typer.Option(
        "",
        "--github-token",
        help="Set your GitHub token to solve API rate-limiting issues.",
    ),
    gitlab_token: str = typer.Option(
        "",
        "--gitlab-token",
        help="Set your GitLab token to solve API rate-limiting issues.",
    ),
    codeberg_token: str = typer.Option(
        "",
        "--codeberg-token",
        help="Set your Codeberg/Forgejo token to solve API rate-limiting issues.",
    ),
    host: str = typer.Option(
        "",
        "--host",
        help="Host the GitLab/Codeberg token belongs to, for self-hosted instances.",
    ),
    path: str = typer.Option(
        "",
        "--path",
        help="Set install path.",
    ),
    pre_release: bool | None = typer.Option(
        None,
        "--pre-release/--no-pre-release",
        help="Include pre-releases when checking for updates.",
    ),
):
    """
    | Set configs for Install-Release
    """

    setLogger(debug=debug)

    logger.info(f"Loading config: {cache_config.state_file}")

    if github_token != "":
        config.token = github_token
        logger.info("Updated GitHub token")
    if gitlab_token != "":
        gitlab_host = host or GITLAB_HOST
        config.gitlab_token[gitlab_host] = gitlab_token
        logger.info(f"Updated GitLab token for {gitlab_host}")
    if codeberg_token != "":
        forgejo_host = host or CODEBERG_HOST
        config.codeberg_token[forgejo_host] = codeberg_token
        logger.info(f"Updated Codeberg/Forgejo token for {forgejo_host}")
    if path != "":
        config.path = path
        logger.info(f"Updated path to {path}")

    if pre_release is not None:
        config.pre_release = pre_release
        logger.info(f"Updated pre-release to {pre_release}")

    cache_config.save()
    logger.info("Done.")


@app.command()
def state(debug: bool = __optionDebug):
    """
    | Show the current stored state of Install-Release
    """
    setLogger(debug=debug)
    show_state()


@app.command()
def pull(
    debug: bool = __optionDebug,
    url: str = typer.Option(
        "",
        "--url",
        help="Install tools from a remote state URL.",
    ),
    override: bool = typer.Option(
        False,
        "-O",
        help="Override local tool version with remote install-release state version.",
    ),
):
    """
    | Install tools from the remote install-release state URL
    """
    setLogger(debug=debug)

    if url is None or url == "":
        see_help("pull")

    pull_state(url, override)


@app.command(name="hold")
def _hold(
    name: str = typer.Argument(
        None, help="Name of CLI tool for which updates will be kept on hold."
    ),
    unset: bool = typer.Option(False, "--unset", help="Remove from hold."),
):
    """
    | Keep an installed CLI tool's updates on hold.
    """
    hold(name, hold_update=not unset)


@app.command(name="me")
def me(
    update: bool = typer.Option(
        False, "--upgrade", "-U", help="Update the Install-Release tool."
    ),
    version: bool = typer.Option(
        False, "--version", help="Print version of the Install-Release tool."
    ),
):
    """
    | Update the Install-Release tool.
    """

    _v = install_release_version._local_version

    if update:
        # Reinstall under the name this binary runs as (e.g. `ir`), so the
        # upgrade overwrites it instead of creating ~/bin/install-release
        _name = os.path.basename(sys.argv[0])
        if not _name or _name.endswith(".py"):
            _name = "ir"
        _cmd = f"{_name} get https://github.com/Rishang/install-release -n {_name}"
        pprint(f"Running: {_cmd}")

        os.system(_cmd)
        pprint(
            "\n\nNote: If update failed, with message `[red]error: externally-managed-environment[reset]` "
            "then try running below command,\n"
            f"command: [yellow]{_cmd} --break-system-packages[reset]"
        )
    elif version:
        pprint(_v)
    else:
        pprint(f"Version: {_v}")
        pprint("Repo:    https://github.com/Rishang/install-release")


if __name__ == "__main__":
    app()
