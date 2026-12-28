"""Linha melódica do cantor original: vira a guia na tela e a referência da nota."""

from __future__ import annotations

import numpy as np

TAXA = 16000
HOP = 256
PASSO_S = HOP / TAXA
CONFIANCA = 0.85


def melodia(sessao, voz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """voz mono 16 kHz -> (midi por quadro, com NaN onde não há canto; confiança)."""
    bloco, sobra = 1500 * HOP, 40 * HOP
    midis, confs = [], []
    for a in range(0, max(1, len(voz)), bloco):
        ini, fim = max(0, a - sobra), min(len(voz), a + bloco + sobra)
        p, c = sessao.run(
            None,
            {
                "audio": voz[ini:fim][None].astype(np.float32),
                "fmin": np.array(60, np.float32),
                "fmax": np.array(1100, np.float32),
            },
        )
        k, n = (a - ini) // HOP, (min(len(voz), a + bloco) - a) // HOP
        midis.append(p[0][k : k + n])
        confs.append(c[0][k : k + n])
    hz, conf = np.concatenate(midis), np.concatenate(confs)
    # Vazamento do instrumental também tem altura; só vale onde há volume de voz.
    q = voz[: len(hz) * HOP].reshape(-1, HOP) if len(voz) >= HOP else np.zeros((len(hz), HOP))
    rms = np.sqrt((q**2).mean(1) + 1e-12)
    rms = np.pad(rms, (0, len(hz) - len(rms)))
    forte = np.percentile(rms[rms > 1e-4], 90) if (rms > 1e-4).any() else 1.0
    ok = (conf >= CONFIANCA) & (rms > forte * 0.05) & (hz > 0)
    midi = np.where(ok, 69 + 12 * np.log2(np.maximum(hz, 1) / 440), np.nan)
    return _limpar(midi), conf


def _limpar(m: np.ndarray) -> np.ndarray:
    """Mediana curta: tira saltos de um ou dois quadros sem borrar as notas."""
    if len(m) < 5:
        return m
    v = np.lib.stride_tricks.sliding_window_view(np.pad(m, 2, constant_values=np.nan), 5)
    bons = np.isfinite(v).sum(1)
    with np.errstate(all="ignore"):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            med = np.nanmedian(v, axis=1)
    return np.where(np.isfinite(m) & (bons >= 3), med, np.nan)


def notas(midi: np.ndarray, palavras: list[tuple[float, float]]) -> list[list[float]]:
    """Quebra a melodia em notas estáveis dentro de cada palavra: [[inicio, fim, midi], ...]."""
    saida: list[list[float]] = []
    minimo = 5  # quadros: 80 ms
    for ini, fim in palavras:
        a, b = int(ini / PASSO_S), min(len(midi), int(np.ceil(fim / PASSO_S)))
        i = a
        while i < b:
            if not np.isfinite(midi[i]):
                i += 1
                continue
            j, vals = i, [midi[i]]
            fora = 0
            while j + 1 < b and np.isfinite(midi[j + 1]):
                if abs(midi[j + 1] - np.median(vals[-25:])) > 0.75:
                    fora += 1
                    if fora >= 4:  # mudou de nota, não é vibrato nem enfeite
                        j -= fora - 1
                        break
                else:
                    fora = 0
                j += 1
                vals.append(midi[j])
            j = max(j, i)
            if j - i + 1 >= minimo:
                nota = float(np.median(midi[i : j + 1]))
                t0, t1 = i * PASSO_S, (j + 1) * PASSO_S
                u = saida[-1] if saida else None
                if u and abs(u[2] - round(nota)) < 0.5 and t0 - u[1] < 0.03 and t0 > ini + 0.01:
                    u[1] = round(t1, 3)
                else:
                    saida.append([round(t0, 3), round(t1, 3), round(nota)])
            i = j + 1
    return saida
