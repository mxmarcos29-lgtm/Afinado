"""Busca de letras sincronizadas no LRCLIB (base aberta, sem cadastro)."""

from __future__ import annotations

import re
import threading
import time

import httpx

from . import VERSAO, config
from .titulos import parecidos, simples

_trava = threading.Lock()
_ultimo = 0.0


def _pedir(caminho: str, **q) -> list | dict | None:
    """Um pedido por vez, com folga: é um serviço comunitário e gratuito."""
    global _ultimo
    with _trava:
        espera = _ultimo + 0.25 - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        try:
            for tentativa in range(3):
                try:
                    r = httpx.get(config.LRCLIB + caminho, params=q, timeout=20,
                                  headers={"User-Agent": f"Cantoria/{VERSAO}"})
                except httpx.TransportError:
                    if tentativa == 2:
                        raise
                    time.sleep(1.5 * (tentativa + 1))
                    continue
                if r.status_code == 404:
                    return None
                if r.status_code in (429, 500, 502, 503) and tentativa < 2:
                    time.sleep(1.5 * (tentativa + 1))
                    continue
                r.raise_for_status()
                return r.json()
        finally:
            _ultimo = time.monotonic()
    return None


def ler_lrc(s: str) -> list[dict]:
    """[{t, texto}] em ordem. Aceita vários tempos por linha e ignora marcas por palavra."""
    desl = 0.0
    if m := re.search(r"\[offset:\s*([+-]?\d+)\s*\]", s, re.I):
        desl = -int(m[1]) / 1000
    saida = []
    for linha in s.splitlines():
        ts = re.findall(r"\[(\d+):(\d+(?:[.:]\d+)?)\]", linha)
        if not ts:
            continue
        texto = re.sub(r"\[[^\]]*\]|<\d+:\d+(?:[.:]\d+)?>", "", linha).strip()
        for m, seg in ts:
            t = int(m) * 60 + float(seg.replace(":", ".")) + desl
            saida.append({"t": round(max(0.0, t), 3), "texto": texto})
    return sorted(saida, key=lambda x: x["t"])


_ROTULO = re.compile(
    r"^[\[\(]?\s*(refr[aã]o|verso|ponte|intro(du[cç][aã]o)?|final|solo|pr[eé]-?refr[aã]o|chorus|verse|"
    r"bridge|outro|hook|instrumental)\s*\d*\s*(\d+\s*x|x\s*\d+)?\s*:?\s*[\]\)]?$", re.I)


def ler_texto(s: str) -> list[dict]:
    """Letra sem tempos. Tira rótulos como [Refrão] e abre repetições como "(2x)"."""
    saida = []
    for linha in s.splitlines():
        linha = linha.strip()
        if not linha or _ROTULO.match(linha):
            continue
        n = 1
        if m := re.search(r"\s*[\(\[]?\b(?:(\d)\s*x|x\s*(\d)|bis)\b[\)\]]?\s*$", linha, re.I):
            n = min(4, int(m[1] or m[2] or 2))
            linha = linha[: m.start()].strip()
        if linha:
            saida += [{"t": None, "texto": linha}] * max(1, n)
    return saida


def ler(s: str) -> list[dict]:
    return ler_lrc(s) if re.search(r"^\s*\[\d+:\d+", s, re.M) else ler_texto(s)


def nota(c: dict, titulo: str, artista: str, duracao: float) -> float:
    """Quanto um resultado combina com a música. Testa também artista e título trocados."""
    ct, ca = c.get("trackName") or "", c.get("artistName") or ""
    direto = parecidos(ct, titulo) * 0.6 + (parecidos(ca, artista) if artista else 0.3) * 0.4
    trocado = parecidos(ct, artista) * 0.6 + parecidos(ca, titulo) * 0.4
    v = max(direto, trocado - 0.05)
    if duracao and c.get("duration"):
        d = abs(c["duration"] - duracao)
        v += 0.25 if d <= 2 else 0.15 if d <= 6 else 0.0 if d <= 20 else -0.15 if d <= 60 else -0.4
    v += 0.2 if c.get("syncedLyrics") else 0.0
    return v


def procurar(titulo: str, artista: str, duracao: float = 0, livre: str = "") -> list[dict]:
    """Candidatas da melhor para a pior."""
    achadas: dict[int, dict] = {}
    buscas = [{"track_name": titulo, "artist_name": artista}] if artista else []
    if artista:
        buscas.append({"track_name": artista, "artist_name": titulo})
        # Duplas: "Chitãozinho & Xororó" às vezes está só com o primeiro nome, ou com "e".
        primeiro = re.split(r"\s*(?:&|,|\be\b|\bfeat\b|\bpart\b)\s*", artista, flags=re.I)[0]
        if primeiro and simples(primeiro) != simples(artista):
            buscas.append({"q": f"{titulo} {primeiro}"})
    buscas.append({"q": livre or f"{titulo} {artista}".strip()})
    for i, b in enumerate(buscas):
        for c in _pedir("/api/search", **b) or []:
            if c.get("syncedLyrics") or c.get("plainLyrics"):
                achadas[c["id"]] = c
        boas = [c for c in achadas.values() if nota(c, titulo, artista, duracao) >= 1.2]
        if boas and not livre and (i or not artista):
            break
    saida = []
    for c in achadas.values():
        saida.append({
            "id": c["id"], "titulo": c.get("trackName") or "", "artista": c.get("artistName") or "",
            "album": c.get("albumName") or "", "duracao": c.get("duration") or 0,
            "sincronizada": bool(c.get("syncedLyrics")),
            "texto": c.get("syncedLyrics") or c.get("plainLyrics"),
            "nota": round(nota(c, titulo, artista, duracao), 3),
        })
    return sorted(saida, key=lambda c: -c["nota"])


ACEITAVEL = 0.62


def trocados(cs: list[dict], titulo: str, artista: str) -> bool:
    """O YouTube tem "Artista - Música" e "Música - Artista". Quem desempata é a maioria da base de letras."""
    def votos(t: str, a: str) -> int:
        return sum(parecidos(c["titulo"], t) > 0.75 and parecidos(c["artista"], a) > 0.75 for c in cs)
    return bool(artista) and votos(artista, titulo) > votos(titulo, artista)


def melhor(titulo: str, artista: str, duracao: float) -> dict | None:
    cs = procurar(titulo, artista, duracao)
    if trocados(cs, titulo, artista):
        for c in cs:  # a ordem certa vale mais que um cadastro errado com a mesma duração
            c["nota"] -= 0.3 * (parecidos(c["titulo"], artista) < 0.75)
        cs.sort(key=lambda c: -c["nota"])
    return cs[0] if cs and cs[0]["nota"] >= ACEITAVEL else None


def montar(linhas: list[dict], duracao: float, fonte: str) -> dict:
    """Letra pronta para o palco só com os tempos das linhas; as palavras são estimadas."""
    saida = []
    for i, l in enumerate(linhas):
        if not l["texto"] or l["t"] is None:
            continue
        prox = next((x["t"] for x in linhas[i + 1 :] if x["t"] is not None and x["t"] > l["t"]), duracao)
        ps = l["texto"].split()
        letras = [len(p) + 1 for p in ps]
        dur = min(max(0.6, prox - l["t"] - 0.1), 0.09 * sum(letras) + 1.5)
        t, palavras = l["t"], []
        for p, n in zip(ps, letras, strict=True):
            f = t + dur * n / sum(letras)
            palavras.append([p, round(t, 3), round(f, 3)])
            t = f
        saida.append({"ini": l["t"], "fim": round(l["t"] + dur, 3), "certeza": None, "palavras": palavras})
    return {"fonte": fonte, "estimada": True, "linhas": saida}
