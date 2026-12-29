from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from cantoria_pc import modelos, motor, processar, separar

R = np.random.default_rng(1)


class Modelo:
    """Diz que a voz é metade da música. Com estraga, erra como uma placa de vídeo ruim."""

    def __init__(self, estraga=lambda y: y):
        self.estraga, self.vezes = estraga, 0

    def get_inputs(self):
        return [SimpleNamespace(name="mix_spec")]

    def run(self, _saidas, entrada):
        self.vezes += 1
        x = entrada["mix_spec"]
        assert x.shape == (1, 4, 1025, 801) and x.dtype == np.float32
        return [self.estraga(x * 0.5)]


@pytest.mark.parametrize("segundos", [0.5, 3, 8, 13.37])
def test_emendas_nao_mudam_o_som(segundos):
    som, andou = R.normal(0, 0.1, (2, int(segundos * 44100))).astype(np.float32), []
    voz, inst = separar.Roformer(Modelo())(som, andou.append)
    assert voz.shape == som.shape and np.abs(voz - som / 2).max() < 1e-4 and np.allclose(voz + inst, som, atol=1e-6)
    assert andou[-1] == 1 and andou == sorted(andou)


@pytest.mark.parametrize("estraga, presta", [
    (lambda y: y * (1 + 1e-3), True), (lambda y: -y, False), (lambda y: y * np.nan, False), (np.zeros_like, False)])
def test_confere_a_placa_de_video(tmp_path, monkeypatch, estraga, presta):
    som = R.normal(0, 0.1, (2, 44100 * 9)).astype(np.float32)
    placa, cpu = Modelo(estraga), Modelo()
    monkeypatch.setattr(processar, "placas", lambda: ["DmlExecutionProvider"])
    monkeypatch.setattr(modelos, "garantir", lambda _p, n, *_: Path(n))
    monkeypatch.setattr(separar, "carregar", lambda f, p, lote=1: separar.Roformer(cpu if p == processar.CPU else placa))
    of = processar.Oficina(tmp_path)
    voz, _ = of.separar(som, lambda _e, _x: None)
    assert np.abs(voz - som / 2).max() < 1e-3 and bool(of.gpu) == presta and of.onde == "PC"
    assert (cpu.vezes == 1) == presta  # com a placa boa, o processador só confere um trecho


def test_sem_o_modelo_novo_segue_com_o_rapido(tmp_path, monkeypatch):
    m = motor.Motor(tmp_path / "config.json", tmp_path)
    m.of, m.rapido = SimpleNamespace(rapido=False), False
    monkeypatch.setattr(modelos, "pronto", lambda _p, n: n != modelos.MELHOR)

    def garantir(*_):
        raise OSError("sem internet")

    monkeypatch.setattr(modelos, "garantir", garantir)
    m.baixar_modelos(None)
    assert m.of.rapido
    monkeypatch.setattr(modelos, "pronto", lambda _p, _n: False)  # na primeira instalação não há com o que seguir
    with pytest.raises(OSError):
        m.baixar_modelos(None)
