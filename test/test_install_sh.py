from unittest.mock import MagicMock, patch

from InstallRelease.cli_interact import list_install
from InstallRelease.providers.git.github import GitHubInfo
from InstallRelease.providers.git.schemas import (
    Release,
    ReleaseAssets,
    TypeState,
)
from InstallRelease.schemas import irKey


def _make_release(assets: list[ReleaseAssets] | None = None) -> Release:
    return Release(
        url="https://github.com/example/tool",
        name="tool",
        tag_name="v1.0.0",
        prerelease=False,
        published_at="2026-01-01T00:00:00Z",
        assets=assets or [],
    )


def test_github_finds_scripts_and_bin_paths():
    with patch.object(
        GitHubInfo,
        "_req",
        return_value={"name": "demo", "full_name": "example/demo", "description": ""},
    ):
        repo = GitHubInfo("https://github.com/example/demo")

    expected_url = (
        "https://raw.githubusercontent.com/example/demo/v1.0.0/scripts/install.sh"
    )

    def _fake_head(url, timeout=5, allow_redirects=True):
        resp = MagicMock()
        resp.status_code = 200 if url == expected_url else 404
        return resp

    with patch(
        "InstallRelease.providers.git.base.requests.head", side_effect=_fake_head
    ):
        assert repo.find_script("install.sh", "v1.0.0") == expected_url


def test_list_install_shows_install_sh_type(capsys):
    rel = Release(
        url="https://github.com/example/tool",
        name="tool",
        tag_name="v1.0.0",
        prerelease=False,
        published_at="2026-01-01T00:00:00Z",
        assets=[],
        install_method="install.sh",
    )
    state: TypeState = {irKey.build("https://github.com/example/tool", "tool"): rel}
    list_install(state=state, as_json=True)
    out = capsys.readouterr().out
    assert '"type": "install.sh"' in out


def test_remove_install_sh_runs_uninstall_script_and_purges_state(
    monkeypatch, tmp_path
):
    from unittest.mock import MagicMock

    from InstallRelease import cli_interact
    from InstallRelease.providers.git.github import GitHubInfo

    state_file = tmp_path / "state.json"
    rel = Release(
        url="https://github.com/example/tool",
        name="tool",
        tag_name="v1.0.0",
        prerelease=False,
        published_at="2026-01-01T00:00:00Z",
        assets=[],
        install_method="install.sh",
    )
    key = irKey.build("https://github.com/example/tool", "tool")
    state = {key: rel}

    monkeypatch.setattr(cli_interact, "state_info", lambda: None)
    monkeypatch.setattr(cli_interact.cache, "state", state)
    monkeypatch.setattr(cli_interact.cache, "state_file", str(state_file))
    monkeypatch.setattr(cli_interact.cache, "save", lambda: None)

    def _fake_gh_init(self, repo_url, data=None, token=None):
        self.repo_url = repo_url
        self.owner = "example"
        self.repo_name = "tool"
        self.api = "https://api.github.com/repos/example/tool"
        self.token = ""
        self.schemas = data or {}
        self.info = None

    monkeypatch.setattr(GitHubInfo, "__init__", _fake_gh_init)

    script_file = tmp_path / "uninstall.sh"
    script_file.write_text("#!/usr/bin/env bash\nexit 0\n")

    ran_cmds = []
    monkeypatch.setattr(
        GitHubInfo,
        "find_script",
        lambda self, name, tag, strict=False: (
            "https://raw.githubusercontent.com/example/tool/v1.0.0/uninstall.sh"
            if name == "uninstall.sh"
            else None
        ),
    )
    monkeypatch.setattr(
        "InstallRelease.cli_interact.download",
        lambda url, dest_dir: str(script_file),
    )
    monkeypatch.setattr(
        cli_interact,
        "sh",
        lambda cmd, interactive=False: ran_cmds.append(cmd) or MagicMock(returncode=0),
    )

    cli_interact.remove("tool")

    assert key not in state
    assert any("uninstall.sh" in c for c in ran_cmds)


def test_provider_raw_file_urls_and_forgejo_tag():
    from InstallRelease.providers.git.forgejo import ForgejoInfo
    from InstallRelease.providers.git.gitlab import GitlabInfo

    with patch.object(
        GitHubInfo,
        "_req",
        return_value={"name": "demo", "full_name": "example/demo", "description": ""},
    ):
        gh = GitHubInfo("https://github.com/example/demo")
        assert (
            gh.raw_file_url("v1.0.0", "install.sh")
            == "https://raw.githubusercontent.com/example/demo/v1.0.0/install.sh"
        )

    with patch.object(
        GitlabInfo,
        "_req",
        return_value={
            "name": "demo",
            "path_with_namespace": "example/demo",
            "description": "",
        },
    ):
        gl = GitlabInfo("https://gitlab.com/example/demo")
        assert (
            gl.raw_file_url("v1.0.0", "install.sh")
            == "https://gitlab.com/example/demo/-/raw/v1.0.0/install.sh"
        )

    with patch.object(
        ForgejoInfo,
        "_req",
        return_value={
            "name": "demo",
            "full_name": "example/demo",
            "description": "",
            "stars_count": 0,
        },
    ):
        fj = ForgejoInfo("https://codeberg.org/example/demo")
        assert (
            fj.raw_file_url("v1.0.0", "install.sh")
            == "https://codeberg.org/example/demo/raw/tag/v1.0.0/install.sh"
        )


def test_select_assetless_release_falls_back_to_install_sh():
    from InstallRelease.providers.git.main import GitInteractProvider

    with patch.object(
        GitHubInfo,
        "_req",
        return_value={"name": "demo", "full_name": "example/demo", "description": ""},
    ):
        repo = GitHubInfo("https://github.com/example/demo")

    provider = GitInteractProvider(repo)
    monkeypatch_url = "https://raw.githubusercontent.com/example/demo/v1.0.0/install.sh"
    with patch.object(repo, "find_script", return_value=monkeypatch_url):
        rel = _make_release(assets=[])
        chosen = provider.select([rel], known_names=set())

    assert chosen is not None
    assert chosen.name == "install.sh"
    assert chosen.browser_download_url == monkeypatch_url


def test_install_runs_install_sh_and_marks_state(tmp_path):
    from InstallRelease.providers.git.main import GitInteractProvider

    with patch.object(
        GitHubInfo,
        "_req",
        return_value={"name": "demo", "full_name": "example/demo", "description": ""},
    ):
        repo = GitHubInfo("https://github.com/example/demo")

    provider = GitInteractProvider(repo)
    rel = _make_release(assets=[])
    provider._selected_release = rel
    script_file = tmp_path / "install.sh"
    script_file.write_text("#!/usr/bin/env bash\nexit 0\n")
    candidate = ReleaseAssets(
        name="install.sh",
        browser_download_url="https://example.com/install.sh",
    )
    ran = []
    with (
        patch(
            "InstallRelease.providers.git.main.download", return_value=str(script_file)
        ),
        patch(
            "InstallRelease.providers.git.main.sh",
            side_effect=lambda cmd, interactive=False: (
                ran.append(cmd) or MagicMock(returncode=0)
            ),
        ),
    ):
        ok = provider.install(
            candidate, toolname="demo", temp_dir=str(tmp_path), local=True
        )

    assert ok is True
    assert rel.install_method == "install.sh"
    assert any("install.sh" in c for c in ran)


def test_find_script_strict_raises_on_503_and_timeout():
    with patch.object(
        GitHubInfo,
        "_req",
        return_value={"name": "demo", "full_name": "example/demo", "description": ""},
    ):
        repo = GitHubInfo("https://github.com/example/demo")

    resp_503 = MagicMock()
    resp_503.status_code = 503
    resp_503.url = "https://raw.githubusercontent.com/example/demo/v1.0.0/install.sh"
    with patch(
        "InstallRelease.providers.git.base.requests.head", return_value=resp_503
    ):
        import pytest

        with pytest.raises(RuntimeError):
            repo.find_script("install.sh", "v1.0.0", strict=True)

    with patch(
        "InstallRelease.providers.git.base.requests.head",
        side_effect=TimeoutError("timed out"),
    ):
        with pytest.raises(RuntimeError):
            repo.find_script("install.sh", "v1.0.0", strict=True)


def test_remove_install_sh_lookup_error_prompts_and_keeps_state_on_no(
    monkeypatch, tmp_path
):
    from InstallRelease import cli_interact

    state_file = tmp_path / "state.json"
    rel = Release(
        url="https://github.com/example/tool",
        name="tool",
        tag_name="v1.0.0",
        prerelease=False,
        published_at="2026-01-01T00:00:00Z",
        assets=[],
        install_method="install.sh",
    )
    key = irKey.build("https://github.com/example/tool", "tool")
    state = {key: rel}

    monkeypatch.setattr(cli_interact, "state_info", lambda: None)
    monkeypatch.setattr(cli_interact.cache, "state", state)
    monkeypatch.setattr(cli_interact.cache, "state_file", str(state_file))
    monkeypatch.setattr(cli_interact.cache, "save", lambda: None)

    def _fake_gh_init(self, repo_url, data=None, token=None):
        self.repo_url = repo_url
        self.owner = "example"
        self.repo_name = "tool"
        self.api = "https://api.github.com/repos/example/tool"
        self.token = ""
        self.schemas = data or {}
        self.info = None

    monkeypatch.setattr(GitHubInfo, "__init__", _fake_gh_init)
    monkeypatch.setattr(
        GitHubInfo,
        "find_script",
        lambda self, name, tag, strict=False: (_ for _ in ()).throw(
            RuntimeError("503 Service Unavailable")
        ),
    )
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")

    cli_interact.remove("tool")
    assert key in state


def _provider(assets, cached, find_script):
    """A provider for release v2.0.0 with the network and installers faked."""
    from InstallRelease.providers.git import main

    with patch.object(GitHubInfo, "_req", return_value={"name": "tool"}):
        repo = GitHubInfo("https://github.com/example/tool")
    rel = _make_release([ReleaseAssets(name=n, browser_download_url=n) for n in assets])
    rel.tag_name = "v2.0.0"
    repo.release = lambda **_: [rel]
    repo.find_script = find_script
    provider = main.GitInteractProvider(repo)
    provider.install = MagicMock(return_value=True)
    provider.save_state = MagicMock()
    return provider, patch.object(main, "load_state", return_value=cached)


def _installed(provider):
    return [c.args[0].name for c in provider.install.call_args_list]


def test_script_is_used_when_release_also_has_a_binary():
    old = _make_release()
    old.install_method = "install.sh"
    for cached, asset_file in ((old, ""), (None, "install.sh")):
        provider, state = _provider(
            ["tool-linux-x86_64.tar.gz"], cached, lambda *a, **k: "https://x/install.sh"
        )
        with state:
            provider.get(asset_file=asset_file)
        assert _installed(provider) == ["install.sh"]


def test_script_tool_is_not_switched_to_binary_when_lookup_fails_or_is_missing():
    old = _make_release()
    old.install_method = "install.sh"
    for find in (MagicMock(side_effect=RuntimeError("503")), lambda *a, **k: None):
        provider, state = _provider(["tool-linux-x86_64.tar.gz"], old, find)
        with state:
            provider.get()
        assert _installed(provider) == []


def test_upgrade_binary_tool_does_not_fall_back_to_install_sh(monkeypatch):
    from InstallRelease.providers.git import main

    cached = _make_release(
        [
            ReleaseAssets(
                name="tool-linux-x86_64.tar.gz",
                browser_download_url="https://example.com/tool.tar.gz",
            )
        ]
    )
    cached.install_method = "binary"
    provider, _ = _provider(
        [],
        None,
        lambda *a, **k: (
            "https://raw.githubusercontent.com/example/tool/v2.0.0/install.sh"
        ),
    )
    monkeypatch.setattr(main, "load_state", lambda _key=None: cached)
    provider.get(name="tool")
    assert _installed(provider) == []
