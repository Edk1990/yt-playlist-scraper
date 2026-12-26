"""Utilitários para validação e normalização de URLs do YouTube."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse


YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
}

CHANNEL_SUBTABS = {
    "featured",
    "videos",
    "shorts",
    "streams",
    "podcasts",
    "playlists",
    "community",
    "posts",
    "store",
    "channels",
    "about",
    "search",
}


@dataclass(frozen=True, slots=True)
class NormalizedTarget:
    """Representa um alvo normalizado para scraping."""

    original_url: str
    normalized_url: str
    kind: str  # "channel_playlists" | "single_playlist"


def normalize_youtube_url(raw_url: str) -> NormalizedTarget:
    """Normaliza uma URL de canal, aba de playlists ou playlist única do YouTube."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("A URL não pode ser vazia.")

    if cleaned.startswith("@"):
        return NormalizedTarget(
            original_url=raw_url,
            normalized_url=f"https://www.youtube.com/{cleaned.rstrip('/')}/playlists",
            kind="channel_playlists",
        )

    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    host = parsed.netloc.lower()
    if host not in YOUTUBE_HOSTS:
        raise ValueError(
            f"Host '{parsed.netloc}' não suportado. Informe um link de canal ou playlist do youtube.com."
        )

    path_parts = [part for part in parsed.path.split("/") if part]
    query = parse_qs(parsed.query)

    # Caso 1: URL de playlist direta (?list=...) ou vídeo com parâmetro list=
    if "list" in query and query["list"]:
        list_id = query["list"][0].strip()
        if list_id:
            return NormalizedTarget(
                original_url=raw_url,
                normalized_url=f"https://www.youtube.com/playlist?list={list_id}",
                kind="single_playlist",
            )

    if not path_parts:
        raise ValueError("URL do YouTube sem canal ou playlist identificados.")

    # Caso 2: Handle /@nome[/aba]
    if path_parts[0].startswith("@"):
        base = f"https://www.youtube.com/{path_parts[0]}"
        return NormalizedTarget(
            original_url=raw_url,
            normalized_url=f"{base}/playlists",
            kind="channel_playlists",
        )

    # Caso 3: /channel/UC..., /c/nome, /user/nome
    if path_parts[0] in {"channel", "c", "user"} and len(path_parts) >= 2:
        base = f"https://www.youtube.com/{path_parts[0]}/{path_parts[1]}"
        return NormalizedTarget(
            original_url=raw_url,
            normalized_url=f"{base}/playlists",
            kind="channel_playlists",
        )

    # Caso 4: URL legada de canal direto youtube.com/NomeDoCanal[/playlists]
    if path_parts[0] not in {"watch", "playlist", "shorts", "live", "results", "feed"}:
        if len(path_parts) == 1 or path_parts[1].lower() in CHANNEL_SUBTABS:
            base = f"https://www.youtube.com/{path_parts[0]}"
            return NormalizedTarget(
                original_url=raw_url,
                normalized_url=f"{base}/playlists",
                kind="channel_playlists",
            )

    raise ValueError(
        f"Não foi possível identificar um canal ou playlist válido na URL: {raw_url}"
    )


def slugify(value: str, fallback: str = "item", max_length: int = 80) -> str:
    """Gera um nome seguro para arquivos e pastas a partir de um texto."""
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", ascii_text).strip("-._").lower()
    if not slug:
        slug = fallback
    return slug[:max_length].rstrip("-._") or fallback
