"""Interface de linha de comando (CLI) para o scraper de playlists do YouTube."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .exporters import export_all, unify_output_directory
from .scraper import (
    DEFAULT_LANGUAGES,
    TranscriptClient,
    YouTubePlaylistScraper,
    YtDlpClient,
)
from .url_utils import slugify


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yt-playlist-scraper",
        description=(
            "Vasculha um canal do YouTube (aba /playlists) ou uma playlist específica "
            "e extrai vídeos, metadados, descrições e transcrições."
        ),
    )
    parser.add_argument(
        "url",
        nargs="?",
        default=None,
        help=(
            "Link do canal ou da aba de playlists "
            "(ex: https://www.youtube.com/@Canal/playlists) ou de uma playlist."
        ),
    )
    parser.add_argument(
        "--unify",
        default=None,
        metavar="DIR",
        help=(
            "Unifica arquivos .md das pastas 'playlists/' já geradas em um único "
            "playlists_unificado.txt para cada extração (ex: --unify ./output)."
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Diretório de saída (padrão: ./output/<nome-do-canal>).",
    )
    parser.add_argument(
        "-f",
        "--formats",
        default="json,csv,md,txt",
        help=(
            "Formatos de exportação separados por vírgula: json, csv, md, txt "
            "(padrão: json,csv,md,txt)."
        ),
    )
    parser.add_argument(
        "-l",
        "--languages",
        default=",".join(DEFAULT_LANGUAGES),
        help=(
            "Ordem de preferência de idiomas para transcrições, separados por vírgula "
            f"(padrão: {','.join(DEFAULT_LANGUAGES)})."
        ),
    )
    parser.add_argument(
        "--max-playlists",
        type=int,
        default=None,
        help="Limita a quantidade máxima de playlists extraídas.",
    )
    parser.add_argument(
        "--max-videos",
        type=int,
        default=None,
        help="Limita a quantidade máxima de vídeos por playlist.",
    )
    parser.add_argument(
        "--playlist-filter",
        default=None,
        help="Filtra playlists cujo título contenha este texto (sem diferenciar maiúsculas).",
    )
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="Não busca detalhes completos de cada vídeo (mais rápido; usa apenas dados da lista).",
    )
    parser.add_argument(
        "--no-transcripts",
        action="store_true",
        help="Não extrai legendas/transcrições dos vídeos.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.2,
        help="Intervalo em segundos entre requisições de vídeos (padrão: 0.2).",
    )
    parser.add_argument(
        "--cookies",
        default=None,
        help="Caminho para arquivo cookies.txt (formato Netscape) para autenticar no YouTube.",
    )
    parser.add_argument(
        "--cookies-from-browser",
        default=None,
        help=(
            "Lê cookies direto do navegador instalado (ex: chrome, firefox, edge, brave "
            "ou chrome:Profile\\ 1)."
        ),
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Silencia logs de progresso.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.unify:
        try:
            created = unify_output_directory(args.unify)
        except Exception as exc:  # noqa: BLE001
            print(f"Erro ao unificar arquivos: {exc}", file=sys.stderr)
            return 1
        print(f"Unificação concluída! {len(created)} arquivo(s) gerado(s):")
        for path in created:
            print(f"  - {path.resolve()}")
        return 0

    if not args.url:
        parser.error("Informe uma URL do YouTube ou use --unify DIR.")

    languages = tuple(
        lang.strip() for lang in args.languages.split(",") if lang.strip()
    ) or DEFAULT_LANGUAGES
    formats = tuple(fmt.strip() for fmt in args.formats.split(",") if fmt.strip())

    def log(msg: str) -> None:
        if not args.quiet:
            print(msg, file=sys.stderr, flush=True)

    yt_client = YtDlpClient(
        cookies_file=args.cookies,
        cookies_from_browser=args.cookies_from_browser,
    )
    transcript_client = TranscriptClient(cookies_file=args.cookies)

    scraper = YouTubePlaylistScraper(
        yt_client=yt_client,
        transcript_client=transcript_client,
        languages=languages,
        fetch_video_details=not args.no_details,
        fetch_transcripts=not args.no_transcripts,
        delay_seconds=args.delay,
        progress_callback=log,
    )

    interrupted = False
    try:
        result = scraper.scrape(
            args.url,
            max_playlists=args.max_playlists,
            max_videos_per_playlist=args.max_videos,
            playlist_filter=args.playlist_filter,
        )
    except KeyboardInterrupt:
        interrupted = True
        print("\nExecução interrompida pelo usuário (Ctrl+C).", file=sys.stderr)
        if scraper.last_result is None or not scraper.last_result.playlists:
            return 130
        result = scraper.last_result
    except Exception as exc:  # noqa: BLE001
        print(f"Erro durante o scraping: {exc}", file=sys.stderr)
        return 1

    channel_slug = slugify(result.channel_name or "youtube-channel")
    output_dir = Path(args.output) if args.output else Path("output") / channel_slug

    written = export_all(result, output_dir, formats=formats)

    total_videos = sum(len(pl.videos) for pl in result.playlists)
    transcripts_ok = sum(
        1
        for pl in result.playlists
        for v in pl.videos
        if v.transcript and v.transcript.text
    )

    status_label = "Parcial (interrompido)" if interrupted else "Concluído"
    print(f"{status_label}! Canal: {result.channel_name or 'N/A'}")
    print(f"Playlists extraídas: {len(result.playlists)}")
    print(f"Vídeos extraídos: {total_videos}")
    if not args.no_transcripts:
        print(f"Transcrições obtidas: {transcripts_ok}/{total_videos}")
    print(f"Arquivos salvos em: {output_dir.resolve()}")
    for fmt, target in written.items():
        if isinstance(target, list):
            print(f"  - {fmt}: {len(target)} arquivo(s) em {output_dir / 'playlists'}")
        else:
            print(f"  - {fmt}: {target}")

    if result.errors:
        print("\nAvisos/Bloqueios encontrados:", file=sys.stderr)
        for err in result.errors:
            print(f"  - {err}", file=sys.stderr)
        print(
            "\nDica: quando o YouTube exigir login ('Sign in to confirm you're not a bot'), "
            "autentique com --cookies-from-browser chrome (ou firefox) ou --cookies cookies.txt.\n"
            "Se precisar apenas da lista de playlists e links dos vídeos sem detalhes/transcrições, "
            "use --no-details --no-transcripts.",
            file=sys.stderr,
        )
        return 2

    return 130 if interrupted else 0


if __name__ == "__main__":
    raise SystemExit(main())
