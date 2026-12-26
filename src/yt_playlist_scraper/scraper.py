"""Motor de scraping para canais, playlists, metadados de vídeos e transcrições do YouTube."""

from __future__ import annotations

import http.cookiejar
import re
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from typing import Any

import requests
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
)

from .models import (
    ChannelScrapeResult,
    PlaylistData,
    TranscriptData,
    TranscriptSegment,
    VideoData,
)
from .url_utils import NormalizedTarget, normalize_youtube_url


DEFAULT_LANGUAGES = ("pt", "pt-BR", "pt-PT", "en", "es")
BOT_CHECK_PATTERNS = (
    "sign in to confirm you're not a bot",
    "sign in to confirm you’re not a bot",
)


class BotCheckRequiredError(RuntimeError):
    """Erro lançado quando o YouTube exige autenticação/verificação humana."""


def _is_bot_check_message(message: str) -> bool:
    lowered = message.lower()
    return any(pattern in lowered for pattern in BOT_CHECK_PATTERNS)


def parse_cookies_from_browser(spec: str) -> tuple[str, ...]:
    """Converte especificação 'navegador[:perfil]' para o formato do yt-dlp."""
    cleaned = spec.strip()
    if ":" in cleaned:
        browser, profile = cleaned.split(":", 1)
        browser = browser.strip()
        profile = profile.strip()
        if browser and profile:
            return (browser, profile)
    return (cleaned,)


class _TimeoutSession(requests.Session):
    """Session HTTP com timeout padrão para evitar travamentos de rede."""

    def __init__(self, timeout: float = 15.0) -> None:
        super().__init__()
        self._default_timeout = timeout

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # type: ignore[override]
        kwargs.setdefault("timeout", self._default_timeout)
        return super().request(method, url, **kwargs)


def _format_duration(seconds: int | float | None) -> str | None:
    """Formata duração em segundos para HH:MM:SS ou MM:SS."""
    if seconds is None:
        return None
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _clean_transcript_text(segments: Iterable[TranscriptSegment]) -> str:
    """Concatena segmentos de legenda em texto limpo."""
    parts = []
    for seg in segments:
        cleaned = re.sub(r"\s+", " ", seg.text).strip()
        if cleaned:
            parts.append(cleaned)
    return " ".join(parts)


def _extract_best_thumbnail(info: dict[str, Any]) -> str | None:
    """Seleciona a melhor URL de thumbnail disponível nos metadados."""
    if info.get("thumbnail"):
        return str(info["thumbnail"])
    thumbnails = info.get("thumbnails") or []
    if thumbnails and isinstance(thumbnails, list):
        last = thumbnails[-1]
        if isinstance(last, dict) and last.get("url"):
            return str(last["url"])
    return None


class YtDlpClient:
    """Wrapper fino sobre yt_dlp para facilitar uso e testes."""

    def __init__(
        self,
        *,
        cookies_file: str | None = None,
        cookies_from_browser: str | None = None,
    ) -> None:
        self.cookies_file = cookies_file
        self.cookies_from_browser = cookies_from_browser
        self._ydl_instances: dict[bool, yt_dlp.YoutubeDL] = {}

    def _get_ydl(self, *, flat: bool) -> yt_dlp.YoutubeDL:
        if flat not in self._ydl_instances:
            ydl_opts: dict[str, Any] = {
                "quiet": True,
                "no_warnings": True,
                "ignoreerrors": False,
                "ignore_no_formats_error": True,
                "skip_download": True,
                "extract_flat": "in_playlist" if flat else False,
            }
            if self.cookies_file:
                ydl_opts["cookiefile"] = self.cookies_file
            if self.cookies_from_browser:
                ydl_opts["cookiesfrombrowser"] = parse_cookies_from_browser(
                    self.cookies_from_browser
                )
            self._ydl_instances[flat] = yt_dlp.YoutubeDL(ydl_opts)
        return self._ydl_instances[flat]

    @property
    def cookiejar(self) -> http.cookiejar.CookieJar | None:
        """Retorna o CookieJar carregado pelo yt-dlp, se disponível."""
        for ydl in self._ydl_instances.values():
            jar = getattr(ydl, "cookiejar", None)
            if jar is not None:
                return jar
        return None

    def close(self) -> None:
        """Fecha instâncias abertas do YoutubeDL."""
        for ydl in self._ydl_instances.values():
            try:
                ydl.close()
            except Exception:  # noqa: BLE001
                pass
        self._ydl_instances.clear()

    def extract(self, url: str, *, flat: bool = True) -> dict[str, Any]:
        """Extrai metadados via yt-dlp sem baixar mídia."""
        ydl = self._get_ydl(flat=flat)
        try:
            result = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as exc:
            msg = str(exc)
            if _is_bot_check_message(msg):
                raise BotCheckRequiredError(msg) from exc
            raise RuntimeError(msg) from exc

        if not result:
            raise RuntimeError(f"Nenhum dado retornado pelo yt-dlp para: {url}")
        return dict(result)


class TranscriptClient:
    """Wrapper sobre youtube-transcript-api para extrair legendas/transcrições."""

    def __init__(self, *, cookies_file: str | None = None, timeout: float = 15.0) -> None:
        self._session = _TimeoutSession(timeout=timeout)
        if cookies_file:
            jar = http.cookiejar.MozillaCookieJar(cookies_file)
            jar.load(ignore_discard=True, ignore_expires=True)
            self._session.cookies = jar
        self._api = YouTubeTranscriptApi(http_client=self._session)
        self._ip_blocked = False

    def set_cookiejar(self, jar: http.cookiejar.CookieJar | None) -> None:
        """Atualiza os cookies usados nas requisições de transcrição."""
        if jar is not None:
            self._session.cookies = jar

    def fetch(self, video_id: str, languages: tuple[str, ...]) -> TranscriptData:
        """Busca a melhor transcrição disponível para um vídeo."""
        if self._ip_blocked:
            return TranscriptData(
                error="Legendas ignoradas: IP temporariamente limitado pelo YouTube (HTTP 429)."
            )

        try:
            transcript_list = self._api.list(video_id)
        except TranscriptsDisabled:
            return TranscriptData(error="Transcrições desativadas para este vídeo.")
        except VideoUnavailable:
            return TranscriptData(error="Vídeo indisponível para transcrição.")
        except (IpBlocked, RequestBlocked):
            self._ip_blocked = True
            return TranscriptData(
                error="YouTube bloqueou temporariamente as legendas deste IP (HTTP 429)."
            )
        except Exception as exc:  # noqa: BLE001
            return TranscriptData(error=f"Falha ao listar transcrições: {exc}")

        chosen = None
        try:
            chosen = transcript_list.find_transcript(list(languages))
        except NoTranscriptFound:
            available = list(transcript_list)
            if available:
                chosen = available[0]

        if chosen is None:
            return TranscriptData(error="Nenhuma legenda encontrada.")

        try:
            fetched = chosen.fetch()
            raw_items = fetched.to_raw_data()
            segments = [
                TranscriptSegment(
                    text=str(item.get("text", "")),
                    start=float(item.get("start", 0.0)),
                    duration=float(item.get("duration", 0.0)),
                )
                for item in raw_items
            ]
            return TranscriptData(
                language=getattr(chosen, "language_code", None),
                is_generated=getattr(chosen, "is_generated", None),
                text=_clean_transcript_text(segments),
                segments=segments,
            )
        except (IpBlocked, RequestBlocked):
            self._ip_blocked = True
            return TranscriptData(
                language=getattr(chosen, "language_code", None),
                is_generated=getattr(chosen, "is_generated", None),
                error="YouTube bloqueou temporariamente as legendas deste IP (HTTP 429).",
            )
        except Exception as exc:  # noqa: BLE001
            return TranscriptData(
                language=getattr(chosen, "language_code", None),
                is_generated=getattr(chosen, "is_generated", None),
                error=f"Falha ao baixar transcrição: {exc}",
            )


class YouTubePlaylistScraper:
    """Orquestra a descoberta de playlists e extração de vídeos e conteúdos."""

    def __init__(
        self,
        *,
        yt_client: YtDlpClient | None = None,
        transcript_client: TranscriptClient | None = None,
        languages: tuple[str, ...] = DEFAULT_LANGUAGES,
        fetch_video_details: bool = True,
        fetch_transcripts: bool = True,
        delay_seconds: float = 0.0,
        progress_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.yt_client = yt_client or YtDlpClient()
        self.transcript_client = transcript_client or TranscriptClient()
        self.languages = tuple(languages) if languages else DEFAULT_LANGUAGES
        self.fetch_video_details = fetch_video_details
        self.fetch_transcripts = fetch_transcripts
        self.delay_seconds = max(0.0, delay_seconds)
        self.progress_callback = progress_callback
        self._video_cache: dict[str, VideoData] = {}
        self.last_result: ChannelScrapeResult | None = None

    def _log(self, message: str) -> None:
        if self.progress_callback:
            self.progress_callback(message)

    def scrape(
        self,
        url: str,
        *,
        max_playlists: int | None = None,
        max_videos_per_playlist: int | None = None,
        playlist_filter: str | None = None,
    ) -> ChannelScrapeResult:
        """Executa o scraping completo a partir da URL informada."""
        target: NormalizedTarget = normalize_youtube_url(url)
        self._video_cache.clear()

        result = ChannelScrapeResult(
            source_url=url,
            normalized_url=target.normalized_url,
            scraped_at=datetime.now(timezone.utc).isoformat(),
        )
        self.last_result = result

        try:
            if target.kind == "single_playlist":
                self._log(f"Extraindo playlist única: {target.normalized_url}")
                playlist = PlaylistData(
                    id="playlist",
                    title="Playlist",
                    url=target.normalized_url,
                )
                result.playlists.append(playlist)
                self._scrape_playlist_into(
                    playlist=playlist,
                    max_videos=max_videos_per_playlist,
                )
                if playlist.videos:
                    first = playlist.videos[0]
                    result.channel_name = first.channel
                    result.channel_id = first.channel_id
                return result

            self._log(f"Vasculhando aba de playlists do canal: {target.normalized_url}")
            channel_info = self.yt_client.extract(target.normalized_url, flat=True)
            self._sync_cookies_to_transcript_client()
            result.channel_name = (
                channel_info.get("channel")
                or channel_info.get("uploader")
                or _strip_playlists_suffix(channel_info.get("title"))
            )
            result.channel_id = channel_info.get("channel_id") or channel_info.get("uploader_id")
            result.channel_url = channel_info.get("channel_url") or channel_info.get("webpage_url")

            discovered = self._discover_playlists(channel_info)
            if playlist_filter:
                needle = playlist_filter.lower()
                discovered = [
                    item for item in discovered if needle in (item["title"] or "").lower()
                ]

            if max_playlists is not None and max_playlists >= 0:
                discovered = discovered[:max_playlists]

            self._log(f"{len(discovered)} playlist(s) selecionada(s) para extração.")

            for idx, item in enumerate(discovered, start=1):
                self._log(
                    f"[{idx}/{len(discovered)}] Extraindo playlist: {item['title']} ({item['url']})"
                )
                playlist = PlaylistData(
                    id=item["id"],
                    title=item["title"],
                    url=item["url"],
                    video_count=item.get("video_count"),
                )
                result.playlists.append(playlist)
                self._scrape_playlist_into(
                    playlist=playlist,
                    expected_count=item.get("video_count"),
                    max_videos=max_videos_per_playlist,
                )
        except BotCheckRequiredError as exc:
            msg = (
                "O YouTube bloqueou a extração anônima solicitando verificação de conta "
                "('Sign in to confirm you're not a bot'). "
                f"Detalhe: {exc}"
            )
            result.errors.append(msg)
            self._log(f"\n[BLOQUEIO DO YOUTUBE] {msg}")
        finally:
            close_fn = getattr(self.yt_client, "close", None)
            if callable(close_fn):
                close_fn()

        return result

    def _sync_cookies_to_transcript_client(self) -> None:
        jar = getattr(self.yt_client, "cookiejar", None)
        set_fn = getattr(self.transcript_client, "set_cookiejar", None)
        if jar is not None and callable(set_fn):
            set_fn(jar)

    def _discover_playlists(self, channel_info: dict[str, Any]) -> list[dict[str, Any]]:
        """Coleta e desduplica playlists encontradas na aba /playlists do canal."""
        raw_entries = list(channel_info.get("entries") or [])
        flattened: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        def walk(entries: Iterable[Any]) -> None:
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                nested = entry.get("entries")
                # Se for uma seção agrupadora (ex: "Playlists criadas") sem id de playlist
                entry_id = entry.get("id")
                if nested and not (isinstance(entry_id, str) and entry_id.startswith(("PL", "UU", "OL", "RD"))):
                    walk(nested)
                    continue

                playlist_url = _resolve_playlist_url(entry)
                pid = str(entry_id or playlist_url or "")
                if not playlist_url or pid in seen_ids:
                    continue
                seen_ids.add(pid)
                flattened.append(
                    {
                        "id": pid,
                        "title": str(entry.get("title") or pid),
                        "url": playlist_url,
                        "video_count": entry.get("playlist_count") or entry.get("n_entries"),
                    }
                )

        walk(raw_entries)
        return flattened

    def _scrape_playlist_into(
        self,
        *,
        playlist: PlaylistData,
        expected_count: int | None = None,
        max_videos: int | None = None,
    ) -> None:
        """Popula `playlist` com os vídeos e conteúdos encontrados."""
        try:
            pl_info = self.yt_client.extract(playlist.url, flat=True)
            self._sync_cookies_to_transcript_client()
        except BotCheckRequiredError:
            raise
        except Exception as exc:  # noqa: BLE001
            playlist.error = f"Falha ao extrair playlist: {exc}"
            return

        playlist.id = str(pl_info.get("id") or playlist.id)
        playlist.title = str(pl_info.get("title") or playlist.title)
        playlist.description = str(pl_info.get("description") or "")
        raw_entries = [e for e in (pl_info.get("entries") or []) if isinstance(e, dict)]

        if max_videos is not None and max_videos >= 0:
            raw_entries = raw_entries[:max_videos]

        total = len(raw_entries)
        playlist.video_count = pl_info.get("playlist_count") or expected_count or total

        for pos, entry in enumerate(raw_entries, start=1):
            video_id = entry.get("id")
            if not video_id:
                continue
            video_id = str(video_id)
            video_url = _resolve_video_url(entry, video_id)
            self._log(f"  - Vídeo {pos}/{total}: {entry.get('title') or video_id}")
            video = self._extract_video(entry, video_id=video_id, video_url=video_url, position=pos)
            playlist.videos.append(video)
            if self.delay_seconds > 0 and pos < total:
                time.sleep(self.delay_seconds)

    def _extract_video(
        self,
        flat_entry: dict[str, Any],
        *,
        video_id: str,
        video_url: str,
        position: int,
    ) -> VideoData:
        """Extrai metadados completos e transcrição de um vídeo (com cache por ID)."""
        if video_id in self._video_cache:
            cached = self._video_cache[video_id]
            return VideoData(
                id=cached.id,
                title=cached.title,
                url=cached.url,
                position=position,
                duration_seconds=cached.duration_seconds,
                duration_label=cached.duration_label,
                view_count=cached.view_count,
                like_count=cached.like_count,
                upload_date=cached.upload_date,
                channel=cached.channel,
                channel_id=cached.channel_id,
                description=cached.description,
                tags=list(cached.tags),
                categories=list(cached.categories),
                chapters=list(cached.chapters),
                thumbnail=cached.thumbnail,
                transcript=cached.transcript,
                error=cached.error,
            )

        detail: dict[str, Any] = dict(flat_entry)
        error_msg: str | None = None

        if self.fetch_video_details:
            try:
                full_info = self.yt_client.extract(video_url, flat=False)
                detail.update({k: v for k, v in full_info.items() if v is not None})
            except BotCheckRequiredError:
                raise
            except Exception as exc:  # noqa: BLE001
                error_msg = f"Falha ao extrair metadados do vídeo: {exc}"

        transcript: TranscriptData | None = None
        if self.fetch_transcripts:
            transcript = self.transcript_client.fetch(video_id, self.languages)

        duration_sec = detail.get("duration")
        video = VideoData(
            id=video_id,
            title=str(detail.get("title") or video_id),
            url=str(detail.get("webpage_url") or video_url),
            position=position,
            duration_seconds=duration_sec,
            duration_label=_format_duration(duration_sec),
            view_count=detail.get("view_count"),
            like_count=detail.get("like_count"),
            upload_date=detail.get("upload_date"),
            channel=detail.get("channel") or detail.get("uploader"),
            channel_id=detail.get("channel_id") or detail.get("uploader_id"),
            description=str(detail.get("description") or ""),
            tags=list(detail.get("tags") or []),
            categories=list(detail.get("categories") or []),
            chapters=list(detail.get("chapters") or []),
            thumbnail=_extract_best_thumbnail(detail),
            transcript=transcript,
            error=error_msg,
        )
        self._video_cache[video_id] = video
        return video


def _strip_playlists_suffix(title: str | None) -> str | None:
    if not title:
        return None
    return re.sub(r"\s*-\s*Playlists\s*$", "", title, flags=re.IGNORECASE).strip() or title


def _resolve_playlist_url(entry: dict[str, Any]) -> str | None:
    url = entry.get("url") or entry.get("webpage_url")
    if isinstance(url, str) and url.startswith("http"):
        return url
    entry_id = entry.get("id")
    if isinstance(entry_id, str) and entry_id:
        return f"https://www.youtube.com/playlist?list={entry_id}"
    return None


def _resolve_video_url(entry: dict[str, Any], video_id: str) -> str:
    url = entry.get("url") or entry.get("webpage_url")
    if isinstance(url, str) and url.startswith("http"):
        return url
    return f"https://www.youtube.com/watch?v={video_id}"
