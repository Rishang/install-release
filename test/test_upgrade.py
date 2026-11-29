from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from InstallRelease import cli, cli_interact, utils
from InstallRelease.schemas import irKey


def test_upgrade_accepts_and_filters_by_name(monkeypatch):
    captured = []
    monkeypatch.setattr(
        cli_interact.cache, "state", {"repo#zen": object(), "repo#other": object()}
    )
    monkeypatch.setattr(cli_interact, "state_info", lambda: None)
    monkeypatch.setattr(
        cli_interact,
        "threads",
        lambda task, data, **kwargs: captured.extend(data),
    )

    result = CliRunner().invoke(cli.app, ["upgrade", "zen", "--yes"])

    assert result.exit_code == 0
    assert captured == ["repo#zen"]


def test_me_upgrade_keeps_running_binary_name(monkeypatch):
    for argv0, expected in [
        ("/home/u/bin/ir", "ir get https://github.com/Rishang/install-release -n ir"),
        (
            "install-release",
            "install-release get https://github.com/Rishang/install-release -n install-release",
        ),
        (
            "/src/InstallRelease/cli.py",
            "ir get https://github.com/Rishang/install-release -n ir",
        ),
    ]:
        ran = []
        monkeypatch.setattr(cli.sys, "argv", [argv0])
        monkeypatch.setattr(cli.os, "system", ran.append)

        result = CliRunner().invoke(cli.app, ["me", "-U"])

        assert result.exit_code == 0
        assert ran == [expected]


def _stub_bin_and_pkg_upgrades(
    monkeypatch, pkg_type: str = "deb"
) -> tuple[list[tuple[str, bool]], list[str]]:
    """One outdated binary and one outdated package; returns (installs, sudo calls)."""

    def state_entry(is_pkg: bool) -> SimpleNamespace:
        return SimpleNamespace(
            is_package=is_pkg,
            package_type=pkg_type if is_pkg else "binary",
            hold_update=False,
            tag_name="v1",
            docker_opts=None,
            published_dt=lambda: 1,
        )

    state = {
        "https://github.com/o/bin#bin": state_entry(False),
        "https://github.com/o/pkg#pkg": state_entry(True),
    }
    latest = SimpleNamespace(tag_name="v2", published_dt=lambda: 2)
    installs, sudo_calls = [], []
    monkeypatch.setattr(cli_interact.cache, "state", state)
    monkeypatch.setattr(cli_interact, "state_info", lambda: None)
    monkeypatch.setattr(
        cli_interact,
        "get_repo_info",
        lambda url: SimpleNamespace(repo_url=url, release=lambda **kw: [latest]),
    )
    monkeypatch.setattr(
        cli_interact,
        "sh",
        lambda cmd, **kw: sudo_calls.append(cmd) or SimpleNamespace(returncode=0),
    )
    monkeypatch.setattr(
        cli_interact,
        "get",
        lambda url, name, pkg, **kw: installs.append((name, pkg)),
    )
    return installs, sudo_calls


def test_upgrade_installs_binaries_then_packages(monkeypatch):
    installs, sudo_calls = _stub_bin_and_pkg_upgrades(monkeypatch)

    result = CliRunner().invoke(cli.app, ["upgrade", "--yes"])

    assert result.exit_code == 0
    assert installs == [("bin", False), ("pkg", True)]
    assert len(sudo_calls) == 1


def test_upgrade_prompts_packages_separately(monkeypatch):
    installs, _ = _stub_bin_and_pkg_upgrades(monkeypatch)

    result = CliRunner().invoke(cli.app, ["upgrade"], input="n\ny\n")

    assert result.exit_code == 0
    assert installs == [("pkg", True)]


def test_upgrade_declining_packages_skips_sudo(monkeypatch):
    installs, sudo_calls = _stub_bin_and_pkg_upgrades(monkeypatch)

    result = CliRunner().invoke(cli.app, ["upgrade"], input="y\nn\n")

    assert result.exit_code == 0
    assert installs == [("bin", False)]
    assert sudo_calls == []


def test_upgrade_enter_means_yes(monkeypatch):
    installs, _ = _stub_bin_and_pkg_upgrades(monkeypatch)

    result = CliRunner().invoke(cli.app, ["upgrade"], input="\n\n")

    assert result.exit_code == 0
    assert installs == [("bin", False), ("pkg", True)]


def test_upgrade_pkg_flag_prompts_once_for_packages_only(monkeypatch):
    installs, sudo_calls = _stub_bin_and_pkg_upgrades(monkeypatch)

    result = CliRunner().invoke(cli.app, ["upgrade", "--pkg"], input="y\n")

    assert result.exit_code == 0
    assert installs == [("pkg", True)]
    assert len(sudo_calls) == 1
    assert result.output.count("(Y/n)") == 1


def test_upgrade_appimage_only_skips_sudo(monkeypatch):
    installs, sudo_calls = _stub_bin_and_pkg_upgrades(monkeypatch, "AppImage")

    result = CliRunner().invoke(cli.app, ["upgrade", "--yes"])

    assert result.exit_code == 0
    assert installs == [("bin", False), ("pkg", True)]
    assert sudo_calls == []


def test_upgrade_named_package_is_labelled_packages(monkeypatch):
    installs, _ = _stub_bin_and_pkg_upgrades(monkeypatch)

    result = CliRunner().invoke(cli.app, ["upgrade", "pkg", "--yes"])

    assert result.exit_code == 0
    assert installs == [("pkg", True)]
    assert "Following packages" in result.output
    assert "binaries" not in result.output


def test_upgrade_tolerates_repo_url_differing_from_state_key(monkeypatch):
    installs, _ = _stub_bin_and_pkg_upgrades(monkeypatch)
    # e.g. the forge returns a different-cased or redirected repo url
    monkeypatch.setattr(
        cli_interact,
        "get_repo_info",
        lambda url: SimpleNamespace(
            repo_url=url.replace("/o/", "/O/"),
            release=lambda **kw: [
                SimpleNamespace(tag_name="v2", published_dt=lambda: 2)
            ],
        ),
    )

    result = CliRunner().invoke(cli.app, ["upgrade", "--yes"])

    assert result.exit_code == 0, result.output
    assert installs == [("bin", False), ("pkg", True)]


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("", True),
        ("y", True),
        ("YES", True),
        (" yes ", True),
        ("n", False),
        ("x", False),
    ],
)
def test_ask_yes(monkeypatch, answer, expected):
    monkeypatch.setattr("builtins.input", lambda: answer)

    assert utils.ask_yes() is expected


@pytest.mark.parametrize("answer, installed", [("\n", True), ("n\n", False)])
def test_pull_install_prompt_enter_means_yes(monkeypatch, answer, installed):
    installs = []
    release = {
        "url": "",
        "name": "bin",
        "prerelease": False,
        "published_at": "",
        "assets": [],
    }
    remote = {"https://github.com/o/bin#bin": {**release, "tag_name": "v2"}}
    monkeypatch.setattr(cli_interact.cache, "state", {})
    monkeypatch.setattr(
        cli_interact,
        "requests_session",
        SimpleNamespace(get=lambda url: SimpleNamespace(json=lambda: remote)),
    )
    monkeypatch.setattr(cli_interact, "list_install", lambda **kw: None)
    monkeypatch.setattr(
        cli_interact, "get", lambda url, name, **kw: installs.append((url, name))
    )

    result = CliRunner().invoke(cli.app, ["pull", "--url", "x"], input=answer)

    assert result.exit_code == 0, result.output
    assert installs == ([("https://github.com/o/bin", "bin")] if installed else [])


@pytest.mark.parametrize(
    "url, name",
    [
        ("https://github.com/o/repo", "tool"),
        ("mise:aqua:cli/cli", "gh"),
        ("docker:library/redis", "redis"),
    ],
)
def test_irkey_build_round_trips(url, name):
    key = irKey.build(url, name)

    assert key == f"{url}#{name}"
    assert irKey.parse(key) == irKey(url, name)
