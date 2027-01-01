from abc import abstractmethod
from typing import Any, ClassVar

import requests

from InstallRelease.helper.release_scorer import ReleaseScorer
from InstallRelease.providers.base import Provider
from InstallRelease.providers.git.schemas import Release, ReleaseAssets, RepositoryInfo
from InstallRelease.utils import logger

# ── Exceptions ──────────────────────────────────────────────────────────


class RepositoryError(Exception):
    pass


class UnsupportedRepositoryError(RepositoryError):
    pass


class ApiError(RepositoryError):
    pass


# ── Self-hosted URL parsing ─────────────────────────────────────────────


def split_prefixed_url(url: str, prefix: str) -> tuple[str, str]:
    """Split ``<prefix><host>/<path>`` into ``(host, path)``.

    Used for self-hosted instances addressed as ``gitlab@host/owner/repo``,
    where the prefix names the API the host speaks. https is assumed.
    The path keeps its full depth so GitLab subgroups survive.
    """
    parts = url[len(prefix) :].strip("/").split("/")
    if len(parts) < 3 or not all(parts):
        raise UnsupportedRepositoryError(
            f"URL must be of the form {prefix}<host>/<owner>/<repo>: {url}"
        )
    return parts[0], "/".join(parts[1:])


# ── Git provider ABC ────────────────────────────────────────────────────


class RepoInfo(Provider):
    """Abstract base for git-hosted repository providers (GitHub, GitLab)."""

    headers: ClassVar[dict[str, str]] = {}
    response: list[Release] | None = None
    api: str = ""
    token: str = ""
    data: dict[str, Any] | None = None
    info: RepositoryInfo | None = None

    def _validate_url(self, repo_url: str, domain: str) -> str:
        if domain not in repo_url:
            raise UnsupportedRepositoryError(f"Repository URL must contain '{domain}'")
        return repo_url.rstrip("/")

    def _check_api_error(self, data: dict[str, Any], provider: str) -> None:
        if isinstance(data, dict) and data.get("message"):
            raise ApiError(f"{provider} API error: {data['message']}")

    def _handle_request_error(self, exc: requests.RequestException) -> None:
        raise ApiError(f"Request failed: {exc}")

    @abstractmethod
    def _req(self, url: str) -> dict[str, Any]: ...

    def repository(self) -> dict[str, Any]:
        return self._req(self.api)

    def raw_file_url(self, ref: str, path: str) -> str:
        raise NotImplementedError

    def find_script(self, name: str, tag: str, strict: bool = False) -> str | None:
        if not tag:
            return None
        for rel_path in (name, f"scripts/{name}", f"bin/{name}"):
            url = self.raw_file_url(tag, rel_path)
            try:
                resp = requests.head(url, timeout=5, allow_redirects=True)
            except Exception as exc:
                if strict:
                    raise RuntimeError(f"Failed to probe {url}: {exc}") from exc
                continue
            if resp.status_code == 200 and (resp.url or "").split("?")[0].endswith(
                f"/{name}"
            ):
                return url
            if strict and resp.status_code != 404:
                raise RuntimeError(
                    f"Unexpected status {resp.status_code} probing {url}"
                )
        return None


# ── Release selection ───────────────────────────────────────────────────


def get_release(
    releases: list[Release],
    repo_url: str,
    extra_words: list[str] | None = None,
    disable_adjustments: bool = False,
    package_type: str | None = None,
    pre_release: bool = False,
) -> ReleaseAssets | bool:
    """Select the best-matching release asset using the platform scorer."""
    extra_words = list(extra_words or [])
    if package_type:
        extra_words.append(package_type)

    scorer = ReleaseScorer(
        extra_words=extra_words, disable_adjustments=disable_adjustments
    )
    logger.debug(f"Scorer patterns: {scorer.get_info()['all_patterns']}")

    if not releases:
        logger.warning(f"No releases found for: {repo_url}")
        return False

    target = next(
        (r for r in releases if r.assets and (pre_release or not r.prerelease)), None
    )
    if not target or not target.assets:
        msg = (
            "No suitable release found (with assets)"
            if pre_release
            else "No suitable release found (non-prerelease with assets)"
        )
        logger.warning(msg)
        return False

    best_name = scorer.select_best([a.name for a in target.assets])
    if not best_name:
        logger.warning(f"No matching release found for {repo_url}")
        return False

    return next((a for a in target.assets if a.name == best_name), False)
