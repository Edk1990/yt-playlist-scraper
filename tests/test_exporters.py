"""Testes unitários dos exportadores JSON, CSV e Markdown."""

import csv
import json
from pathlib import Path

from yt_playlist_scraper.exporters import export_all, unify_output_directory
from yt_playlist_scraper.models import (
    ChannelScrapeResult,
    PlaylistData,
    TranscriptData,
    VideoData,
)


def test_export_all_creates_json_csv_and_markdown(tmp_path: Path) -> None:
    result = ChannelScrapeResult(
        source_url="https://www.youtube.com/@Canal/playlists",
        normalized_url="https://www.youtube.com/@Canal/playlists",
        scraped_at="2026-12-26T20:00:00+00:00",
        channel_name="Canal Demo",
        channel_id="UC_DEMO",
        playlists=[
            PlaylistData(
                id="PL_DEMO",
                title="Playlist de Testes",
                url="https://www.youtube.com/playlist?list=PL_DEMO",
                videos=[
                    VideoData(
                        id="VID_1",
                        title="Primeiro Vídeo",
                        url="https://www.youtube.com/watch?v=VID_1",
                        position=1,
                        duration_seconds=90,
                        duration_label="01:30",
                        view_count=500,
                        upload_date="20261220",
                        description="Descrição completa do vídeo.",
                        transcript=TranscriptData(
                            language="pt",
                            is_generated=False,
                            text="Texto completo da transcrição.",
                        ),
                    )
                ],
            )
        ],
    )

    written = export_all(result, tmp_path)

    json_path = written["json"]
    csv_path = written["csv"]
    md_files = written["markdown"]
    txt_path = written["txt"]

    assert isinstance(json_path, Path) and json_path.exists()
    assert isinstance(csv_path, Path) and csv_path.exists()
    assert isinstance(md_files, list) and len(md_files) == 1 and md_files[0].exists()
    assert isinstance(txt_path, Path) and txt_path.exists()

    parsed_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed_json["channel_name"] == "Canal Demo"
    assert parsed_json["playlists"][0]["videos"][0]["transcript"]["text"] == "Texto completo da transcrição."

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["video_title"] == "Primeiro Vídeo"
    assert rows[0]["transcript_text"] == "Texto completo da transcrição."

    md_content = md_files[0].read_text(encoding="utf-8")
    assert "# Playlist de Testes" in md_content
    assert "Texto completo da transcrição." in md_content

    txt_content = txt_path.read_text(encoding="utf-8")
    assert "CANAL: Canal Demo" in txt_content
    assert "# Playlist de Testes" in txt_content
    assert "Texto completo da transcrição." in txt_content


def test_unify_output_directory_merges_multiple_extractions(tmp_path: Path) -> None:
    for channel_slug, title_a, title_b in [
        ("canal-a", "A1", "A2"),
        ("canal-b", "B1", "B2"),
    ]:
        pl_dir = tmp_path / channel_slug / "playlists"
        pl_dir.mkdir(parents=True)
        (pl_dir / "02-segunda.md").write_text(f"# {title_b}\nConteúdo 2", encoding="utf-8")
        (pl_dir / "01-primeira.md").write_text(f"# {title_a}\nConteúdo 1", encoding="utf-8")

    created = unify_output_directory(tmp_path)
    assert len(created) == 2

    a_txt = (tmp_path / "canal-a" / "playlists_unificado.txt").read_text(encoding="utf-8")
    assert a_txt.index("# A1") < a_txt.index("# A2")

    b_txt = (tmp_path / "canal-b" / "playlists_unificado.txt").read_text(encoding="utf-8")
    assert b_txt.index("# B1") < b_txt.index("# B2")
