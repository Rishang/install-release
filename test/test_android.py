"""Termux support (#348): Python there reports platform.system() == "Android"."""

import platform
import subprocess

import pytest

from InstallRelease import config
from InstallRelease.helper import install
from InstallRelease.helper.release_scorer import ReleaseScorer
from InstallRelease.pkgs.main import detect_package_type_from_os_release
from InstallRelease.providers.mise.config import _current_os
from InstallRelease.utils import ShellOutputs


@pytest.fixture(autouse=True)
def termux(monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Android")
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")
    # Termux's ldd fails, and the error text mentions GNU coreutils
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(
            a, 1, "", "readelf: Error: 'readlink (GNU coreutils) 9.12"
        ),
    )


@pytest.mark.parametrize(
    "assets, expected",
    [
        (
            ["t_linux_arm64.tar.gz", "t_android_arm64.tar.gz", "t_darwin_arm64.tar.gz"],
            "t_android_arm64.tar.gz",
        ),
        (
            ["t_darwin_arm64.tar.gz", "t_linux_x86_64.tar.gz", "t_linux_arm64.tar.gz"],
            "t_linux_arm64.tar.gz",
        ),
        # an Android build for another arch must not beat a matching Linux one
        (["t_android_amd64.tar.gz", "t_linux_arm64.tar.gz"], "t_linux_arm64.tar.gz"),
        (
            [
                "t-aarch64-unknown-linux-gnu.tar.gz",
                "t-aarch64-unknown-linux-musl.tar.gz",
            ],
            "t-aarch64-unknown-linux-musl.tar.gz",
        ),
        # an .apk is an app, not a CLI binary
        (["t-android-arm64.apk", "t-linux-arm64.zip"], "t-linux-arm64.zip"),
        (["t-aarch64-apple-darwin.zip"], None),
        (["t_macOS_arm64.zip", "t-win-arm64.zip", "t-mac-arm64.zip"], None),
    ],
)
def test_asset_selection(assets, expected):
    assert ReleaseScorer().select_best(assets) == expected


def test_paths_match_linux():
    for paths in (config.state_path, config.config_path, config.bin_path):
        assert paths["android"] == paths["linux"]


def test_binary_install_allowed(monkeypatch):
    monkeypatch.setattr(install, "sh", lambda cmd: ShellOutputs([], [], 0))
    assert install._install_binary("src", "dest", "tool")


def test_mise_uses_linux_assets():
    assert _current_os() == "linux"


def test_no_os_package_type():
    assert detect_package_type_from_os_release() is None
