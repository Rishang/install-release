import os
import platform
import re
import subprocess
from typing import Any

from InstallRelease.utils import logger, to_words

PLATFORM_ARCH_ALIASES = {
    "x86_64": ["x86", "x64", "amd64", "amd", "x86_64"],
    "aarch64": ["arm64", "aarch64", "arm"],
}

PACKAGE_ALIASES = {
    "deb": ["debian", "ubuntu", "mint", "pop", "elementary", "kali"],
    "rpm": [
        "fedora",
        "rhel",
        "centos",
        "rocky",
        "alma",
        "opensuse",
        "suse",
        "centos stream",
    ],
    "dmg": ["macos"],
    "exe": ["windows"],
    "msi": ["windows"],
    "AppImage": ["linux"],
}

PENALTY_SUBSTRINGS = {"debug"}
PENALTY_EXTENSIONS = {
    ".dbg",
    ".json",
    ".jsonl",
    ".spdx",
    ".txt",
    ".yaml",
    ".yml",
    ".md",
    ".snap",
    ".sha256sum",
    ".sig",
    ".msi",
    ".exe",
}


def detect_package_family(system_name: str) -> str | None:
    """Detect native Linux package family (deb/rpm) from os-release."""
    if system_name != "linux":
        return None

    try:
        with open("/etc/os-release") as f:
            os_release = f.read().lower()
    except FileNotFoundError:
        os_release = ""

    if any(distro in os_release for distro in PACKAGE_ALIASES.get("rpm", [])):
        return "rpm"
    if any(distro in os_release for distro in PACKAGE_ALIASES.get("deb", [])):
        return "deb"

    return None


class ReleaseScorer:
    """Score release names based on platform compatibility."""

    def __init__(
        self,
        extra_words: list[str] | None = None,
        disable_adjustments: bool = False,  # FIX: renamed from disable_penalties —
        # the flag suppresses bonuses too, not just penalties.
    ):
        """Initialize the scorer with platform detection and matching words."""
        self.platform = platform.system().lower()
        self.architecture = platform.machine().lower()
        self.is_glibc = self._detect_glibc()
        self.package_family = detect_package_family(self.platform)
        self.extra_words = extra_words or []
        self.disable_adjustments = disable_adjustments
        self._has_desktop_env = os.environ.get("XDG_SESSION_DESKTOP") is not None

        self._extra_words_set = {w.lower() for w in self.extra_words}

        # never accidentally treat a plain string as a regex or vice-versa.
        self._plain_patterns: dict[str, float] = {}
        self._regex_patterns: dict[str, float] = {}
        self._build_patterns()

        # Total weight is used for normalisation — computed once.
        self._total_weight = sum(self._plain_patterns.values()) + sum(
            self._regex_patterns.values()
        )

        logger.debug(
            f"Platform: {self.platform}, Arch: {self.architecture}, "
            f"glibc: {self.is_glibc}, package_family: {self.package_family}"
        )
        logger.debug(
            f"Plain patterns: {self._plain_patterns}, "
            f"Regex patterns: {self._regex_patterns}"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _detect_glibc(self) -> bool:
        """Detect if system uses glibc."""
        try:
            result = subprocess.run(
                ["ldd", "--version"], capture_output=True, text=True, timeout=2
            )
            output = (result.stdout + result.stderr).lower()
            return "glibc" in output or "gnu" in output
        except Exception:
            return False

    def _build_patterns(self) -> None:
        """Populate _plain_patterns and _regex_patterns."""

        # 1. Operating system (highest priority).
        self._plain_patterns[self.platform] = 5.0

        # 2. Architecture aliases.
        for _canonical, aliases in PLATFORM_ARCH_ALIASES.items():
            if self.architecture in aliases:
                for alias in aliases:
                    self._plain_patterns[alias] = 3.0
                break
        else:
            # FIX: warn when architecture is unrecognised instead of silently
            # adding no arch patterns and distorting scores.
            logger.warning(
                f"Architecture '{self.architecture}' not found in "
                f"PLATFORM_ARCH_ALIASES; no arch patterns will be applied."
            )

        # 3. musl for non-glibc systems.
        if not self.is_glibc:
            self._plain_patterns["musl"] = 2.0

        # 4. Archive extensions (regex, kept separate from plain patterns).
        self._regex_patterns[r"\.(tar|zip|gz|bz2|xz|7z)"] = 2.0

        # 5. User-specified words (treated as plain strings).
        for word in self.extra_words:
            self._plain_patterns[word] = 2.0

    def _asset_package_type(self, name_lower: str) -> str | None:
        """Infer package type from asset extension."""
        if name_lower.endswith(".deb"):
            return "deb"
        if name_lower.endswith(".rpm"):
            return "rpm"
        if name_lower.endswith(".appimage"):
            return "AppImage"
        return None

    def _requested_package_type(self) -> str | None:
        """Return requested package type from scorer extra words."""
        for pkg_type in ("deb", "rpm", "appimage"):
            if pkg_type in self._extra_words_set:
                return "AppImage" if pkg_type == "appimage" else pkg_type
        return None

    def _is_penalised(self, name_lower: str) -> bool:
        """Return True if the release name should be penalised."""
        # FIX: check extensions via str.endswith() and substrings separately,
        # preventing extension strings like ".json" from matching mid-filename.
        if any(name_lower.endswith(ext) for ext in PENALTY_EXTENSIONS):
            return True
        if any(kw in name_lower for kw in PENALTY_SUBSTRINGS):
            return True
        return False

    def _match_weight(self, name_lower: str) -> float:
        """Sum weights of all patterns that match name_lower."""
        weight = 0.0
        for pattern, w in self._plain_patterns.items():
            if pattern in name_lower:
                weight += w
        for pattern, w in self._regex_patterns.items():
            if re.search(pattern, name_lower):
                weight += w
        return weight

    def score(self, release_name: str) -> float:
        """Score a release name based on platform compatibility.

        Returns:
            Normalised score between 0.0 and 1.0 (before adjustments).
            Adjustments (penalties/bonuses) may push the value slightly
            outside that range but are bounded to [0, 1] before returning.
        """
        name_lower = release_name.lower()

        base_score = (
            self._match_weight(name_lower) / self._total_weight
            if self._total_weight > 0
            else 0.0
        )

        if not self.disable_adjustments:
            final_score = self._adjust_score(base_score, name_lower)
        else:
            final_score = base_score

        # FIX: clamp to [0, 1] so callers can always rely on the stated range.
        final_score = max(0.0, min(1.0, final_score))

        logger.debug(
            f"'{release_name}': base={base_score:.3f}, final={final_score:.3f}"
        )
        return final_score

    def _adjust_score(self, base_score: float, name_lower: str) -> float:
        """Apply penalty and bonus adjustments to a base score."""
        score = base_score

        if self.is_glibc:
            if "musl" in name_lower:
                score *= 0.7
                logger.debug(f"Applied musl penalty -> {score:.3f}")
            elif any(word in name_lower for word in ("glibc", "gnu")):
                score *= 1.1
                logger.debug(f"Applied glibc bonus -> {score:.3f}")

        # FIX: use the split penalty sets and report the triggering token.
        triggered = next(
            (ext for ext in PENALTY_EXTENSIONS if name_lower.endswith(ext)), None
        ) or next((kw for kw in PENALTY_SUBSTRINGS if kw in name_lower), None)
        if triggered:
            score *= 0.5
            logger.debug(f"Applied penalty for '{triggered}' -> {score:.3f}")

        pkg_type = self._asset_package_type(name_lower)
        requested_pkg_type = self._requested_package_type()
        if pkg_type in {"deb", "rpm"}:
            if requested_pkg_type not in {"deb", "rpm"}:
                score *= 0.2
                logger.debug(
                    f"Applied native package penalty for '{pkg_type}' without --pkg hint "
                    f"-> {score:.3f}"
                )
            elif pkg_type != requested_pkg_type:
                score *= 0.1
                logger.debug(
                    f"Applied requested package mismatch penalty: wanted "
                    f"{requested_pkg_type}, got {pkg_type} -> {score:.3f}"
                )

            if self.package_family and pkg_type != self.package_family:
                score *= 0.1
                logger.debug(
                    f"Applied distro compatibility penalty: {pkg_type} on "
                    f"{self.package_family} system -> {score:.3f}"
                )

        if pkg_type == "AppImage" and not self._has_desktop_env:
            score *= 0.01
            logger.debug(
                f"Applied AppImage penalty: no desktop env (XDG_SESSION_DESKTOP not set) "
                f"-> {score:.3f}"
            )

        return score

    def _effective_total_weight(self, release_names: list[str]) -> float:
        """Compute effective total weight using only patterns that match at
        least one asset name.

        When none of the assets mention the OS (e.g. ``linux``) or archive
        extensions, those pattern weights should not inflate the denominator
        and unfairly penalise all candidates.
        """
        names_lower = [name.lower() for name in release_names]
        effective = 0.0

        for pattern, w in self._plain_patterns.items():
            if any(pattern in name for name in names_lower):
                effective += w

        for pattern, w in self._regex_patterns.items():
            if any(re.search(pattern, name) for name in names_lower):
                effective += w

        return effective if effective > 0 else self._total_weight

    def select_best(
        self, release_names: list[str], min_score: float = 0.2
    ) -> str | None:
        """Select the best matching release.

        When ``disable_adjustments`` is True and ``extra_words`` are provided,
        prefers a release whose tokenised name contains *all* extra words over
        the highest-scored candidate.

        When only a single asset exists it is returned regardless of score,
        since there is no alternative.

        Args:
            release_names: List of release filenames.
            min_score: Minimum acceptable score (ignored when only one asset).

        Returns:
            Best matching release name or None.
        """
        if not release_names:
            return None

        # Adjust normalisation to only count patterns that match at least one
        # asset.  This prevents unreachable patterns (e.g. "linux" when no
        # asset mentions it) from inflating the denominator.
        original_total = self._total_weight
        effective = self._effective_total_weight(release_names)
        if effective != original_total:
            logger.debug(
                f"Adjusted normalization weight: {original_total} -> {effective} "
                f"(some patterns not present in any asset)"
            )
            self._total_weight = effective

        try:
            scored = self.score_multiple(release_names)
            logger.debug(f"Top 3 scores: {scored[:3]}")
        finally:
            self._total_weight = original_total

        # FIX: single-asset fallback is now explicit and documented.
        if len(scored) == 1:
            logger.info(f"Only one asset available, selecting: '{scored[0][0]}'")
            return scored[0][0]

        valid = [(name, s) for name, s in scored if s >= min_score]

        if not valid:
            logger.debug(f"No releases scored above {min_score}")
            return None

        best_name, best_score = valid[0]

        # When adjustments are disabled and the caller supplied extra words,
        # prefer an exact full-word match over the raw score winner.
        if self.disable_adjustments and self._extra_words_set:
            stem_target_words = {
                w.lstrip(".").lower()
                for w in self._extra_words_set
                if w.strip(".") and w.lstrip(".").lower() != (self.package_family or "")
            }

            def _exact_words(asset_name: str) -> set[str]:
                lower_name = asset_name.lower()
                for ext in sorted(PENALTY_EXTENSIONS, key=len, reverse=True):
                    if lower_name.endswith(ext):
                        lower_name = lower_name[: -len(ext)]
                        break
                else:
                    lower_name = re.sub(
                        r"\.(?:deb|rpm|apk|appimage|tar\.(?:gz|xz|bz2|zst)|tgz|zip|7z|exe|msi|dmg|pkg)$",
                        "",
                        lower_name,
                    )
                return {
                    w.strip(".")
                    for w in to_words(lower_name, ignore_words=["v", "unknown"])
                    if w.strip(".")
                }

            tokenized_valid = [
                (
                    name,
                    _exact_words(name),
                    set(to_words(name, ignore_words=["v", "unknown"])),
                )
                for name, _ in valid
            ]

            def _compat_rank(asset_name: str) -> tuple[int, int, int, int]:
                lower = asset_name.lower()
                pkg_type = self._asset_package_type(lower)

                is_foreign_archive = lower.endswith(
                    (".pkg.tar.zst", ".pkg.tar.xz", ".pkg.tar.gz", ".flatpak", ".snap")
                )
                if self.package_family:
                    if pkg_type == self.package_family and not is_foreign_archive:
                        pkg_rank = 0
                    elif is_foreign_archive:
                        pkg_rank = 3
                    elif pkg_type is None:
                        pkg_rank = 1
                    else:
                        pkg_rank = 2
                else:
                    pkg_rank = (
                        0
                        if pkg_type in {"deb", "rpm"} and not is_foreign_archive
                        else 1
                    )

                if self.platform == "linux":
                    wrong_os = lower.endswith((".exe", ".msi", ".dmg"))
                elif self.platform == "windows":
                    wrong_os = lower.endswith((".deb", ".rpm", ".appimage", ".dmg"))
                elif self.platform == "darwin":
                    wrong_os = lower.endswith(
                        (".deb", ".rpm", ".appimage", ".exe", ".msi")
                    )
                else:
                    wrong_os = False

                os_rank = (
                    0
                    if (self.platform in lower and not wrong_os)
                    else (1 if not wrong_os else 2)
                )

                has_musl = "musl" in lower
                has_glibc = any(w in lower for w in ("glibc", "gnu"))
                if self.is_glibc:
                    libc_rank = 2 if has_musl else (0 if has_glibc else 1)
                else:
                    libc_rank = 0 if has_musl else 1

                return (
                    pkg_rank,
                    os_rank,
                    libc_rank,
                    0 if not self._is_penalised(lower) else 1,
                )

            if stem_target_words:
                exact_matches = [
                    (name, score)
                    for (name, exact_words, _), (_, score) in zip(
                        tokenized_valid, valid, strict=True
                    )
                    if exact_words == stem_target_words
                ]
                if exact_matches:
                    exact_matches.sort(
                        key=lambda item: (
                            _compat_rank(item[0]),
                            -item[1],
                            len(self._tie_breaker_tokens(item[0])),
                            item[0],
                        )
                    )
                    chosen = exact_matches[0][0]
                    logger.debug(
                        f"Exact token set match: '{chosen}' matches {self.extra_words}"
                    )
                    return chosen

            for name, _, release_words in tokenized_valid:
                if self._extra_words_set.issubset(release_words):
                    logger.debug(
                        f"Subset word match: '{name}' contains all words {self.extra_words}"
                    )
                    return name

            ranked_valid = sorted(
                valid,
                key=lambda item: (
                    _compat_rank(item[0]),
                    -item[1],
                    len(self._tie_breaker_tokens(item[0])),
                    item[0],
                ),
            )
            chosen = ranked_valid[0][0]
            logger.debug(f"Compatibility-ranked fallback selected: '{chosen}'")
            return chosen

        logger.debug(f"Selected: '{best_name}' (score: {best_score:.3f})")
        return best_name

    def _tie_breaker_tokens(self, release_name: str) -> list[str]:
        """Return non-hash word tokens for deterministic tie-breaking."""
        words = to_words(release_name, ignore_words=["v", "unknown"])
        return [w for w in words if not re.fullmatch(r"[0-9a-f]{6,}", w)]

    def score_multiple(self, release_names: list[str]) -> list[tuple[str, float]]:
        """Score and sort multiple releases by descending score.

        Returns:
            List of (name, score) tuples sorted by score descending.
        """
        scored = [(name, self.score(name)) for name in release_names]
        return sorted(
            scored,
            key=lambda x: (-x[1], len(self._tie_breaker_tokens(x[0])), x[0]),
        )

    def get_info(self) -> dict[str, Any]:
        """
        Returns:
            Dictionary with platform, architecture, pattern weights, etc.
        """
        all_patterns = {**self._plain_patterns, **self._regex_patterns}
        return {
            "platform_words": list(all_patterns.keys()),
            "extra_words": self.extra_words,
            "all_patterns": list(all_patterns.keys()),
            "pattern_weights": all_patterns,
            "is_glibc_system": self.is_glibc,
            "platform": self.platform,
            "architecture": self.architecture,
            "package_family": self.package_family,
        }
