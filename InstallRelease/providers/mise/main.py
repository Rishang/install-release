"""Mise/Aqua interactive provider."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from typing import Any

import requests

from InstallRelease.config import config, dest, pre_release_enabled
from InstallRelease.helper import extract_url, install_bin, save_state
from InstallRelease.providers.base import PROVIDER_STATE_KEY_PREFIXES, InteractProvider
from InstallRelease.providers.git.schemas import Release, ReleaseAssets
from InstallRelease.providers.mise.registry import (
    get_aqua_registry_yaml,
    get_backend,
    get_description,
    resolve_download_url,
    search_registry,
)
from InstallRelease.providers.mise.schemas import AquaAsset, MiseToolInfo
from InstallRelease.schemas import irKey
from InstallRelease.utils import ask_yes, logger, mkdir, pprint, show_table

_GITHUB_API = "https://api.github.com"

# Tags carry no prerelease flag, so go by name: 2.45.0-credsd-preview, 1.0rc1
_PRE_RELEASE_TAG = re.compile(
    r"(?<![a-z])(alpha|beta|preview|pre|rc|dev|nightly|canary)(?![a-z])", re.I
)


def _get_github_versions(
    owner: str,
    repo: str,
    token: str = "",
    *,
    use_tags: bool = False,
    pre_release: bool = False,
) -> list[str]:
    """Return version tags from GitHub (newest first).

    Uses the tags API when ``use_tags`` is True, otherwise the releases API
    (which filters out drafts). Pre-releases are dropped unless ``pre_release``;
    if every tag looks like one, all tags are returned.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    endpoint = "tags" if use_tags else "releases"
    try:
        resp = requests.get(
            f"{_GITHUB_API}/repos/{owner}/{repo}/{endpoint}",
            headers=headers,
            timeout=10,
        )
        resp.raise_for_status()
        if use_tags:
            tags = [t["name"] for t in resp.json()]
            if pre_release:
                return tags
            return [t for t in tags if not _PRE_RELEASE_TAG.search(t)] or tags
        return [
            r["tag_name"]
            for r in resp.json()
            if not r.get("draft") and (pre_release or not r.get("prerelease"))
        ]
    except Exception as e:
        logger.debug(f"Failed to fetch GitHub {endpoint} for {owner}/{repo}: {e}")
        return []


class MiseInteractProvider(InteractProvider):
    """InteractProvider backed by the mise registry + aqua asset templates.

    Steps
    -----
    1. resolve    → fetch GitHub release tags for the underlying aqua repo
    2. select     → expand the aqua URL template for current OS/arch
    3. prompt     → show tool name, version, resolved URL; ask Y/n
    4. install    → download archive, extract and copy binary
    5. save_state → persist to cache as a ``Release`` object
    """

    def __init__(self, toolname: str) -> None:
        self.toolname = toolname
        self._asset: AquaAsset | None = None
        self._version: str = ""
        self._backend: MiseToolInfo | None = None
        self._registry: dict = {}

    def report_not_found(self) -> None:
        logger.error(f"No aqua backend found in mise registry for '{self.toolname}'")
        matches = search_registry(self.toolname)
        if not matches:
            return
        # sequential on purpose: the pooled session reuses one connection,
        # where 10 parallel ones each risk a fresh 2s-capped connect stall
        show_table(
            data=[
                {
                    "Name": f"mise@{n}",
                    "Description": self._truncate(get_description(n), 80),
                }
                for n in matches
            ],
            title="Did you mean",
        )

    def _ensure_backend(self) -> bool:
        if self._backend is not None:
            return True
        self._backend = get_backend(self.toolname)
        if self._backend is None:
            return False
        try:
            self._registry = get_aqua_registry_yaml(self._backend.aqua_path)
            pkgs = self._registry.get("packages", [])
            if pkgs:
                self._backend.version_source = pkgs[0].get(
                    "version_source", "github_release"
                )
        except Exception:
            pass
        return True

    # ── Step 1 ───────────────────────────────────────────────────────────

    def resolve(self, version: str = "", pre_release: bool = False) -> list[str]:
        """Return available version tags from GitHub (newest first).

        If *version* is given, returns ``[version]`` without a network call.
        """
        if version:
            return [version]

        if not self._ensure_backend():
            self.report_not_found()
            return []

        owner, repo = self._backend.owner, self._backend.repo  # type: ignore[union-attr]
        token = getattr(config, "token", "")
        use_tags = self._backend.version_source == "github_tag"  # type: ignore[union-attr]
        versions = _get_github_versions(
            owner, repo, token, use_tags=use_tags, pre_release=pre_release
        )
        if not versions:
            logger.warning(f"No versions found for {owner}/{repo}")
        return versions

    # ── Step 2 ───────────────────────────────────────────────────────────

    def select(self, candidates: list[str], **hints: Any) -> AquaAsset | None:
        """Expand the aqua URL template for the latest (or pinned) version."""
        if not candidates:
            return None

        if not self._ensure_backend():
            self.report_not_found()
            return None

        version = candidates[0]
        asset = resolve_download_url(self.toolname, version, registry=self._registry)
        if asset is None:
            logger.error(
                f"Could not resolve download URL for '{self.toolname}' {version}"
            )
            return None

        self._asset = asset
        self._version = version
        return asset

    # ── Step 3 ───────────────────────────────────────────────────────────

    @staticmethod
    def _truncate(text: str, max_len: int) -> str:
        """Truncate text with '..' suffix if it exceeds max_len."""
        return (text[: max_len - 2].rstrip() + "..") if len(text) > max_len else text

    def prompt(self, toolname: str, candidate: AquaAsset) -> str:
        """Show tool details and ask for install confirmation."""
        url_display = self._truncate(candidate.url, 40)
        row: dict = {
            "Tool": toolname,
            "Version": candidate.version,
            "File": self._truncate(candidate.name, 40),
            "URL": f"[link={candidate.url}]{url_display}[/link]",
        }
        if candidate.description:
            row["Description"] = self._truncate(candidate.description, 80)
        show_table(
            data=[row],
            title=f"Install {toolname} (via mise/aqua)",
            no_wrap=False,
        )
        pprint("[color(34)]Install selected tool? [Y/n]: ", end="")
        return "y" if ask_yes() else "n"

    # ── Step 4 ───────────────────────────────────────────────────────────

    def install(
        self,
        candidate: AquaAsset,
        toolname: str,
        temp_dir: str,
        local: bool,
    ) -> bool:
        logger.info(f"Downloading {candidate.url}")
        try:
            extract_url(candidate.url, temp_dir)
        except Exception as e:
            logger.error(f"Download/extract failed: {e}")
            return False

        mkdir(dest)
        if not install_bin(src=temp_dir, dest=dest, local=local, name=toolname):
            logger.error(f"Failed to install binary for '{toolname}'")
            return False
        return True

    # ── Step 5 ───────────────────────────────────────────────────────────

    def save_state(self, key: str, result: Release) -> None:
        save_state(key, result)

    # ── Template method ──────────────────────────────────────────────────

    def get(
        self,
        version: str = "",
        local: bool = True,
        prompt: bool = False,
        name: str | None = None,
        hold: bool = False,
        **kwargs: Any,
    ) -> None:
        toolname = name or self.toolname

        # Step 1
        candidates = self.resolve(version=version, pre_release=pre_release_enabled())
        if not candidates:
            return

        # Step 2
        asset = self.select(candidates)
        if asset is None:
            return

        # Step 3
        if prompt:
            decision = self.prompt(toolname, asset)
            if decision != "y":
                return
            pprint("\n[magenta]Downloading...[/magenta]")

        # Step 4
        at = TemporaryDirectory(prefix=f"dn_{toolname}_")
        if not self.install(asset, toolname=toolname, temp_dir=at.name, local=local):
            return

        # Step 5
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        release_asset = ReleaseAssets(
            name=asset.name,
            browser_download_url=asset.url,
            content_type="application/octet-stream",
            size=0,
            download_count=0,
            created_at=now_str,
            updated_at=now_str,
            id=0,
            node_id="",
            state="uploaded",
        )
        release = Release(
            url=f"https://github.com/{asset.owner}/{asset.repo}",
            name=toolname,
            tag_name=asset.version,
            prerelease=False,
            published_at=now_str,
            assets=[release_asset],
            description=asset.description or "Installed via mise/aqua registry",
        )
        release.hold_update = hold

        state_key = irKey.build(
            f"{PROVIDER_STATE_KEY_PREFIXES['mise']}{self.toolname}", toolname
        )
        self.save_state(state_key, release)
