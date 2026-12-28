"""Do título bagunçado do YouTube para artista e música."""

from __future__ import annotations

import re
import unicodedata

_ENFEITE = re.compile(
    r"""\b(clipe|v[ií]deo\s*clipe|videoclipe|oficial|official|music\s+video|video|v[ií]deo|audio|[áa]udio|
    lyrics?|letras?|legendad[oa]|legendas?|tradu[cç][aã]o|hd|hq|4k|full\s*hd|remaster(ed|izado)?|visuali[sz]er|
    webclipe|lan[cç]amento|ao\s+vivo|live|ac[uú]stico|dvd|karaok[eê]|playback|instrumental|
    (19|20)\d\d)\b""",
    re.I | re.X,
)
_FEAT = re.compile(r"\s*[\(\[]?\b(feat|ft|part|participa[cç][aã]o|com\s+participa[cç][aã]o)\b\.?.*$", re.I)


def simples(s: str) -> str:
    """Minúsculas, sem acento nem pontuação: para comparar."""
    s = unicodedata.normalize("NFD", s.lower().replace("&", " e "))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def parecidos(a: str, b: str) -> float:
    """0 a 1, por palavras em comum; tolera palavras a mais de um dos lados."""
    x, y = set(simples(a).split()), set(simples(b).split())
    if not x or not y:
        return 0.0
    c = len(x & y)
    return 0.6 * c / min(len(x), len(y)) + 0.4 * c / max(len(x), len(y))


def limpar(s: str) -> str:
    # Parênteses e colchetes só saem quando o conteúdo é enfeite ("Clipe Oficial", "Ao Vivo").
    def par(m: re.Match) -> str:
        return " " if _ENFEITE.search(m[1]) or _FEAT.match(m[1]) else m[0]

    s = re.sub(r"[\(\[\{]([^\)\]\}]*)[\)\]\}]", par, s)
    s = _FEAT.sub("", s)
    s = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF♪♫®™]", " ", s)
    partes = re.split(r"\s+[|•·]\s+", s)
    boas = [p for p in partes if simples(_ENFEITE.sub(" ", p))] or partes
    s = " - ".join(boas)
    s = re.sub(
        r"(\s+[-–—]\s+|\s+)(clipe\s+oficial|v[ií]deo\s*clipe\s+oficial|official\s+(music\s+)?video|"
        r"official\s+audio|[áa]udio\s+oficial|ao\s+vivo(\s+em\s+.*)?|lyric\s+video|com\s+letra)\s*$",
        "", s, flags=re.I,
    )
    return re.sub(r"\s{2,}", " ", s).strip(" -–—|\"'“”")


def separar(titulo: str, canal: str = "") -> tuple[str, str]:
    """(artista, música). O padrão é "Artista - Música"; o canal desempata."""
    canal_l = re.sub(r"\s*(- topic|- tema|vevo|oficial|official)\s*$", "", canal, flags=re.I).strip()
    canal_l = re.sub(r"(?i)vevo$", "", canal_l)
    # "Ainda Bem" Marisa Monte - Clipe Oficial
    if (m := re.match(r"\s*[\"“]([^\"“”]{2,})[\"”]\s+(?![-–—|])(.+)", titulo)) and limpar(m[2]):
        return limpar(m[2]), m[1].strip()
    t = limpar(titulo)
    if re.search(r"- (topic|tema)$", canal, re.I):
        return canal_l, t
    ps = [p.strip(" \"'“”") for p in re.split(r"\s+[-–—]\s+|\s*:\s+", t) if p.strip()]
    if len(ps) >= 2:
        a, b = ps[0], ps[1]
        junto = simples(canal_l).replace(" ", "")
        na = simples(a).replace(" ", "")
        nb = simples(re.sub(r"\(.*?\)", "", b)).replace(" ", "")
        if junto and nb and (nb in junto or (len(junto) > 3 and junto in nb)) and not (na in junto or junto in na):
            a, b = b, a
        return a, b
    return canal_l, t
