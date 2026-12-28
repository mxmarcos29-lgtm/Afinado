from __future__ import annotations

import os
from pathlib import Path

DADOS = Path(os.environ.get("CANTORIA_DADOS", "dados")).resolve()
MUSICAS = DADOS / "musicas"
WEB = Path(os.environ.get("CANTORIA_WEB", Path(__file__).parents[2] / "web" / "dist"))
PC = Path(os.environ.get("CANTORIA_PROGRAMA_PC", Path(__file__).parents[2] / "pc"))
SENHA = os.environ.get("CANTORIA_SENHA", "").strip()
CHAVE_PC = os.environ.get("CANTORIA_CHAVE_PC", "").strip()
LRCLIB = os.environ.get("CANTORIA_LRCLIB", "https://lrclib.net")
# Para testes: troca o yt-dlp por outro comando.
YTDLP = os.environ.get("CANTORIA_YTDLP", "").split()
DURACAO_MAX = int(os.environ.get("CANTORIA_DURACAO_MAX", "600"))
ESPACO_MIN = 2 * 1024**3
