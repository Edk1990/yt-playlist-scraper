"""Testes unitários para normalização de URLs do YouTube."""

import pytest

from yt_playlist_scraper.url_utils import normalize_youtube_url, slugify


@pytest.mark.parametrize(
    ("raw_url", "expected_url", "expected_kind"),
    [
        (
            "https://www.youtube.com/@CursoemVideo/playlists",
            "https://www.youtube.com/@CursoemVideo/playlists",
            "channel_playlists",
        ),
        (
            "https://www.youtube.com/@CursoemVideo",
            "https://www.youtube.com/@CursoemVideo/playlists",
            "channel_playlists",
        ),
        (
            "https://youtube.com/@CursoemVideo/videos",
            "https://www.youtube.com/@CursoemVideo/playlists",
            "channel_playlists",
        ),
        (
            "@CursoemVideo",
            "https://www.youtube.com/@CursoemVideo/playlists",
            "channel_playlists",
        ),
        (
            "https://www.youtube.com/channel/UCrWvhVmt0Qac3HgsjQK62FQ",
            "https://www.youtube.com/channel/UCrWvhVmt0Qac3HgsjQK62FQ/playlists",
            "channel_playlists",
        ),
        (
            "https://www.youtube.com/c/MeuCanal/playlists",
            "https://www.youtube.com/c/MeuCanal/playlists",
            "channel_playlists",
        ),
        (
            "https://www.youtube.com/playlist?list=PLHz_AreHm4dlKP6QQCekuIPky1CiwmdI6",
            "https://www.youtube.com/playlist?list=PLHz_AreHm4dlKP6QQCekuIPky1CiwmdI6",
            "single_playlist",
        ),
        (
            "https://www.youtube.com/watch?v=S9uPNppGsGo&list=PLHz_AreHm4dlKP6QQCekuIPky1CiwmdI6",
            "https://www.youtube.com/playlist?list=PLHz_AreHm4dlKP6QQCekuIPky1CiwmdI6",
            "single_playlist",
        ),
    ],
)
def test_normalize_youtube_url(raw_url: str, expected_url: str, expected_kind: str) -> None:
    target = normalize_youtube_url(raw_url)
    assert target.normalized_url == expected_url
    assert target.kind == expected_kind


def test_normalize_invalid_url_raises() -> None:
    with pytest.raises(ValueError):
        normalize_youtube_url("")

    with pytest.raises(ValueError):
        normalize_youtube_url("https://vimeo.com/12345")


def test_slugify_handles_accents_and_symbols() -> None:
    assert slugify("Curso de Python 3 — Módulo #1!") == "curso-de-python-3-modulo-1"
    assert slugify("   ", fallback="canal") == "canal"
