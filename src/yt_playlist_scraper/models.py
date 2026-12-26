"""Modelos de dados para o resultado do scraping de canais e playlists do YouTube."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class TranscriptSegment:
    """Segmento individual de legenda/transcrição com tempo."""

    text: str
    start: float
    duration: float


@dataclass(slots=True)
class TranscriptData:
    """Conteúdo transcrito de um vídeo."""

    language: str | None = None
    is_generated: bool | None = None
    text: str = ""
    segments: list[TranscriptSegment] = field(default_factory=list)
    error: str | None = None


@dataclass(slots=True)
class VideoData:
    """Metadados e conteúdo extraídos de um vídeo."""

    id: str
    title: str
    url: str
    position: int | None = None
    duration_seconds: int | float | None = None
    duration_label: str | None = None
    view_count: int | None = None
    like_count: int | None = None
    upload_date: str | None = None
    channel: str | None = None
    channel_id: str | None = None
    description: str = ""
    tags: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    chapters: list[dict[str, Any]] = field(default_factory=list)
    thumbnail: str | None = None
    transcript: TranscriptData | None = None
    error: str | None = None


@dataclass(slots=True)
class PlaylistData:
    """Dados de uma playlist e a lista de seus vídeos."""

    id: str
    title: str
    url: str
    video_count: int | None = None
    description: str = ""
    videos: list[VideoData] = field(default_factory=list)
    error: str | None = None


@dataclass(slots=True)
class ChannelScrapeResult:
    """Resultado completo do scraping de um canal ou playlist."""

    source_url: str
    normalized_url: str
    scraped_at: str
    channel_name: str | None = None
    channel_id: str | None = None
    channel_url: str | None = None
    playlists: list[PlaylistData] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Converte toda a estrutura em dicionário serializável para JSON."""
        return asdict(self)
