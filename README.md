# YouTube Channel Playlist Scraper (`yt-playlist-scraper`)

Ferramenta de linha de comando em Python para vasculhar um canal do YouTube a partir da aba `/playlists` (ou uma playlist específica) e extrair todas as playlists, vídeos, metadados, descrições completas e transcrições/legendas, exportando para **JSON**, **CSV** e **Markdown**.

## Funcionalidades

- **Descoberta automática de playlists**: aceita URL de canal (`https://www.youtube.com/@Canal`), aba de playlists (`/@Canal/playlists`), `/channel/UC...`, `@handle` ou playlist específica (`/playlist?list=...`).
- **Extração completa por vídeo**: título, URL, ID, posição na playlist, duração, visualizações, curtidas, data de publicação, tags, categorias, capítulos, thumbnail e descrição completa.
- **Transcrições / legendas**: extrai legendas manuais ou automáticas via `youtube-transcript-api` com ordem configurável de idiomas e segmentos com timestamps (`start`, `duration`, `text`).
- **Cache inteligente**: se o mesmo vídeo aparecer em várias playlists do canal, os metadados e a transcrição são buscados uma única vez.
- **Suporte a cookies do navegador**: permite autenticar com `--cookies-from-browser` ou `--cookies` quando o YouTube exigir login (`Sign in to confirm you're not a bot`).
- **Resiliência**: salva resultados parciais se houver interrupção (`Ctrl+C`) ou bloqueio temporário de legendas (`HTTP 429`), sem travar o restante da coleta.
- **Múltiplos formatos de saída**: `data.json`, `videos.csv` (compatível com Excel/Google Sheets) e `playlists/*.md` (um arquivo Markdown por playlist).

## Pré-requisitos

- Python `>= 3.10`
- Conexão com a internet

## Instalação

```bash
git clone https://github.com/Edk1990/yt-playlist-scraper.git
cd yt-playlist-scraper

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Como usar

Você pode executar via `python main.py ...` ou pelo comando instalado `yt-playlist-scraper ...`.

```bash
# 1. Extrair todas as playlists, vídeos, descrições e transcrições de um canal
.venv/bin/python main.py "https://www.youtube.com/@CursoemVideo/playlists"

# 2. Passando apenas o link do canal ou @handle (o script aponta automaticamente para /playlists)
.venv/bin/python main.py "https://www.youtube.com/@CursoemVideo"

# 3. Extrair usando cookies do navegador (recomendado quando o YouTube pedir autenticação)
.venv/bin/python main.py "https://www.youtube.com/@DevDojoBrasil" --cookies-from-browser firefox --delay 1.0

# 4. Filtrar playlists pelo título e limitar quantidade para testes rápidos
.venv/bin/python main.py "https://www.youtube.com/@CursoemVideo/playlists" --playlist-filter "Python" --max-playlists 2 --max-videos 5

# 5. Extrair uma playlist específica
.venv/bin/python main.py "https://www.youtube.com/playlist?list=PLHz_AreHm4dlKP6QQCekuIPky1CiwmdI6"

# 6. Apenas listar playlists, títulos, links e durações (modo rápido, sem detalhes nem legendas)
.venv/bin/python main.py "https://www.youtube.com/@DevDojoBrasil" --no-details --no-transcripts

# 7. Escolher diretório de saída, formatos e idiomas de transcrição
.venv/bin/python main.py "https://www.youtube.com/@Canal/playlists" -o ./meus_dados -f json,csv,md,txt -l "pt,pt-BR,en"

# 8. Unificar pastas `playlists/` já extraídas em um único `playlists_unificado.txt` por extração
.venv/bin/python main.py --unify ./output
```

## Opções da CLI

| Opção | Descrição | Padrão |
| --- | --- | --- |
| `url` | URL do canal, aba `/playlists`, `@handle` ou playlist | *(obrigatório, exceto com `--unify`)* |
| `--unify DIR` | Unifica os `.md` de `playlists/` já gerados em `playlists_unificado.txt` | nenhum |
| `-o, --output` | Diretório de saída | `./output/<nome-do-canal>` |
| `-f, --formats` | Formatos separados por vírgula (`json`, `csv`, `md`, `txt`) | `json,csv,md,txt` |
| `-l, --languages` | Prioridade de idiomas para transcrição | `pt,pt-BR,pt-PT,en,es` |
| `--max-playlists` | Máximo de playlists a extrair | sem limite |
| `--max-videos` | Máximo de vídeos por playlist | sem limite |
| `--playlist-filter` | Filtra playlists cujo título contenha o texto informado | sem filtro |
| `--no-details` | Não abre cada vídeo para buscar descrição/tags completas | `false` |
| `--no-transcripts` | Não extrai legendas/transcrições | `false` |
| `--delay` | Intervalo em segundos entre requisições de vídeos | `0.2` |
| `--cookies` | Caminho para arquivo `cookies.txt` (formato Netscape) | nenhum |
| `--cookies-from-browser` | Lê cookies do navegador (`firefox`, `chrome`, `edge`, `brave`, etc.) | nenhum |
| `-q, --quiet` | Oculta logs de progresso | `false` |

## Estrutura de saída

Por padrão, os arquivos são gravados em `output/<nome-do-canal>/`:

```text
output/nome-do-canal/
├── data.json                # Estrutura completa com canal, playlists, vídeos, descrições e transcrições com timestamps
├── videos.csv               # Planilha tabular (uma linha por vídeo em playlist, UTF-8 com BOM para Excel)
├── playlists_unificado.txt  # Todas as playlists consolidadas em um único arquivo texto
└── playlists/
    ├── 01-playlist-a.md
    └── 02-playlist-b.md
```

### Exemplo resumido do `data.json`

```json
{
  "source_url": "https://www.youtube.com/@CursoemVideo/playlists",
  "normalized_url": "https://www.youtube.com/@CursoemVideo/playlists",
  "scraped_at": "2026-12-26T21:05:00+00:00",
  "channel_name": "Curso em Vídeo",
  "channel_id": "UCrWvhVmt0Qac3HgsjQK62FQ",
  "playlists": [
    {
      "id": "PL...",
      "title": "Python 3",
      "url": "https://www.youtube.com/playlist?list=PL...",
      "video_count": 40,
      "videos": [
        {
          "id": "S9uPNppGsGo",
          "title": "Curso de Python #01",
          "url": "https://www.youtube.com/watch?v=S9uPNppGsGo",
          "position": 1,
          "duration_seconds": 1700,
          "duration_label": "28:20",
          "description": "...",
          "transcript": {
            "language": "pt",
            "is_generated": false,
            "text": "Texto completo da transcrição...",
            "segments": [
              { "text": "...", "start": 0.0, "duration": 3.5 }
            ]
          }
        }
      ]
    }
  ]
}
```

## Arquitetura do projeto

```text
.
├── main.py                              # Ponto de entrada direto (`python main.py`)
├── pyproject.toml                       # Metadados do pacote e configuração do pytest
├── requirements.txt                     # Dependências do projeto
├── src/yt_playlist_scraper/
│   ├── __init__.py
│   ├── cli.py                           # Parser de argumentos e execução da CLI
│   ├── exporters.py                     # Exportadores JSON, CSV e Markdown
│   ├── models.py                        # Dataclasses do domínio
│   ├── scraper.py                       # Orquestrador yt-dlp + youtube-transcript-api
│   └── url_utils.py                     # Normalização de URLs do YouTube e slugify
└── tests/
    ├── test_exporters.py
    ├── test_scraper.py
    └── test_url_utils.py
```

## Dicas para evitar bloqueios do YouTube

- Se aparecer `Sign in to confirm you're not a bot`, autentique passando `--cookies-from-browser firefox` (ou outro navegador onde você esteja logado no YouTube) ou `--cookies cookies.txt`.
- Em canais com dezenas de playlists, use `--delay 1.0` (ou `2.0`) ou filtre playlists específicas com `--playlist-filter` para reduzir o risco de `HTTP 429` nas transcrições.

## Testes

```bash
.venv/bin/pytest -v
```
