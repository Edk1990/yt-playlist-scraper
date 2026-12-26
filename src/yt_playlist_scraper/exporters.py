"""Exportadores de resultados para JSON, CSV e Markdown."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import ChannelScrapeResult, PlaylistData
from .url_utils import slugify


def export_all(
    result: ChannelScrapeResult,
    output_dir: str | Path,
    formats: tuple[str, ...] = ("json", "csv", "md"),
) -> dict[str, Path | list[Path]]:
    """Exporta o resultado do scraping nos formatos solicitados."""
    base_dir = Path(output_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path | list[Path]] = {}

    normalized_formats = {fmt.lower().strip() for fmt in formats}

    if "json" in normalized_formats:
        written["json"] = export_json(result, base_dir / "data.json")

    if "csv" in normalized_formats:
        written["csv"] = export_csv(result, base_dir / "videos.csv")

    if "md" in normalized_formats or "markdown" in normalized_formats:
        written["markdown"] = export_markdown(result, base_dir / "playlists")

    return written


def export_json(result: ChannelScrapeResult, destination: str | Path) -> Path:
    """Salva o resultado completo em formato JSON."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def export_csv(result: ChannelScrapeResult, destination: str | Path) -> Path:
    """Salva uma visão tabular (uma linha por vídeo em playlist) em CSV UTF-8."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "channel_name",
        "playlist_id",
        "playlist_title",
        "playlist_url",
        "position",
        "video_id",
        "video_title",
        "video_url",
        "duration_label",
        "duration_seconds",
        "upload_date",
        "view_count",
        "like_count",
        "description",
        "transcript_language",
        "transcript_is_generated",
        "transcript_text",
        "transcript_error",
        "video_error",
    ]

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for playlist in result.playlists:
            for video in playlist.videos:
                tr = video.transcript
                writer.writerow(
                    {
                        "channel_name": result.channel_name or video.channel or "",
                        "playlist_id": playlist.id,
                        "playlist_title": playlist.title,
                        "playlist_url": playlist.url,
                        "position": video.position if video.position is not None else "",
                        "video_id": video.id,
                        "video_title": video.title,
                        "video_url": video.url,
                        "duration_label": video.duration_label or "",
                        "duration_seconds": (
                            video.duration_seconds
                            if video.duration_seconds is not None
                            else ""
                        ),
                        "upload_date": video.upload_date or "",
                        "view_count": video.view_count if video.view_count is not None else "",
                        "like_count": video.like_count if video.like_count is not None else "",
                        "description": video.description,
                        "transcript_language": tr.language if tr and tr.language else "",
                        "transcript_is_generated": (
                            tr.is_generated if tr and tr.is_generated is not None else ""
                        ),
                        "transcript_text": tr.text if tr else "",
                        "transcript_error": tr.error if tr and tr.error else "",
                        "video_error": video.error or "",
                    }
                )

    return path


def export_markdown(result: ChannelScrapeResult, playlists_dir: str | Path) -> list[Path]:
    """Gera um arquivo Markdown por playlist com metadados, descrições e transcrições."""
    directory = Path(playlists_dir)
    directory.mkdir(parents=True, exist_ok=True)
    created_files: list[Path] = []
    used_names: set[str] = set()

    for idx, playlist in enumerate(result.playlists, start=1):
        base_slug = slugify(playlist.title, fallback=f"playlist-{idx}")
        filename = f"{idx:02d}-{base_slug}.md"
        while filename in used_names:
            filename = f"{idx:02d}-{base_slug}-{playlist.id}.md"
        used_names.add(filename)

        file_path = directory / filename
        file_path.write_text(
            _render_playlist_markdown(result, playlist),
            encoding="utf-8",
        )
        created_files.append(file_path)

    return created_files


def _render_playlist_markdown(
    result: ChannelScrapeResult,
    playlist: PlaylistData,
) -> str:
    lines: list[str] = [
        f"# {playlist.title}",
        "",
        f"- **Canal:** {result.channel_name or 'Desconhecido'}",
        f"- **URL da Playlist:** {playlist.url}",
        f"- **ID da Playlist:** `{playlist.id}`",
        f"- **Vídeos extraídos:** {len(playlist.videos)}",
        "",
    ]

    if playlist.description:
        lines.extend(["## Descrição da Playlist", "", playlist.description.strip(), ""])

    if playlist.error:
        lines.extend([f"> **Erro na playlist:** {playlist.error}", ""])

    for video in playlist.videos:
        pos_prefix = f"{video.position}. " if video.position is not None else ""
        lines.extend(
            [
                f"## {pos_prefix}{video.title}",
                "",
                f"- **Link:** {video.url}",
                f"- **ID:** `{video.id}`",
                f"- **Duração:** {video.duration_label or 'N/A'}",
                f"- **Data de publicação:** {video.upload_date or 'N/A'}",
                f"- **Visualizações:** {video.view_count if video.view_count is not None else 'N/A'}",
                "",
            ]
        )

        if video.error:
            lines.extend([f"> **Aviso de extração:** {video.error}", ""])

        lines.append("### Descrição")
        lines.append("")
        lines.append(video.description.strip() if video.description.strip() else "_Sem descrição._")
        lines.append("")

        if video.transcript is not None:
            lines.append("### Transcrição / Conteúdo")
            lines.append("")
            if video.transcript.text:
                lang = video.transcript.language or "desconhecido"
                kind = "automática" if video.transcript.is_generated else "manual"
                lines.append(f"_Idioma: `{lang}` ({kind})_")
                lines.append("")
                lines.append(video.transcript.text)
            else:
                reason = video.transcript.error or "Transcrição indisponível."
                lines.append(f"_{reason}_")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
