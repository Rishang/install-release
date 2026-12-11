"""
RPM package (.rpm) installer.
"""

import shutil
from pathlib import Path

from InstallRelease.pkgs.base import PackageInstallerABC
from InstallRelease.utils import logger, sh

# Debug-id symlinks. Apps bundling the same binary (e.g. two Electron apps)
# ship identical paths here, which makes rpm refuse the second package.
BUILD_ID_DIR = "/usr/lib/.build-id"


def _manager() -> str:
    """First available package manager. On Fedora `yum` is just `dnf`, so
    falling through to the next one on failure only repeats the same error."""
    return next((m for m in ("dnf", "yum") if shutil.which(m)), "rpm")


class RpmPackage(PackageInstallerABC):
    """Installer for RPM packages (.rpm)."""

    def __init__(self, name: str):
        super().__init__(name)
        self.package_name = name

    def _query_package_name(self, source: str) -> str | None:
        """Query the package name embedded in a .rpm file using rpm -qp."""
        result = sh(f"rpm -qp --queryformat '%{{NAME}}' {source}")
        if result.returncode == 0 and result.stdout:
            return "".join(result.stdout).strip()
        return None

    def _extract_package(self, source: str) -> Path | None:
        return self._extract_package_base(source, ".rpm", "RPM")

    def _file_conflicts(self, source_path: Path) -> list[str]:
        """Dry-run the install and return rpm's file-conflict lines."""
        result = sh(f"sudo rpm -Uvh --test {source_path}")
        return [
            line.strip()
            for line in result.stdout + result.stderr
            if "conflicts with file from package" in line
        ]

    def install(self, source: str) -> str | None:
        """
        Install the .rpm package using dnf/yum/rpm.
        Returns the actual package name registered in the RPM database.
        """
        source_path = self._extract_package(source)
        if not source_path:
            return None

        logger.debug(f"Installing RPM package: {source_path}")

        manager = _manager()
        cmd = (
            f"sudo rpm -Uvh {source_path}"
            if manager == "rpm"
            else f"sudo {manager} install -y {source_path}"
        )
        if sh(cmd, interactive=True).returncode == 0:
            return self.package_name

        conflicts = self._file_conflicts(source_path)
        if conflicts and all(
            line.startswith(f"file {BUILD_ID_DIR}/") for line in conflicts
        ):
            logger.warning(
                f"Only {BUILD_ID_DIR} debug links conflict with an installed "
                "package; retrying without them."
            )
            retry = f"sudo rpm -Uvh --excludepath={BUILD_ID_DIR} {source_path}"
            if sh(retry, interactive=True).returncode == 0:
                return self.package_name

        details = "\n".join(conflicts) if conflicts else f"`{cmd}` failed"
        logger.error(f"Failed to install RPM package:\n{details}")
        return None

    def uninstall(self) -> bool:
        """
        Uninstall the .rpm package using dnf/yum/rpm.
        """
        logger.debug(f"Uninstalling RPM package: {self.package_name}")

        manager = _manager()
        cmd = (
            f"sudo rpm -e {self.package_name}"
            if manager == "rpm"
            else f"sudo {manager} remove -y {self.package_name}"
        )
        if sh(cmd, interactive=True).returncode != 0:
            logger.error(f"Failed to uninstall: `{cmd}` failed")
            return False

        logger.debug(f"RPM package uninstalled: {self.package_name}")
        return True
