import json
import os
import threading
from typing import NamedTuple

from rich.console import Console

from InstallRelease.config import (  # noqa: F401
    cache,
    cache_config,
    config,
    dest,
    pre_release_enabled,
)
from InstallRelease.pkgs.main import PackageInstaller
from InstallRelease.providers.base import PROVIDER_STATE_KEY_PREFIXES, InteractProvider
from InstallRelease.providers.docker.main import (
    DockerInteractProvider,
)
from InstallRelease.providers.docker.main import (
    needs_update as docker_needs_update,
)
from InstallRelease.providers.git.main import GitInteractProvider, get_repo_info
from InstallRelease.providers.git.schemas import Release, TypeState
from InstallRelease.providers.mise.main import MiseInteractProvider
from InstallRelease.schemas import irKey
from InstallRelease.utils import (
    PackageVersion,
    ask_yes,
    is_none,
    logger,
    pprint,
    requests_session,
    sh,
    show_table,
    threads,
)

console = Console(width=40)
install_release_version = PackageVersion("install-release")


def is_package(state, k):
    """Check if a tool was installed as an OS package (deb/rpm/appimage)."""
    return state[k].is_package


# ------- cli ----------


def state_info() -> None:
    """Log current cache and install paths for debugging."""
    logger.debug(cache.state_file)
    logger.debug(cache_config.state_file)
    logger.debug(dest)


def get(
    url: str,
    version: str = "",
    asset_file: str = "",
    local: bool = True,
    prompt: bool = False,
    name: str | None = None,
    pkg: bool = False,
    hold: bool = False,
    docker_opts: str | None = None,
) -> None:
    """Resolve URL to provider and install the tool."""
    state_info()

    # User-facing prefixes (typed by the user)
    # State-key prefixes (used internally by upgrade/pull_state)
    _mise_user, _mise = "mise@", PROVIDER_STATE_KEY_PREFIXES["mise"]
    _docker_user, _docker = "docker@", PROVIDER_STATE_KEY_PREFIXES["docker"]
    if docker_opts and not (url.startswith(_docker_user) or url.startswith(_docker)):
        logger.warning(
            "--docker-opts is only supported for docker images and will be ignored."
        )

    if url.startswith(_mise_user):
        provider: InteractProvider = MiseInteractProvider(url[len(_mise_user) :])
    elif url.startswith(_mise):
        provider = MiseInteractProvider(url[len(_mise) :])
    elif url.startswith(_docker_user):
        provider = DockerInteractProvider(url[len(_docker_user) :])
    elif url.startswith(_docker):
        provider = DockerInteractProvider(url[len(_docker) :])
    elif url.startswith(("gitlab@", "forgejo@")):
        # Self-hosted: keep the full path, GitLab subgroups need the depth
        provider = GitInteractProvider(get_repo_info(url), package_mode=pkg)
    else:
        url = "/".join(url.split("/")[:5])
        provider = GitInteractProvider(get_repo_info(url), package_mode=pkg)
    provider.get(
        version=version,
        asset_file=asset_file,
        local=local,
        prompt=prompt,
        name=name,
        hold=hold,
        docker_opts=docker_opts,
    )


class PendingUpgrade(NamedTuple):
    """A tool with a newer version waiting to be installed."""

    state_key: str  # key in the state file, as stored (not rebuilt from url)
    url: str
    version: str
    is_package: bool


def upgrade(
    force: bool = False,
    skip_prompt: bool = False,
    packages_only: bool = False,
    name: str | None = None,
) -> None:
    """Check all installed tools for newer versions and upgrade them.

    Phase 1: Concurrently fetch latest versions for all tools (git + mise).
    Phase 2: Prompt for and install binaries, then prompt for and install packages.
    """
    state_info()

    state: TypeState = cache.state
    keys = [k for k in state if not name or irKey.parse(k).name == name]

    # Upgrade candidates by tool name. The first batch is usually binaries, but
    # holds packages too with --pkg or a named tool; otherwise packages wait
    # in their own batch, prompted for after the first one.
    first_batch: dict[str, PendingUpgrade] = {}
    pkg_batch: dict[str, PendingUpgrade] = {}
    _lock = threading.Lock()
    _mise = PROVIDER_STATE_KEY_PREFIXES["mise"]
    _docker = PROVIDER_STATE_KEY_PREFIXES["docker"]

    def task(k: str) -> None:
        """Fetch latest version for one tool and bucket it if newer."""
        i = irKey.parse(k)
        release = state[k]

        if packages_only and not release.is_package:
            return

        if release.hold_update:
            return

        # ── mise tools ──────────────────────────────────────────────────────
        if i.url.startswith(_mise):
            toolname = i.url[len(_mise) :]
            pprint(f"Fetching: [blue]mise@{toolname}[/blue]")
            versions = MiseInteractProvider(toolname).resolve(
                pre_release=pre_release_enabled()
            )
            if versions and (force or versions[0] != state[k].tag_name):
                with _lock:
                    first_batch[i.name] = PendingUpgrade(k, i.url, versions[0], False)
            return

        # ── docker tools ─────────────────────────────────────────────────────
        if i.url.startswith(_docker):
            image_ref = i.url[len(_docker) :]
            tag = state[k].tag_name
            cli_image = (
                image_ref[len("library/") :]
                if image_ref.startswith("library/")
                else image_ref
            )
            pprint(f"Checking: [blue]docker@{cli_image}:{tag}[/blue]")
            if docker_needs_update(image_ref, tag, force=force):
                with _lock:
                    first_batch[i.name] = PendingUpgrade(k, i.url, tag, False)
            return

        # ── git tools ───────────────────────────────────────────────────────
        repo = get_repo_info(i.url)
        pprint(f"Fetching: {k}")
        releases = repo.release(pre_release=pre_release_enabled())

        if not releases:
            logger.warning(f"No releases found for: {k}")
            return

        if releases[0].published_dt() > state[k].published_dt() or force:
            with _lock:
                if is_package(state, k) and not packages_only and not name:
                    pkg_batch[i.name] = PendingUpgrade(
                        k, repo.repo_url, releases[0].tag_name, True
                    )
                else:
                    first_batch[i.name] = PendingUpgrade(
                        k,
                        repo.repo_url,
                        releases[0].tag_name,
                        is_package(state, k),
                    )

    # Phase 1: concurrent version checks
    threads(task, data=keys, max_workers=20, return_result=False)

    if not first_batch and not pkg_batch:
        pprint("[bold green]All tools are onto latest version")
        return

    def confirm_and_install(
        batch: dict[str, PendingUpgrade], label: str, needs_sudo: bool
    ) -> None:
        """Prompt for one batch of upgrades (Enter = yes), then install it."""
        pprint(f"\n[bold magenta]Following {label} will get upgraded.\n")
        console.print("[bold yellow]" + " ".join(batch))
        pprint(f"\n[bold blue]Upgrade these {label}, (Y/n):", end=" ")

        if not skip_prompt:
            if not ask_yes():
                return

        if needs_sudo:
            pprint("\n\n[bold]Need sudo access for installing packages...[/]")
            result = sh("sudo -n true || sudo -v", interactive=True)
            if result.returncode != 0:
                pprint("[bold red]Failed to acquire sudo. Aborting.[/]")
                return
            pprint()

        total = len(batch)
        for idx, tool in enumerate(batch, 1):
            pending = batch[tool]
            k = pending.state_key
            docker_opts = state[k].docker_opts
            pct = int(idx * 100 / total)
            pprint(
                f"[bold yellow]({pct}%) Updating: {tool}, {state[k].tag_name} => {pending.version}[/]"
            )
            get(
                pending.url,
                version=pending.version,
                prompt=False,
                name=tool,
                pkg=pending.is_package,
                docker_opts=docker_opts,
            )

    def batch_needs_sudo(batch: dict[str, PendingUpgrade]) -> bool:
        """deb/rpm need root; AppImages install into the user's home."""
        return any(
            pending.is_package and state[pending.state_key].package_type != "AppImage"
            for pending in batch.values()
        )

    def batch_label(batch: dict[str, PendingUpgrade]) -> str:
        """Name the batch after what it holds (a named upgrade may be a package)."""
        return (
            "packages"
            if all(pending.is_package for pending in batch.values())
            else "binaries"
        )

    # Phase 2: binaries first, then packages (each with its own prompt)
    if first_batch:
        confirm_and_install(
            first_batch,
            batch_label(first_batch),
            needs_sudo=batch_needs_sudo(first_batch),
        )
    if pkg_batch:
        confirm_and_install(
            pkg_batch, "packages", needs_sudo=batch_needs_sudo(pkg_batch)
        )


def show_state():
    """Print the raw state file contents for debugging."""
    state_info()
    if os.path.isfile(cache.state_file):
        with open(cache.state_file) as f:
            print(f.read())


def list_install(
    state: TypeState | None = None,
    title: str = "Installed tools",
    hold_update: bool = False,
    as_json: bool = False,
) -> None:
    """Render a table of installed tools, optionally filtering to held ones only."""
    if state is None:
        state_info()
        state = cache.state

    rows = []
    for key in state:
        release = state[key]
        if hold_update and not release.hold_update:
            continue
        rows.append(
            {
                "name": irKey.parse(key).name,
                "version": release.tag_name,
                "type": "install.sh"
                if release.install_method == "install.sh"
                else (release.package_type if release.is_package else "binary"),
                "hold": bool(release.hold_update),
                "url": release.url,
                "description": release.description or "",
            }
        )

    if as_json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return

    dim = "[dim]" if hold_update else ""
    table = [
        {
            "Name": r["name"],
            "Version": f"{dim}{r['version']}",
            "Type": (
                f"[magenta]{r['type']}"
                if r["type"] == "install.sh"
                else (f"[cyan]{r['type']}" if r["type"] != "binary" else r["type"])
            ),
            "Hold": "[yellow]yes" if r["hold"] else "",
            # A real hyperlink, so clicking a truncated URL opens the full one.
            "Url": f"{dim}[link={r['url']}]{r['url']}[/link]" if r["url"] else "",
            "Description": f"[dim yellow]{r['description']}",
        }
        for r in rows
    ]
    name_width = max((len(r["name"]) for r in rows), default=4)
    show_table(
        table,
        title=f"{title} kept on hold" if hold_update else title,
        ignore_keys=["Hold"] if hold_update else None,
        expand=True,
        column_opts={
            # High-priority columns keep their natural width; Url and
            # Description absorb leftover space and truncate first.
            "Name": {"min_width": min(name_width, 30)},
            "Version": {"min_width": 7},
            "Url": {"overflow": "ellipsis", "ratio": 2},
            "Description": {"overflow": "ellipsis", "ratio": 3},
        },
    )


def get_info(name: str) -> None:
    """Print stored info (name, description, url) for an installed tool."""
    state_info()
    state: TypeState = cache.state

    for key in state:
        i = irKey.parse(key)
        if i.name == name:
            release = state[key]
            show_table(
                [
                    {
                        "Name": i.name,
                        "Description": release.description or "N/A",
                        "Url": release.url,
                    }
                ],
                title=f"Info: {name}",
                no_wrap=False,
            )
            return

    pprint(f"[red]Tool not found: {name}")
    exit(1)



def _find_and_run_uninstall_sh(release, toolname: str) -> bool:
    """Download and run uninstall.sh if available for an install.sh tool."""
    if not release.url:
        return True
    import shlex
    from tempfile import TemporaryDirectory

    from InstallRelease.helper.install import download
    from InstallRelease.providers.git.forgejo import ForgejoInfo
    from InstallRelease.providers.git.github import (
        GitHubInfo,
        _candidate_refs,
        _probe_raw_url,
    )
    from InstallRelease.providers.git.gitlab import GitlabInfo, SelfHostedGitlabInfo
    from InstallRelease.providers.git.main import get_repo_info

    uninstall_paths = ("uninstall.sh", "scripts/uninstall.sh", "bin/uninstall.sh")
    repo = get_repo_info(release.url)
    candidate_urls: list[str] = []
    refs = _candidate_refs(release.tag_name or "")

    if isinstance(repo, GitHubInfo):
        for ref in refs:
            for upath in uninstall_paths:
                candidate_urls.append(
                    f"https://raw.githubusercontent.com/{repo.owner}/{repo.repo_name}/{ref}/{upath}"
                )
    elif isinstance(repo, SelfHostedGitlabInfo):
        for ref in refs:
            for upath in uninstall_paths:
                candidate_urls.append(
                    f"https://{repo.host}/{repo.project_path}/-/raw/{ref}/{upath}"
                )
    elif isinstance(repo, GitlabInfo):
        for ref in refs:
            for upath in uninstall_paths:
                candidate_urls.append(
                    f"https://{repo.host}/{repo.project_path}/-/raw/{ref}/{upath}"
                )
    elif isinstance(repo, ForgejoInfo):
        base_url = repo._resolve(repo.repo_url)[0]
        for ref in refs:
            for upath in uninstall_paths:
                candidate_urls.append(
                    f"{base_url}/{repo.owner}/{repo.repo_name}/raw/branch/{ref}/{upath}"
                )

    found_url = None
    for u in candidate_urls:
        found_url = _probe_raw_url(u)
        if found_url:
            break

    if not found_url:
        logger.debug(f"No uninstall.sh found for {toolname}; removing local state only")
        return True

    with TemporaryDirectory(prefix=f"un_{toolname}_") as tmp_dir:
        script_path = download(found_url, tmp_dir)
        os.chmod(script_path, 0o755)
        out = sh(
            f"cd {shlex.quote(tmp_dir)} && bash {shlex.quote(os.path.basename(script_path))}",
            interactive=True,
        )
        if out.returncode != 0:
            logger.error(f"uninstall.sh failed with exit code {out.returncode}")
            return False
    return True

def remove(name: str) -> None:
    """Uninstall a tool by name — removes the binary/package and clears state."""
    state_info()
    state: TypeState = cache.state
    pop_key = ""

    # Find the tool in state, uninstall its binary or package
    for key in state:
        i = irKey.parse(key)
        if i.name == name:
            pop_key = key
            release = state[key]

            if getattr(release, "install_method", None) == "install.sh":
                if not _find_and_run_uninstall_sh(release, name):
                    return
            elif is_package(state, key):
                if not release.package_type or release.package_type == "binary":
                    logger.warning(f"{name} was not installed as a package")
                else:
                    pkg_name = release.package_name or name
                    if pkg_name != name:
                        logger.debug(
                            f"Using actual package name '{pkg_name}' instead of '{name}'"
                        )
                    PackageInstaller(
                        pkg_name, package_type=release.package_type
                    ).uninstall()
            else:
                try:
                    tool_path = f"{dest}/{name}"
                    if os.path.exists(tool_path):
                        os.remove(tool_path)
                        logger.debug(f"Removed file: {tool_path}")
                except OSError as e:
                    logger.error(f"Failed to remove file: {e}")
            break

    # Purge from state after successful uninstall
    if pop_key:
        try:
            del state[pop_key]
            cache.save()
            logger.info(f"Removed: {name}")
        except Exception as e:
            logger.error(f"Failed to update state: {e}")
    else:
        logger.warning(f"Tool not found: {name}")


def hold(name: str, hold_update: bool) -> None:
    """Toggle the hold_update flag for a tool, skipping it during upgrades."""
    state_info()
    state: TypeState = cache.state

    for _k in state:
        key = irKey.parse(_k)
        if key.name == name:
            state[_k].hold_update = hold_update
            logger.info(f"Update on hold for, {name} to {hold_update}")
            break
    cache.save()


def pull_state(url: str = "", override: bool = False) -> None:
    """Import tools from a remote state URL, installing any that are new or outdated."""
    logger.debug(url)
    if is_none(url):
        return None

    # Fetch remote state and parse into Release objects
    r: dict = requests_session.get(url=url).json()
    data: dict[str, Release] = {k: Release(**r[k]) for k in r}
    state: TypeState = cache.state

    # Filter to tools that need installing (new or version mismatch with override)
    temp: dict[str, Release] = {}
    for key in data:
        try:
            i = irKey.parse(key)
        except Exception:
            logger.warning(f"Invalid input: {key}")
            continue

        if key in state and (state[key].tag_name == data[key].tag_name or not override):
            logger.debug(f"Skipping: {key}")
            continue
        temp[key] = data[key]

    logger.debug(temp)

    if not temp:
        return None

    list_install(state=temp, title="Tools to be installed")
    pprint("\n[bold magenta]Following tool will get Installed.\n")
    pprint("[bold blue]Install these tools, (Y/n):", end=" ")

    if not ask_yes():
        return None

    for key in temp:
        i = irKey.parse(key)
        get(i.url, version=temp[key].tag_name, prompt=False, name=i.name)
