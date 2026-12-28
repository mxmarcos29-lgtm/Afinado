"""Separação de voz e instrumental com modelos MDX-Net em ONNX (sem PyTorch)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TAXA = 44100
HOP = 1024
QUADROS = 256


@dataclass(frozen=True)
class Receita:
    n_fft: int
    dim_f: int
    ganho: float
    alvo: str  # o que o modelo entrega: "voz" ou "instrumental"


RECEITAS = {
    "Kim_Vocal_2.onnx": Receita(7680, 3072, 1.009, "voz"),
    "UVR-MDX-NET-Voc_FT.onnx": Receita(7680, 3072, 1.021, "voz"),
    "UVR-MDX-NET-Inst_HQ_5.onnx": Receita(5120, 2560, 1.010, "instrumental"),
}


class Separador:
    def __init__(self, sessao, receita: Receita, lote: int = 1):
        self.s, self.r, self.lote = sessao, receita, lote
        self.janela = np.hanning(receita.n_fft + 1)[:-1].astype(np.float32)
        self.pedaco = HOP * (QUADROS - 1)
        self._norma = self._somar(np.repeat((self.janela**2)[None], QUADROS, 0)[None])[0]
        self._norma = np.maximum(self._norma, 1e-8)

    def _somar(self, quadros: np.ndarray) -> np.ndarray:
        """Sobreposição e soma: [n, QUADROS, n_fft] -> [n, amostras]."""
        n_fft = self.r.n_fft
        y = np.zeros((quadros.shape[0], n_fft + HOP * (QUADROS - 1)), np.float32)
        for t in range(QUADROS):
            y[:, t * HOP : t * HOP + n_fft] += quadros[:, t]
        return y

    def _ida(self, x: np.ndarray) -> np.ndarray:
        """[lote, 2, pedaco] -> [lote, 4, dim_f, QUADROS]"""
        b, m = x.shape[0], self.r.n_fft // 2
        x = np.pad(x.reshape(b * 2, -1), ((0, 0), (m, m)), mode="reflect")
        q = np.lib.stride_tricks.sliding_window_view(x, self.r.n_fft, axis=1)[:, ::HOP]
        e = np.fft.rfft(q * self.janela, axis=-1)[:, :, : self.r.dim_f].transpose(0, 2, 1)
        y = np.stack([e.real, e.imag], 1).astype(np.float32)
        y = y.reshape(b, 4, self.r.dim_f, QUADROS)
        y[:, :, :3] = 0
        return y

    def _volta(self, y: np.ndarray) -> np.ndarray:
        b, m = y.shape[0], self.r.n_fft // 2
        y = y.reshape(b * 2, 2, self.r.dim_f, QUADROS)
        e = np.zeros((b * 2, QUADROS, m + 1), np.complex64)
        e[:, :, : self.r.dim_f] = (y[:, 0] + 1j * y[:, 1]).transpose(0, 2, 1)
        q = np.fft.irfft(e, n=self.r.n_fft, axis=-1).astype(np.float32) * self.janela
        x = self._somar(q) / self._norma
        return x[:, m:-m].reshape(b, 2, self.pedaco)

    def __call__(
        self, som: np.ndarray, progresso: Callable[[float], None] = lambda _: None
    ) -> tuple[np.ndarray, np.ndarray]:
        """som [2, n] em 44,1 kHz -> (voz, instrumental), que somados dão o original."""
        n = som.shape[1]
        borda = self.r.n_fft // 2
        util = self.pedaco - 2 * borda
        passo = util // 2
        pico = float(np.abs(som).max()) or 1.0
        x = np.pad(som / pico, ((0, 0), (borda + passo, self.pedaco + passo))).astype(np.float32)
        inicios = list(range(0, n + passo, passo))
        peso = np.hanning(util + 2)[1:-1].astype(np.float32)
        soma, pesos = np.zeros_like(x), np.zeros(x.shape[1], np.float32)
        nome = self.s.get_inputs()[0].name
        for i in range(0, len(inicios), self.lote):
            grupo = inicios[i : i + self.lote]
            ent = self._ida(np.stack([x[:, a : a + self.pedaco] for a in grupo]))
            sai = self._volta(self.s.run(None, {nome: ent})[0])
            for a, y in zip(grupo, sai, strict=True):
                c = slice(a + borda, a + borda + util)
                soma[:, c] += y[:, borda : borda + util] * peso
                pesos[c] += peso
            progresso(min(1.0, (i + len(grupo)) / len(inicios)))
        alvo = soma / np.maximum(pesos, 1e-6)
        ini = borda + passo
        alvo = alvo[:, ini : ini + n] * self.r.ganho * pico
        resto = som - alvo
        return (alvo, resto) if self.r.alvo == "voz" else (resto, alvo)


def carregar(caminho: Path, provedores: list[str], lote: int = 1) -> Separador:
    import onnxruntime as ort

    o = ort.SessionOptions()
    o.log_severity_level = 3
    if "DmlExecutionProvider" in provedores:  # exigência do DirectML
        o.enable_mem_pattern = False
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    s = ort.InferenceSession(str(caminho), o, providers=provedores)
    return Separador(s, RECEITAS[caminho.name], lote)
