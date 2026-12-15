from typing import Any, ClassVar
from urllib.parse import urlsplit

import requests

from InstallRelease.providers.git.base import (
    ApiError,
    UnsupportedRepositoryError,
    split_prefixed_url,
)
from InstallRelease.providers.git.github import GitHubInfo
from InstallRelease.providers.git.schemas import RepositoryInfo
from InstallRelease.utils import FilterDataclass, logger


class ForgejoInfo(GitHubInfo):
    """Forgejo / Gitea repository handler (Codeberg + self-hosted instances).

    Forgejo's ``/api/v1`` REST API is GitHub-compatible for the release and
    repository endpoints we use, so this subclasses :class:`GitHubInfo` and only
    overrides what differs: the API base URL (derived from the repo host),
    the auth header style (``Authorization: token <token>``) and the stars field
    name (``stars_count`` vs GitHub's ``stargazers_count``). The release-parsing
    logic in ``release()`` is inherited unchanged.

    The API base is derived from the repository host, so the same class works
    for codeberg.org and any self-hosted Forgejo/Gitea instance.
    """

    headers: ClassVar[dict[str, str]] = {"Accept": "application/json"}
    response = None

    def __init__(
        self,
        repo_url: str,
        data: dict[str, Any] | None = None,
        token: str | None = None,
    ) -> None:
        data = data or {}
        repo_url = repo_url.rstrip("/")

        host, self.owner, self.repo_name = self._resolve(repo_url)

        self.repo_url = repo_url
        self.api = f"{host}/api/v1/repos/{self.owner}/{self.repo_name}"
        self.token = token or ""
        self.schemas = data
        self.response = None

        try:
            raw = self._req(self.api)
            # Forgejo/Gitea exposes star count as ``stars_count``; map it onto
            # the GitHub-style field RepositoryInfo expects.
            self.info = FilterDataclass(
                {**raw, "stargazers_count": raw.get("stars_count", 0)},
                obj=RepositoryInfo,
            )
        except Exception as e:
            logger.error(f"Failed to fetch repository information: {e!s}")
            raise ApiError(f"Failed to fetch repository information: {e!s}") from e

    def _resolve(self, repo_url: str) -> tuple[str, str, str]:
        """Return (host base url, owner, repo) for a full https repository URL."""
        split = urlsplit(repo_url)
        if not split.scheme or not split.netloc:
            raise UnsupportedRepositoryError(
                f"Invalid Forgejo/Codeberg repository URL: {repo_url}"
            )

        parts = repo_url.split("/")
        if len(parts) < 5:
            raise UnsupportedRepositoryError(
                f"Repository URL must be of the form "
                f"https://<host>/<owner>/<repo>: {repo_url}"
            )
        return f"{split.scheme}://{split.netloc}", parts[-2], parts[-1]

    def _req(self, url: str) -> dict[str, Any]:
        headers = dict(self.headers)
        if self.token:
            headers["Authorization"] = f"token {self.token}"
        else:
            logger.debug("Forgejo/Codeberg token not set")

        try:
            response = requests.get(url, headers=headers, json=self.schemas)
            response.raise_for_status()
            data = response.json()
            self._check_api_error(data, "Forgejo")
            return data
        except requests.RequestException as e:
            self._handle_request_error(e)


class SelfHostedForgejoInfo(ForgejoInfo):
    """Forgejo/Gitea handler for instances addressed as ``forgejo@host/owner/repo``."""

    def _resolve(self, repo_url: str) -> tuple[str, str, str]:
        host, path = split_prefixed_url(repo_url, "forgejo@")
        owner, repo = path.split("/")[-2:]
        return f"https://{host}", owner, repo


_INSTALL_SCRIPT_PATHS = ("install.sh", "scripts/install.sh", "bin/install.sh")

def _candidate_refs(ref: str) -> list[str]:
    refs: list[str] = []
    for r in (ref, "HEAD", "main", "master"):
        if r and r not in refs:
            refs.append(r)
    return refs

def _probe_raw_url(url: str) -> str | None:
    try:
        resp = requests.head(url, timeout=5, allow_redirects=True)
        if resp.status_code == 200:
            return url
    except Exception:
        pass
    return None

    def root_install_script_url(self, ref: str = "") -> str | None:
        base_url = self._resolve(self.repo_url)[0]
        for candidate_ref in _candidate_refs(ref):
            for script_path in _INSTALL_SCRIPT_PATHS:
                raw_url = f"{base_url}/{self.owner}/{self.repo_name}/raw/branch/{candidate_ref}/{script_path}"
                found = _probe_raw_url(raw_url)
                if found:
                    return found
        return None
