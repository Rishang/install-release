from __future__ import annotations

from InstallRelease.helper.release_scorer import ReleaseScorer


def test_score_multiple_prefers_fewer_tokens_on_tie(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer()
    assets = [
        "tool-linux-x86_64-extra-sciter.tar.gz",
        "tool-linux-x86_64.tar.gz",
    ]
    ordered = scorer.score_multiple(assets)

    assert ordered[0][0] == "tool-linux-x86_64.tar.gz"
    assert ordered[0][1] == ordered[1][1]


def test_tie_breaker_tokens_ignores_hex_hash_tokens(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer()
    tokens_with_hash = scorer._tie_breaker_tokens("tool-deadbeef-linux-x86_64.tar.gz")
    tokens_without_hash = scorer._tie_breaker_tokens("tool-linux-x86_64.tar.gz")

    assert tokens_with_hash == tokens_without_hash


def test_select_best_still_returns_single_asset(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer()
    assert (
        scorer.select_best(["tool-linux-x86_64-sciter.tar.gz"])
        == "tool-linux-x86_64-sciter.tar.gz"
    )


def test_select_best_prefers_exact_word_set_for_deb_and_archives(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer(extra_words=["x", "rustdesk"], disable_adjustments=True)

    assert (
        scorer.select_best(
            [
                "rustdesk-1.5.4-x86_64-sciter.deb",
                "rustdesk-1.5.4-x86_64.deb",
            ]
        )
        == "rustdesk-1.5.4-x86_64.deb"
    )

    assert (
        scorer.select_best(
            [
                "rustdesk-1.5.4-x86_64-sciter.tar.gz",
                "rustdesk-1.5.4-x86_64.tar.gz",
            ]
        )
        == "rustdesk-1.5.4-x86_64.tar.gz"
    )


def test_exact_match_prefers_package_family_over_alphabetical_rpm(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer(extra_words=["rustdesk", "x"], disable_adjustments=True)
    scorer.package_family = "deb"

    assets = [
        "rustdesk-1.5.4-0-x86_64.pkg.tar.zst",
        "rustdesk-1.5.4-0.x86_64-suse.rpm",
        "rustdesk-1.5.4-0.x86_64.rpm",
        "rustdesk-1.5.4-x86_64-sciter.deb",
        "rustdesk-1.5.4-x86_64.AppImage",
        "rustdesk-1.5.4-x86_64.deb",
    ]

    assert scorer.select_best(assets) == "rustdesk-1.5.4-x86_64.deb"


def test_exact_match_with_pkg_word_prefers_standard_deb_over_sciter_and_pkg_tar_zst(
    monkeypatch,
):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer(
        extra_words=["rustdesk", "x", "deb"], disable_adjustments=True
    )
    scorer.package_family = "deb"

    assets = [
        "rustdesk-1.5.5-0-x86_64.pkg.tar.zst",
        "rustdesk-1.5.5-0.x86_64-suse.rpm",
        "rustdesk-1.5.5-0.x86_64.rpm",
        "rustdesk-1.5.5-x86_64-sciter.deb",
        "rustdesk-1.5.5-x86_64.AppImage",
        "rustdesk-1.5.5-x86_64.deb",
    ]

    assert scorer.select_best(assets) == "rustdesk-1.5.5-x86_64.deb"


def test_tie_breaker_tokens_splits_dots_and_prefers_standard_deb_over_sciter(
    monkeypatch,
):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    monkeypatch.setattr(ReleaseScorer, "_detect_glibc", lambda self: True)

    scorer = ReleaseScorer(disable_adjustments=False)
    scorer.package_family = "deb"

    std_name = "rustdesk-1.5.5-x86_64.deb"
    sciter_name = "rustdesk-1.5.5-x86_64-sciter.deb"

    assert scorer._tie_breaker_tokens(std_name) == ["rustdesk", "x", "deb"]
    assert scorer._tie_breaker_tokens(sciter_name) == [
        "rustdesk",
        "x",
        "sciter",
        "deb",
    ]
    assert len(scorer._tie_breaker_tokens(std_name)) < len(
        scorer._tie_breaker_tokens(sciter_name)
    )
    assert scorer.select_best([sciter_name, std_name]) == std_name
