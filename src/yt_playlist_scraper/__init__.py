"""Ferramenta de web scraping para playlists e vídeos de canais do YouTube."""

from .models import ChannelScrapeResult, PlaylistData, TranscriptData, VideoData
from .scraper import YouTubePlaylistScraper

__all__ = [
    "ChannelScrapeResult",
    "PlaylistData",
    "TranscriptData",
    "VideoData",
    "YouTubePlaylistScraper",
]
