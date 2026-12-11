import pytest

from InstallRelease.pkgs import rpm
from InstallRelease.utils import ShellOutputs

BUILD_ID_CONFLICT = (
    "\tfile /usr/lib/.build-id/8a/59b1 from install of motrix-2.5.2-1.x86_64 "
    "conflicts with file from package slack-4.53.292-0.1.el8.x86_64"
)
REAL_CONFLICT = (
    "\tfile /usr/bin/foo from install of motrix-2.5.2-1.x86_64 "
    "conflicts with file from package foo-1.0-1.x86_64"
)


@pytest.fixture
def installer(monkeypatch, tmp_path):
    pkg = tmp_path / "motrix.rpm"
    pkg.touch()
    monkeypatch.setattr(rpm, "_manager", lambda: "dnf")
    inst = rpm.RpmPackage("motrix")
    monkeypatch.setattr(inst, "_extract_package", lambda source: pkg)
    return inst


def fake_sh(monkeypatch, test_stderr, retry_rc=0):
    ran = []

    def sh(cmd, interactive=False):
        ran.append(cmd)
        if "--test" in cmd:
            return ShellOutputs([], test_stderr, 1)
        if "--excludepath" in cmd:
            return ShellOutputs([], [], retry_rc)
        return ShellOutputs([], [], 1)  # dnf install fails

    monkeypatch.setattr(rpm, "sh", sh)
    return ran


def test_build_id_conflict_retries_with_excludepath(monkeypatch, installer):
    ran = fake_sh(monkeypatch, ["error: Failed dependencies:", BUILD_ID_CONFLICT])

    assert installer.install("x") == "motrix"
    assert ran[0].startswith("sudo dnf install -y")
    # -U, not -i: a later upgrade of the same app must not conflict with itself.
    assert any(c.startswith("sudo rpm -Uvh --test") for c in ran)
    assert ran[-1].startswith("sudo rpm -Uvh --excludepath=/usr/lib/.build-id")


def test_other_file_conflict_does_not_retry(monkeypatch, installer):
    ran = fake_sh(monkeypatch, [BUILD_ID_CONFLICT, REAL_CONFLICT])

    assert installer.install("x") is None
    assert not any("--excludepath" in c for c in ran)


def test_dnf_failure_does_not_fall_through_to_yum(monkeypatch, installer):
    ran = fake_sh(monkeypatch, [])

    assert installer.install("x") is None
    assert not any("yum" in c for c in ran)
