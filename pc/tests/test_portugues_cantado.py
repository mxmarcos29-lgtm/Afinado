"""Casos difíceis com voz sintética em português. Precisa dos modelos e da música sintética:

    MODELOS=pasta SOM=pasta pytest tests/test_portugues_cantado.py
"""

import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
M, SOM = os.environ.get("MODELOS"), os.environ.get("SOM")
pytestmark = pytest.mark.skipif(not (M and SOM), reason="defina MODELOS e SOM")


@pytest.fixture(scope="module")
def cena():
    import soundfile as sf
    import soxr

    from cantoria_pc.processar import Oficina

    voz = sf.read(Path(SOM) / "voz.flac", dtype="float32")[0]
    voz = voz + np.random.default_rng(1).normal(0, 0.002, len(voz)).astype(np.float32)  # resto da separação
    gab = json.loads((Path(SOM) / "gabarito.json").read_text())
    of = Oficina(Path(M), usar_gpu=False)
    v16 = soxr.resample(voz, 44100, 16000).astype(np.float32)

    def rodar(linhas, fonte="LRCLIB"):
        letra = linhas and {"fonte": fonte, "linhas": [{"t": t, "texto": x} for t, x in linhas]}
        return of.sincronizar(v16, letra, lambda *_: None)

    versos = {}
    for li, p, ini, _, _ in gab:
        versos.setdefault(li, [ini, []])[1].append(p)
    return rodar, gab, [(t, " ".join(p)) for t, p in versos.values()]


def erros(letra, gab, so=None):
    ps = [p for l in letra["linhas"] for p in l["palavras"]]
    alvo = [g for g in gab if so is None or g[0] in so]
    i, saida = 0, []
    for g in alvo:
        while i < len(ps) and ps[i][0] != g[1]:
            i += 1
        assert i < len(ps), g
        saida.append(abs(ps[i][1] - g[2]))
        i += 1
    return np.array(saida)


def test_verso_que_ninguem_canta(cena):
    rodar, gab, v = cena
    letra, _ = rodar(v[:3] + [(v[3][0] - 0.5, "Esse verso não existe na gravação")] + v[3:])
    e = erros(letra, gab)
    assert np.median(e) < 0.08 and (e > 0.3).mean() < 0.1, e


def test_canto_que_nao_esta_na_letra(cena):
    rodar, gab, v = cena
    letra, _ = rodar(v[:2] + v[4:])
    e = erros(letra, gab, {0, 1, 4, 5, 6, 7})
    assert np.median(e) < 0.08 and (e > 0.3).mean() < 0.1, e


def test_letra_corrida_sem_tempos_e_sem_acento(cena):
    import unicodedata

    rodar, gab, v = cena
    sem = "".join(c for c in unicodedata.normalize("NFD", " ".join(t for _, t in v)) if not unicodedata.combining(c))
    letra, lingua = rodar([(None, sem)])
    ini = [p[1] for l in letra["linhas"] for p in l["palavras"]]
    assert lingua == "pt" and np.median(np.abs(np.array(ini) - [g[2] for g in gab])) < 0.08


def test_sem_letra_escreve_de_ouvido(cena):
    rodar, gab, _ = cena
    letra, lingua = rodar(None)
    ouvidas = [p[0].lower().strip(",.!?") for l in letra["linhas"] for p in l["palavras"]]
    certas = {g[1].lower() for g in gab}
    print("\n".join(" ".join(p[0] for p in l["palavras"]) for l in letra["linhas"]))
    assert letra["fonte"] == "Escrita de ouvido" and lingua == "pt"
    assert len(certas & set(ouvidas)) / len(certas) > 0.6


def test_letra_de_outra_musica_e_trocada(cena):
    rodar, _, v = cena
    errada = ["Chove lá fora devagar", "Ninguém atende o telefone", "Fecho a janela do quarto", "O trem partiu sem avisar",
              "Guardei teu nome num papel", "E a cidade inteira dorme", "Cinco da manhã no relógio", "Bebo o café já frio"]
    letra, _ = rodar([(t, x) for (t, _), x in zip(v, errada, strict=True)])
    assert letra["fonte"] == "Escrita de ouvido"
