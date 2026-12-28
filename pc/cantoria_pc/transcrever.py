"""Escreve a letra de ouvido quando nenhuma base tem a música.

Roda em processo separado: o sherpa-onnx traz a própria cópia do ONNX Runtime, e no Windows ela
briga com a versão que usa a placa de vídeo.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

TAXA = 16000


def cortes(voz: np.ndarray, maximo: float = 24.0) -> list[tuple[int, int]]:
    """Trechos com canto, cortados nas pausas."""
    h = TAXA // 50
    n = len(voz) // h
    if not n:
        return []
    rms = np.sqrt((voz[: n * h].reshape(n, h) ** 2).mean(1) + 1e-12)
    ativo = rms > max(1e-3, np.percentile(rms, 95) * 0.06)
    saida, ini, ult = [], None, 0
    for t in range(n + 1):
        if t < n and ativo[t]:
            if ini is None:
                ini = t
            ult = t
        if ini is None:
            continue
        if t == n or t - ult > 40:
            saida.append((ini, ult + 1))
            ini = None
        elif t - ini > maximo * 50:  # canto sem pausa: corta no ponto mais baixo dos últimos 8 s
            c = t - 400 + int(np.argmin(rms[t - 400 : t]))
            saida.append((ini, c))
            ini = c
    return [(max(0, a - 10) * h, min(n, b + 10) * h) for a, b in saida if b - a > 12]


def _principal(pasta: str, arquivo: str, lingua: str) -> None:
    import sherpa_onnx

    p = Path(pasta)
    # A língua vai travada: solto, o modelo troca de idioma no meio da música.
    r = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(p / "turbo-encoder.int8.onnx"), decoder=str(p / "turbo-decoder.int8.onnx"),
        tokens=str(p / "turbo-tokens.txt"), language=lingua, task="transcribe", num_threads=4)
    voz = np.load(arquivo)
    saida = []
    for a, b in cortes(voz):
        s = r.create_stream()
        s.accept_waveform(TAXA, voz[a:b])
        r.decode_stream(s)
        saida.append([round(a / TAXA, 2), round(b / TAXA, 2), s.result.text.strip()])
    sys.stdout.buffer.write(json.dumps(saida, ensure_ascii=False).encode())


# O Whisper aprendeu com legendas e às vezes "ouve" créditos no silêncio.
_FANTASMAS = re.compile(
    r"legendas?\s+(pela|por|de)\b|amara\.org|obrigad[oa] por assistir|inscreva-se|se inscrev[ae]|"
    r"thanks? for watching|subtitles? by|subt[ií]tulos", re.I)


def versos(trechos: list[list]) -> list[dict]:
    """[inicio, fim, texto] -> versos. Só o primeiro de cada trecho tem tempo conhecido."""
    linhas: list[dict] = []
    for ini, fim, texto in trechos:
        ps = texto.split()
        # Laço: a mesma palavra dezenas de vezes, ou mais palavras do que cabem no trecho.
        if not ps or _FANTASMAS.search(texto) or len(ps) > 7 * (fim - ini) + 3 or len(set(ps)) < len(ps) / 12:
            continue
        atual: list[str] = []
        t = ini
        for k, p in enumerate(ps):
            atual.append(p)
            if k + 1 == len(ps) or re.search(r"[.!?;]$", p) or len(atual) >= 9 or (len(atual) >= 5 and p.endswith(",")):
                x = re.sub(r"[.,;]+$", "", " ".join(atual))
                if re.search(r"\w", x):
                    linhas.append({"t": t, "texto": x[:1].upper() + x[1:]})
                t, atual = None, []
    return linhas


def transcrever(pasta: Path, voz: np.ndarray, lingua: str = "pt") -> list[dict]:
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "voz.npy"
        np.save(f, voz.astype(np.float32))
        r = subprocess.run([sys.executable, "-m", "cantoria_pc.transcrever", str(pasta), str(f), lingua],
                           capture_output=True, timeout=1800, cwd=Path(__file__).parents[1])
    if r.returncode:
        raise RuntimeError("A transcrição falhou: " + r.stderr.decode(errors="replace")[-300:])
    return versos(json.loads(r.stdout))


if __name__ == "__main__":
    _principal(*sys.argv[1:])
