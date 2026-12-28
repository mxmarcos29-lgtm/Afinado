"""Normalização de letras em português (e línguas próximas) para o alinhador.

O alinhador ouve letra por letra, então o texto precisa virar aquilo que é de fato cantado:
números por extenso, abreviações abertas e só caracteres que o modelo conhece.
"""

from __future__ import annotations

import re
import unicodedata

_UNI = (
    "zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze "
    "dezesseis dezessete dezoito dezenove"
).split()
_DEZ = "_ _ vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
_CEM = (
    "_ cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos"
).split()


def por_extenso(n: int) -> str:
    """0 a 999.999 por extenso em português do Brasil."""
    if n < 20:
        return _UNI[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DEZ[d] + (f" e {_UNI[u]}" if u else "")
    if n == 100:
        return "cem"
    if n < 1000:
        c, r = divmod(n, 100)
        return _CEM[c] + (f" e {por_extenso(r)}" if r else "")
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        mil = "mil" if m == 1 else f"{por_extenso(m)} mil"
        if not r:
            return mil
        liga = " e " if r < 100 or r % 100 == 0 else " "
        return mil + liga + por_extenso(r)
    return " ".join(_UNI[int(c)] for c in str(n))


_ING = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen"
).split()
_INGD = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _extenso_en(n: int) -> str:
    if n < 20:
        return _ING[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _INGD[d] + (f" {_ING[u]}" if u else "")
    if n < 1000:
        c, r = divmod(n, 100)
        return f"{_ING[c]} hundred" + (f" {_extenso_en(r)}" if r else "")
    return " ".join(_ING[int(c)] for c in str(n))


_ABREV = {"pt": {"&": "e", "%": "por cento", "sr.": "senhor", "sra.": "senhora", "dr.": "doutor"},
          "en": {"&": "and", "%": "percent"}}
_APOSTROFOS = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'"})


def cantado(palavra: str, vocab: set[str], lingua: str = "pt") -> str:
    """O que a palavra soa, só com caracteres do modelo. Vazio quando não há nada a cantar."""
    p = unicodedata.normalize("NFC", palavra).translate(_APOSTROFOS).lower()
    p = _ABREV.get(lingua, {}).get(p, p)
    ext = _extenso_en if lingua == "en" else por_extenso
    p = re.sub(r"\d+", lambda m: f" {ext(int(m[0]))} ", p)
    saida = []
    for c in p:
        if c in vocab and (c.isalpha() or c == "'"):
            saida.append(c)
        elif c.isalpha():  # letra fora do vocabulário: tenta sem o acento
            base = unicodedata.normalize("NFD", c)[0]
            if base in vocab:
                saida.append(base)
    return "".join(saida).strip("'")


# Palavras que só (ou quase só) existem em cada língua; bastam para letras de música.
_MARCAS = {
    "pt": "não você uma pra meu minha são está também só até coração que eu com seu sua mais "
          "quando então vou tô cê nós ela ele dos das ao num numa pelo pela sem saudade foi",
    "en": "the you and i'm don't my it's your is of to in me that love with we are for what can't "
          "know this be on all when i was have",
    "es": "el los las y con una mi tu yo pero cuando corazón qué más está quiero eres muy sin "
          "por como en del al hay",
}
_MARCAS = {k: set(v.split()) for k, v in _MARCAS.items()}


def detectar_lingua(texto: str) -> str:
    """pt, en ou es. Na dúvida, português."""
    ps = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", texto.translate(_APOSTROFOS).lower())
    if not ps:
        return "pt"
    pontos = {k: sum(p in v for p in ps) for k, v in _MARCAS.items()}
    pontos["pt"] += 2 * sum(bool(re.search("[ãõç]|lh|nh", p)) for p in ps) + 0.5
    pontos["es"] += 2 * sum("ñ" in p for p in ps)
    return max(pontos, key=pontos.get)
