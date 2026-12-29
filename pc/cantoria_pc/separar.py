"""Separação de voz e instrumental com modelos em ONNX (sem PyTorch): Mel-Band RoFormer, o melhor, e MDX-Net, o rápido."""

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


class Roformer:
    """Mel-Band RoFormer: 8 segundos por vez, com metade de sobreposição e emendas de 0,8 s."""

    FFT, HOP, QUADROS = 2048, 441, 801
    PEDACO = HOP * (QUADROS - 1)

    def __init__(self, sessao):
        self.s = sessao
        self.janela = np.hanning(self.FFT + 1)[:-1].astype(np.float32)
        norma = np.zeros(self.FFT + self.PEDACO, np.float32)
        for t in range(self.QUADROS):
            norma[t * self.HOP : t * self.HOP + self.FFT] += self.janela**2
        self._norma = np.maximum(norma, 1e-8)

    def trecho(self, x: np.ndarray) -> np.ndarray:
        """[2, PEDACO] -> a voz, do mesmo tamanho."""
        m = self.FFT // 2
        q = np.lib.stride_tricks.sliding_window_view(np.pad(x, ((0, 0), (m, m)), mode="reflect"), self.FFT, axis=1)[:, :: self.HOP]
        e = np.fft.rfft(q * self.janela, axis=-1).transpose(0, 2, 1)
        ent = np.stack([e[0].real, e[0].imag, e[1].real, e[1].imag])[None].astype(np.float32)
        y = self.s.run(None, {self.s.get_inputs()[0].name: ent})[0][0]
        q = np.fft.irfft(np.stack([y[0] + 1j * y[1], y[2] + 1j * y[3]]).transpose(0, 2, 1), n=self.FFT, axis=-1).astype(np.float32) * self.janela
        v = np.zeros((2, self.FFT + self.PEDACO), np.float32)
        for t in range(self.QUADROS):
            v[:, t * self.HOP : t * self.HOP + self.FFT] += q[:, t]
        return (v / self._norma)[:, m:-m]

    def __call__(self, som: np.ndarray, progresso: Callable[[float], None] = lambda _: None) -> tuple[np.ndarray, np.ndarray]:
        """som [2, n] em 44,1 kHz -> (voz, instrumental), que somados dão o original."""
        n, passo, emenda = som.shape[1], self.PEDACO // 2, self.PEDACO // 10
        x = np.pad(som, ((0, 0), (passo, passo)), mode="reflect" if n > passo else "constant")
        x = np.pad(x, ((0, 0), (0, max(0, self.PEDACO - x.shape[1])))).astype(np.float32)
        peso = np.ones(self.PEDACO, np.float32)
        peso[:emenda] = np.linspace(0, 1, emenda)
        peso[-emenda:] = peso[:emenda][::-1]
        soma, pesos = np.zeros_like(x), np.full(x.shape[1], 1e-6, np.float32)
        inicios = [*range(0, x.shape[1] - self.PEDACO, passo), x.shape[1] - self.PEDACO]
        for i, a in enumerate(inicios):
            soma[:, a : a + self.PEDACO] += self.trecho(x[:, a : a + self.PEDACO]) * peso
            pesos[a : a + self.PEDACO] += peso
            progresso((i + 1) / len(inicios))
        voz = (soma / pesos)[:, passo : passo + n]
        return voz, som - voz

    def parecido(self, outro: Roformer, som: np.ndarray) -> float:
        """Quantos dB a música está acima da diferença entre os dois aparelhos, no trecho mais forte."""
        x = np.pad(som, ((0, 0), (0, max(0, self.PEDACO - som.shape[1])))).astype(np.float32)
        a = max(range(0, x.shape[1] - self.PEDACO + 1, self.PEDACO), key=lambda a: float((x[:, a : a + self.PEDACO] ** 2).sum()))
        x = x[:, a : a + self.PEDACO]
        certo, meu = outro.trecho(x), self.trecho(x)
        if not np.isfinite(meu).all():
            return -np.inf
        return float(10 * np.log10(((x**2).sum() + 1e-9) / (((certo - meu) ** 2).sum() + 1e-12)))


def carregar(caminho: Path, provedores: list[str], lote: int = 1) -> Separador | Roformer:
    import onnxruntime as ort

    o = ort.SessionOptions()
    o.log_severity_level = 3
    if "DmlExecutionProvider" in provedores:  # exigência do DirectML
        o.enable_mem_pattern = False
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    s = ort.InferenceSession(str(caminho), o, providers=provedores)
    return Separador(s, RECEITAS[caminho.name], lote) if caminho.name in RECEITAS else Roformer(s)
