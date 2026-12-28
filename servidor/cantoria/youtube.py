"""Busca e download pelo yt-dlp, sempre em processo separado (ele se atualiza sozinho)."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from . import config

log = logging.getLogger("cantoria")
VIDEO = re.compile(r"^[A-Za-z0-9_-]{11}$")
_cache: dict[str, tuple[float, list]] = {}
_vagas = threading.BoundedSemaphore(3)


class Falha(Exception):
    """Mensagem já pronta para a pessoa ler."""


def id_do_link(s: str) -> str | None:
    s = s.strip()
    if VIDEO.match(s):
        return s
    m = re.search(
        r"(?:youtu\.be/|youtube(?:-nocookie)?\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|embed/|live/))"
        r"([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])", s)
    return m[1] if m else None


def _pasta() -> Path:
    return config.DADOS / "yt-dlp"


def _comando() -> tuple[list[str], dict]:
    if config.YTDLP:
        return config.YTDLP, dict(os.environ)
    amb = dict(os.environ)
    if (_pasta() / "yt_dlp").is_dir():
        amb["PYTHONPATH"] = str(_pasta())
    cmd = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-warnings"]
    bolachas = config.DADOS / "cookies.txt"
    if bolachas.is_file():
        cmd += ["--cookies", str(bolachas)]
    return cmd, amb


def atualizar() -> None:
    """O YouTube muda toda hora: sem isto os downloads param de funcionar em semanas."""
    if config.YTDLP:
        return
    r = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--upgrade",
         "--target", str(_pasta()), "yt-dlp[default]"],
        capture_output=True, text=True, timeout=600,
    )
    log.info("yt-dlp atualizado" if r.returncode == 0 else f"yt-dlp não atualizou: {r.stderr[-300:]}")


def _explicar(erro: str) -> str:
    e = erro.lower()
    if "not a bot" in e or "sign in to confirm" in e and "age" not in e:
        return "O YouTube pediu verificação e bloqueou o download. Tente mais tarde ou use cookies.txt."
    if "age" in e and ("confirm" in e or "restricted" in e):
        return "O vídeo tem restrição de idade. Escolha outra versão da música."
    if "private" in e:
        return "O vídeo é privado. Escolha outra versão."
    if "country" in e or "not available" in e or "unavailable" in e:
        return "O vídeo não está disponível no Brasil. Escolha outra versão."
    if "drm" in e:
        return "O vídeo é protegido e não pode ser baixado. Escolha outra versão."
    if "resolve" in e or "connection" in e or "timed out" in e or "proxy" in e:
        return "O servidor ficou sem internet durante o download."
    return "O YouTube recusou o download. Tente de novo ou escolha outra versão."


def _json(args: list[str], prazo: int) -> dict:
    cmd, amb = _comando()
    try:
        r = subprocess.run([*cmd, *args], capture_output=True, text=True, timeout=prazo, env=amb)
    except subprocess.TimeoutExpired:
        raise Falha("O YouTube demorou demais para responder.") from None
    if r.returncode or not r.stdout.strip():
        log.warning("yt-dlp: %s", r.stderr[-500:])
        raise Falha(_explicar(r.stderr))
    return json.loads(r.stdout.strip().splitlines()[-1])


def buscar(q: str, n: int = 15) -> list[dict]:
    q = re.sub(r"\s+", " ", q).strip()[:120]
    if not q:
        return []
    chave = q.lower()
    if (c := _cache.get(chave)) and c[0] > time.time() - 3600:
        return c[1]
    with _vagas:
        # Sem o idioma, "evidencias" traz a música em espanhol, e não Chitãozinho & Xororó.
        d = _json(["--extractor-args", "youtube:lang=pt", "--flat-playlist", "-J", "--", f"ytsearch{n}:{q}"], 45)
    saida = []
    for e in d.get("entries") or []:
        dur = e.get("duration") or 0
        if not VIDEO.match(e.get("id") or "") or not 45 <= dur <= config.DURACAO_MAX:
            continue
        saida.append({
            "video": e["id"], "titulo": e.get("title") or "", "duracao": dur,
            "canal": e.get("channel") or e.get("uploader") or "",
            # versões já sem voz não servem: não há canto para separar nem para dar nota
            "karaoke": bool(re.search(r"karaok|playback|instrumental|\bcifra\b|\baula\b", e.get("title") or "", re.I)),
        })
    saida.sort(key=lambda x: x["karaoke"])
    if len(_cache) > 500:
        _cache.clear()
    _cache[chave] = (time.time(), saida)
    return saida


def detalhes(video: str) -> dict:
    d = _json(["-J", "--no-playlist", "--", f"https://www.youtube.com/watch?v={video}"], 60)
    if d.get("is_live"):
        raise Falha("É uma transmissão ao vivo.")
    if (d.get("duration") or 0) > config.DURACAO_MAX:
        raise Falha(f"O vídeo passa de {config.DURACAO_MAX // 60} minutos.")
    return {
        "titulo": d.get("title") or video, "canal": d.get("channel") or d.get("uploader") or "",
        "duracao": d.get("duration") or 0,
        # Só vem preenchido em vídeos de gravadora; é o melhor dado que existe.
        "musica": d.get("track") or "", "artista": (d.get("artists") or [d.get("artist") or ""])[0],
    }


def baixar(video: str, pasta: Path, formato: str, nome: str, progresso: Callable[[float], None]) -> Path:
    cmd, amb = _comando()
    p = subprocess.Popen(
        [*cmd, "--no-playlist", "--newline", "--no-part", "--force-overwrites",
         "--max-filesize", "500M", "--write-thumbnail", "--convert-thumbnails", "jpg",
         "--progress-template", "download:PROG %(progress._percent_str)s",
         "-f", formato, "-o", str(pasta / f"{nome}.%(ext)s"),
         "--", f"https://www.youtube.com/watch?v={video}"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=amb,
    )
    relogio = threading.Timer(900, p.kill)
    relogio.start()
    erros: list[str] = []
    leitor = threading.Thread(target=lambda: erros.extend(p.stderr), daemon=True)
    leitor.start()
    try:
        for linha in p.stdout:
            if m := re.search(r"PROG\s+([\d.]+)%", linha):
                progresso(float(m[1]) / 100)
        p.wait()
    finally:
        relogio.cancel()
    leitor.join(5)
    achados = [f for f in pasta.glob(f"{nome}.*") if f.suffix not in (".jpg", ".webp", ".png", ".json")]
    if p.returncode or not achados:
        erro = "".join(erros)
        log.warning("yt-dlp %s: %s", video, erro[-500:])
        raise Falha(_explicar(erro))
    return achados[0]
