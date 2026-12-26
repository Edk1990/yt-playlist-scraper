"""Testes unitários do motor de scraping com clientes simulados."""

from __future__ import annotations

from typing import Any

from yt_playlist_scraper.models import TranscriptData, TranscriptSegment
from yt_playlist_scraper.scraper import (
    BotCheckRequiredError,
    YouTubePlaylistScraper,
    parse_cookies_from_browser,
)


class FakeYtDlpClient:
    def __init__(self, responses: dict[str, dict[str, Any]]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, bool]] = []

    def extract(self, url: str, *, flat: bool = True) -> dict[str, Any]:
        self.calls.append((url, flat))
        if url not in self.responses:
            raise RuntimeError(f"URL não mockada: {url}")
        payload = self.responses[url]
        if isinstance(payload, Exception):
            raise payload
        return payload


class FakeTranscriptClient:
    def __init__(self, transcripts: dict[str, TranscriptData]) -> None:
        self.transcripts = transcripts
        self.calls: list[str] = []

    def fetch(self, video_id: str, languages: tuple[str, ...]) -> TranscriptData:
        self.calls.append(video_id)
        return self.transcripts.get(
            video_id,
            TranscriptData(error="Sem legenda no mock."),
        )


def test_scrape_channel_playlists_discovers_nested_and_caches_videos() -> None:
    yt_client = FakeYtDlpClient(
        {
            "https://www.youtube.com/@Exemplo/playlists": {
                "title": "Canal Exemplo - Playlists",
                "channel": "Canal Exemplo",
                "channel_id": "UC123",
                "channel_url": "https://www.youtube.com/@Exemplo",
                "entries": [
                    {
                        "title": "Playlists criadas",
                        "entries": [
                            {
                                "id": "PL_ONE",
                                "title": "Python Básico",
                                "url": "https://www.youtube.com/playlist?list=PL_ONE",
                                "playlist_count": 2,
                            },
                            {
                                "id": "PL_TWO",
                                "title": "Python Avançado",
                                "url": "https://www.youtube.com/playlist?list=PL_TWO",
                                "playlist_count": 1,
                            },
                        ],
                    }
                ],
            },
            "https://www.youtube.com/playlist?list=PL_ONE": {
                "id": "PL_ONE",
                "title": "Python Básico",
                "description": "Introdução ao Python",
                "entries": [
                    {"id": "VID_A", "title": "Aula 1"},
                    {"id": "VID_B", "title": "Aula 2"},
                ],
            },
            "https://www.youtube.com/playlist?list=PL_TWO": {
                "id": "PL_TWO",
                "title": "Python Avançado",
                "description": "Tópicos avançados",
                "entries": [
                    {"id": "VID_B", "title": "Aula 2 (repetida)"},
                ],
            },
            "https://www.youtube.com/watch?v=VID_A": {
                "id": "VID_A",
                "title": "Aula 1 - Variáveis",
                "webpage_url": "https://www.youtube.com/watch?v=VID_A",
                "duration": 125,
                "view_count": 1000,
                "like_count": 100,
                "upload_date": "20260110",
                "channel": "Canal Exemplo",
                "channel_id": "UC123",
                "description": "Conteúdo da aula 1",
                "tags": ["python", "aula1"],
            },
            "https://www.youtube.com/watch?v=VID_B": {
                "id": "VID_B",
                "title": "Aula 2 - Funções",
                "webpage_url": "https://www.youtube.com/watch?v=VID_B",
                "duration": 3661,
                "view_count": 2000,
                "upload_date": "20260111",
                "channel": "Canal Exemplo",
                "channel_id": "UC123",
                "description": "Conteúdo da aula 2",
            },
        }
    )

    tr_client = FakeTranscriptClient(
        {
            "VID_A": TranscriptData(
                language="pt",
                is_generated=False,
                text="Olá pessoal, bem-vindos à aula 1.",
                segments=[TranscriptSegment(text="Olá pessoal, bem-vindos à aula 1.", start=0.0, duration=3.5)],
            ),
            "VID_B": TranscriptData(
                language="pt",
                is_generated=True,
                text="Hoje vamos aprender funções.",
                segments=[TranscriptSegment(text="Hoje vamos aprender funções.", start=0.0, duration=2.5)],
            ),
        }
    )

    scraper = YouTubePlaylistScraper(
        yt_client=yt_client,
        transcript_client=tr_client,
    )
    result = scraper.scrape("https://www.youtube.com/@Exemplo")

    assert result.channel_name == "Canal Exemplo"
    assert len(result.playlists) == 2

    pl1, pl2 = result.playlists
    assert pl1.title == "Python Básico"
    assert [v.id for v in pl1.videos] == ["VID_A", "VID_B"]
    assert pl1.videos[0].duration_label == "02:05"
    assert pl1.videos[1].duration_label == "01:01:01"
    assert pl1.videos[0].transcript is not None
    assert "aula 1" in pl1.videos[0].transcript.text

    # VID_B aparece na segunda playlist na posição 1, reutilizando o cache
    assert len(pl2.videos) == 1
    assert pl2.videos[0].id == "VID_B"
    assert pl2.videos[0].position == 1
    assert tr_client.calls == ["VID_A", "VID_B"]


def test_scrape_filters_and_limits_and_handles_video_error() -> None:
    yt_client = FakeYtDlpClient(
        {
            "https://www.youtube.com/@Teste/playlists": {
                "channel": "Teste",
                "entries": [
                    {"id": "PL1", "title": "Java", "url": "https://www.youtube.com/playlist?list=PL1"},
                    {"id": "PL2", "title": "Python 1", "url": "https://www.youtube.com/playlist?list=PL2"},
                    {"id": "PL3", "title": "Python 2", "url": "https://www.youtube.com/playlist?list=PL3"},
                ],
            },
            "https://www.youtube.com/playlist?list=PL2": {
                "id": "PL2",
                "title": "Python 1",
                "entries": [
                    {"id": "V1", "title": "Vídeo com erro"},
                    {"id": "V2", "title": "Vídeo ignorado pelo limite"},
                ],
            },
        }
    )
    tr_client = FakeTranscriptClient({})

    scraper = YouTubePlaylistScraper(
        yt_client=yt_client,
        transcript_client=tr_client,
    )
    result = scraper.scrape(
        "https://www.youtube.com/@Teste/playlists",
        playlist_filter="python",
        max_playlists=1,
        max_videos_per_playlist=1,
    )

    assert len(result.playlists) == 1
    assert result.playlists[0].id == "PL2"
    assert len(result.playlists[0].videos) == 1
    video = result.playlists[0].videos[0]
    assert video.title == "Vídeo com erro"
    assert video.error is not None
    assert video.transcript is not None
    assert video.transcript.error == "Sem legenda no mock."


def test_parse_cookies_from_browser() -> None:
    assert parse_cookies_from_browser("chrome") == ("chrome",)
    assert parse_cookies_from_browser("chrome:Profile 1") == ("chrome", "Profile 1")


def test_bot_check_error_stops_early_and_preserves_partial_results() -> None:
    yt_client = FakeYtDlpClient(
        {
            "https://www.youtube.com/@Teste/playlists": {
                "channel": "Teste",
                "entries": [
                    {"id": "PL1", "title": "Playlist 1", "url": "https://www.youtube.com/playlist?list=PL1"},
                    {"id": "PL2", "title": "Playlist 2", "url": "https://www.youtube.com/playlist?list=PL2"},
                ],
            },
            "https://www.youtube.com/playlist?list=PL1": {
                "id": "PL1",
                "title": "Playlist 1",
                "entries": [
                    {"id": "V1", "title": "Vídeo 1"},
                    {"id": "V2", "title": "Vídeo 2"},
                ],
            },
            "https://www.youtube.com/watch?v=V1": {
                "id": "V1",
                "title": "Vídeo 1 completo",
                "description": "OK",
            },
            "https://www.youtube.com/watch?v=V2": BotCheckRequiredError(
                "Sign in to confirm you're not a bot."
            ),
        }
    )
    tr_client = FakeTranscriptClient({})
    scraper = YouTubePlaylistScraper(
        yt_client=yt_client,
        transcript_client=tr_client,
    )
    result = scraper.scrape("https://www.youtube.com/@Teste/playlists")

    assert len(result.errors) == 1
    assert "confirm you're not a bot" in result.errors[0]
    assert len(result.playlists) == 1
    assert len(result.playlists[0].videos) == 1
    assert result.playlists[0].videos[0].id == "V1"

