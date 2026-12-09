import logging

from typer.testing import CliRunner

from InstallRelease import cli, cli_interact
from InstallRelease.providers.git.base import RepoInfo
from InstallRelease.providers.git.main import GitInteractProvider
from InstallRelease.providers.git.schemas import Release, ReleaseAssets


class _DummyRepo(RepoInfo):
    repo_url = "https://github.com/example/tool"
    repo_name = "tool"
    owner = "example"

    def _req(self, url: str):
        return {}

    def release(self, tag_name: str = "", pre_release: bool = False):
        return []


def _make_asset(name: str) -> ReleaseAssets:
    return ReleaseAssets(
        name=name,
        browser_download_url=f"https://example.com/{name}",
        content_type="application/octet-stream",
        size=1024,
        download_count=1,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
        id=1,
        node_id="node1",
        state="uploaded",
    )


def _make_release(assets: list[ReleaseAssets], tag: str = "v1.0.0") -> Release:
    return Release(
        url="https://github.com/example/tool",
        name="v1.0.0",
        tag_name=tag,
        prerelease=False,
        published_at="2026-01-01T00:00:00Z",
        assets=assets,
    )


def test_cli_get_passes_regex_short_and_long_flags(monkeypatch):
    captured: list[tuple[str, str]] = []

    def fake_get(url: str, **kwargs):
        captured.append((url, kwargs.get("regex", "")))

    monkeypatch.setattr(cli, "_get", fake_get)
    runner = CliRunner()

    res_long = runner.invoke(
        cli.app,
        ["get", "https://github.com/example/tool", "--regex", r"linux.*tar\.gz"],
    )
    assert res_long.exit_code == 0

    res_short = runner.invoke(
        cli.app, ["get", "https://github.com/example/tool", "-r", "musl"]
    )
    assert res_short.exit_code == 0

    assert captured == [
        ("https://github.com/example/tool", r"linux.*tar\.gz"),
        ("https://github.com/example/tool", "musl"),
    ]


def test_cli_interact_get_forwards_regex(monkeypatch):
    seen: list[str] = []

    class FakeProvider:
        def __init__(self, repo_info, package_mode: bool = False):
            self.repo_info = repo_info
            self.package_mode = package_mode

        def get(self, **kwargs):
            seen.append(kwargs.get("regex", ""))

    monkeypatch.setattr(cli_interact, "state_info", lambda: None)
    monkeypatch.setattr(cli_interact, "get_repo_info", lambda url: _DummyRepo())
    monkeypatch.setattr(cli_interact, "GitInteractProvider", FakeProvider)

    cli_interact.get("https://github.com/example/tool", regex=r"\.tar\.zst$")
    assert seen == [r"\.tar\.zst$"]


def test_select_filters_assets_by_regex(monkeypatch):
    monkeypatch.setattr(
        "InstallRelease.providers.git.main.pre_release_enabled", lambda: False
    )
    a1 = _make_asset("tool-linux-x86_64.tar.gz")
    a2 = _make_asset("tool-darwin-arm64.tar.gz")
    rel = _make_release([a1, a2])

    provider = GitInteractProvider(_DummyRepo())
    selected = provider.select([rel], regex=r"darwin")
    assert selected == a2


def test_select_invalid_regex_logs_error_and_returns_none(caplog):
    rel = _make_release([_make_asset("tool-linux-x86_64.tar.gz")])
    provider = GitInteractProvider(_DummyRepo())

    with caplog.at_level(logging.ERROR):
        selected = provider.select([rel], regex="[unclosed")

    assert selected is None
    assert any("Invalid regex" in rec.message for rec in caplog.records)


def test_select_no_matching_regex_returns_none(monkeypatch):
    monkeypatch.setattr(
        "InstallRelease.providers.git.main.pre_release_enabled", lambda: False
    )
    rel = _make_release([_make_asset("tool-linux-x86_64.tar.gz")])
    provider = GitInteractProvider(_DummyRepo())

    assert provider.select([rel], regex=r"nonexistent-pattern") is None


def test_get_persists_and_reuses_regex_from_state(monkeypatch):
    saved_states: dict[str, Release] = {}

    class _FakeRepo(_DummyRepo):
        info = None

        def release(self, tag_name: str = "", pre_release: bool = False):
            return [
                _make_release(
                    [
                        _make_asset("tool-linux-x86_64.tar.gz"),
                        _make_asset("tool-darwin-arm64.tar.gz"),
                    ],
                    tag=tag_name or "v1.0.0",
                )
            ]

    monkeypatch.setattr(
        "InstallRelease.providers.git.main.load_state",
        lambda key: saved_states.get(key),
    )
    monkeypatch.setattr(
        "InstallRelease.providers.git.main.save_state",
        lambda key, release: saved_states.__setitem__(key, release),
    )
    monkeypatch.setattr(
        "InstallRelease.providers.git.main.pre_release_enabled", lambda: False
    )

    provider = GitInteractProvider(_FakeRepo())
    monkeypatch.setattr(
        provider,
        "install",
        lambda asset, toolname, temp_dir, local=True: True,
    )

    provider.get(regex=r"linux", prompt=False)
    key = next(iter(saved_states))
    assert saved_states[key].regex == r"linux"

    # Second run without passing regex should reuse saved regex from state
    seen_regexes: list[str] = []
    orig_select = provider.select

    def _wrapped_select(candidates, **kwargs):
        seen_regexes.append(kwargs.get("regex", ""))
        return orig_select(candidates, **kwargs)

    monkeypatch.setattr(provider, "select", _wrapped_select)
    provider.get(prompt=False)
    assert seen_regexes == [r"linux"]
