from typing import Any, ClassVar
from urllib.parse import quote

import requests

from InstallRelease.providers.git.base import ApiError, RepoInfo, split_prefixed_url
from InstallRelease.providers.git.schemas import Release, ReleaseAssets, RepositoryInfo
from InstallRelease.utils import FilterDataclass, logger


class GitlabInfo(RepoInfo):
    """GitLab repository information handler."""

    headers: ClassVar[dict[str, str]] = {"Accept": "application/json"}
    response: list[Release] | None = None

    def __init__(
        self,
        repo_url: str,
        data: dict[str, Any] | None = None,
        token: str | None = None,
    ) -> None:
        data = data or {}

        self.host, self.project_path = self._resolve(repo_url)

        path_attr = self.project_path.split("/")
        self.repo_url = repo_url.rstrip("/")
        self.owner, self.repo_name = path_attr[0], path_attr[-1]
        self.response = None

        encoded_path = quote(self.project_path, safe="")

        self.api = f"https://{self.host}/api/v4/projects/{encoded_path}"

        self.token = token or ""

        self.schemas = data

        try:
            repo_info = self._req(self.api)

            github_compatible_info = {
                "name": repo_info.get("name", ""),
                "full_name": repo_info.get("path_with_namespace", ""),
                "html_url": repo_info.get("web_url", ""),
                "description": repo_info.get("description", ""),
                "language": repo_info.get("predominant_language", ""),
                "stargazers_count": repo_info.get("star_count", 0),
            }

            self.info = FilterDataclass(github_compatible_info, obj=RepositoryInfo)
        except Exception as e:
            logger.error(f"Failed to fetch GitLab repository information: {e!s}")
            raise ApiError(
                f"Failed to fetch GitLab repository information: {e!s}"
            ) from e

    def _resolve(self, repo_url: str) -> tuple[str, str]:
        """Return (host, project_path) for a gitlab.com repository URL."""
        repo_url = self._validate_url(repo_url, "gitlab.com")
        return "gitlab.com", "/".join(repo_url.split("/")[-2:])

    def _req(self, url: str) -> dict[str, Any]:
        headers = self.headers.copy()

        if self.token:
            headers["PRIVATE-TOKEN"] = self.token

        try:
            response = requests.get(
                url,
                headers=headers,
                json=self.schemas,
            )
            response.raise_for_status()
            data = response.json()
            self._check_api_error(data, "GitLab")
            return data
        except requests.RequestException as e:
            self._handle_request_error(e)

    def release(self, tag_name: str = "", pre_release: bool = False) -> list[Release]:
        if self.response is not None:
            return self.response

        releases_api = f"{self.api}/releases"
        logger.debug(f"Fetching GitLab releases from: {releases_api}")
        self.response = []

        try:
            data = self._req(releases_api)
            req_list: list[dict[str, Any]] = [
                r
                for r in (data if isinstance(data, list) else [data])
                if isinstance(r, dict)
            ]

            if tag_name:
                req_list = [r for r in req_list if r.get("tag_name") == tag_name]
            if not pre_release:
                req_list = [r for r in req_list if not r.get("upcoming_release", False)]
            if not tag_name and req_list:
                req_list = [max(req_list, key=lambda x: x.get("created_at", ""))]

            for r in req_list:
                assets = []
                for link in r.get("assets", {}).get("links", []):
                    direct_url = link.get("direct_asset_url", "")
                    if not direct_url:
                        tag = r.get("tag_name", "")
                        asset_name = link.get("name", "")
                        if tag and asset_name:
                            direct_url = (
                                f"https://{self.host}/{self.project_path}"
                                f"/-/releases/{tag}/downloads/{asset_name}"
                            )
                    assets.append(
                        ReleaseAssets(
                            browser_download_url=direct_url or link.get("url", ""),
                            content_type=link.get("link_type", ""),
                            created_at=r.get("created_at", ""),
                            download_count=link.get("count", 0),
                            id=link.get("id", 0),
                            name=link.get("name", ""),
                            node_id="",
                            size=link.get("size", 0),
                            state="uploaded",
                            updated_at=r.get("created_at", ""),
                        )
                    )
                self.response.append(
                    Release(
                        url=self.repo_url,
                        assets=assets,
                        tag_name=r.get("tag_name", ""),
                        prerelease=r.get("upcoming_release", False),
                        published_at=r.get("created_at", ""),
                        name=self.repo_name,
                    )
                )

        except Exception as e:
            logger.error(f"Failed to fetch GitLab releases: {e}")
            return []

        return self.response


class SelfHostedGitlabInfo(GitlabInfo):
    """GitLab handler for self-hosted instances, addressed as ``gitlab@host/owner/repo``.

    Everything but the host and namespace derivation is inherited: the GitLab
    ``/api/v4`` surface is identical on gitlab.com and self-hosted instances.
    The full namespace is kept, so subgroups work.
    """

    def _resolve(self, repo_url: str) -> tuple[str, str]:
        return split_prefixed_url(repo_url, "gitlab@")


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
        for candidate_ref in _candidate_refs(ref):
            for script_path in _INSTALL_SCRIPT_PATHS:
                raw_url = f"https://{self.host}/{self.project_path}/-/raw/{candidate_ref}/{script_path}"
                found = _probe_raw_url(raw_url)
                if found:
                    return found
        return None
