import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from cantoria_pc.alinhar import requebrar  # noqa: E402
from cantoria_pc.texto import cantado, detectar_lingua, por_extenso  # noqa: E402
from cantoria_pc.transcrever import versos  # noqa: E402

V = set("abcdefghijklmnopqrstuvwxyzáàâãéêíóôõúüçñ'")


@pytest.mark.parametrize(("n", "s"), [
    (7, "sete"), (16, "dezesseis"), (21, "vinte e um"), (100, "cem"), (101, "cento e um"), (365, "trezentos e sessenta e cinco"),
    (1000, "mil"), (1985, "mil novecentos e oitenta e cinco"), (2000, "dois mil"), (2024, "dois mil e vinte e quatro"),
])
def test_numeros(n, s):
    assert por_extenso(n) == s


@pytest.mark.parametrize(("p", "s"), [
    ("Coração,", "coração"), ("CORAÇÃO", "coração"), ("d’água", "d'água"), ("guarda-chuva", "guardachuva"), ("24", "vinteequatro"),
    ("&", "e"), ("—", ""), ("Ñandú", "ñandú"), ("Zoë", "zoe"), ("tô", "tô"), ("'cê", "cê"),
])
def test_cantado(p, s):
    assert cantado(p, V) == s


def test_numero_em_ingles():
    assert cantado("99", V, "en") == "ninetynine"


@pytest.mark.parametrize(("t", "l"), [
    ("Chega de saudade, a realidade é que sem ela não há paz", "pt"), ("Eu quero ver você dançar", "pt"), ("Lá vem o sol", "pt"),
    ("Yesterday all my troubles seemed so far away, now I need the love", "en"), ("Bailando con tu cuerpo, no quiero más, corazón", "es"), ("la la la", "pt"),
])
def test_lingua(t, l):
    assert detectar_lingua(t) == l


def test_versos():
    ls = versos([[1.0, 6.0, "Não vá embora. Fica aqui"], [9, 12, "Legendas pela comunidade Amara.org"], [20, 25, "lá " * 60]])
    assert [(l["t"], l["texto"]) for l in ls] == [(1.0, "Não vá embora"), (None, "Fica aqui")]


def test_requebrar_na_respiracao():
    def p(t, ini):
        return [t, ini, ini + 0.3]
    ls = requebrar([{"certeza": 1, "palavras": [p("não", 0), p("vá", 0.4), p("embora,", 0.8), p("fica", 3.0), p("aqui", 3.4)]}])
    assert [" ".join(x[0] for x in l["palavras"]) for l in ls] == ["Não vá embora", "Fica aqui"]
