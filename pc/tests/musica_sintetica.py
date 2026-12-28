"""Gera uma "música" cantada em português com gabarito: quando cada palavra começa e que nota é.

A voz é sintetizada palavra por palavra e afinada com o vocoder WORLD. Letra original.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np

SR = 44100
LETRA = """Amanheceu e o sertão acordou
Meu coração não parou de cantar
São três canções que a saudade deixou
E um violão que não quer se calar
Vem pra cá, vem dançar no salão
Que a lua cheia já brilha no chão
Você não sabe o que é solidão
Até perder uma grande paixão""".split("\n")
ESCALA = [57, 59, 60, 62, 64, 65, 67, 64, 62, 60]


def gerar(tts_dir: Path, deslocamento: float = 3.0):
    import pyworld as pw
    import sherpa_onnx
    import soxr

    c = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(next(tts_dir.glob("*.onnx"))),
                tokens=str(tts_dir / "tokens.txt"),
                data_dir=str(tts_dir / "espeak-ng-data"),
                noise_scale=0.3,
                noise_scale_w=0.3,
            ),
            num_threads=4,
        )
    )
    tts = sherpa_onnx.OfflineTts(c)
    t, partes, gab, k = deslocamento, [], [], 0
    rng = np.random.default_rng(7)
    for li, linha in enumerate(LETRA):
        for palavra in linha.split():
            a = tts.generate(re.sub(r"\W", "", palavra), sid=0, speed=0.75)
            x = np.array(a.samples, np.float64)
            lig = np.flatnonzero(np.abs(x) > 0.02)
            x = x[max(0, lig[0] - 200) : lig[-1] + 400]
            f0, sp, ap = pw.wav2world(x, a.sample_rate, frame_period=5)
            nota = ESCALA[k % len(ESCALA)]
            k += 1
            q = len(f0)
            vib = 0.25 * np.sin(np.arange(q) * 0.005 * 2 * np.pi * 5.5) * (np.arange(q) > 50)
            f0 = np.where(f0 > 0, 440 * 2 ** ((nota + vib - 69) / 12), 0)
            y = pw.synthesize(f0, sp, ap, a.sample_rate, 5)
            y = soxr.resample(y, a.sample_rate, SR).astype(np.float32)
            gab.append((li, palavra, t, t + len(y) / SR, nota))
            partes.append((t, y))
            t += len(y) / SR + 0.03 + 0.05 * rng.random()
        t += 1.2
    n = int((t + 3) * SR)
    voz = np.zeros(n, np.float32)
    for ini, y in partes:
        a = int(ini * SR)
        voz[a : a + len(y)] += y
    voz *= 0.35 / np.abs(voz).max()
    tt = np.arange(n) / SR
    inst = np.zeros((2, n), np.float32)
    acordes = [(45, 57, 60, 64), (41, 53, 57, 60), (48, 55, 60, 64), (43, 55, 59, 62)]
    for b in range(int(tt[-1] / 0.5) + 1):
        a, f = int(b * 0.5 * SR), min(n, int((b * 0.5 + 0.5) * SR))
        s = tt[a:f] - b * 0.5
        env = np.exp(-4 * s)
        for i, m in enumerate(acordes[(b // 4) % 4]):
            hz = 440 * 2 ** ((m - 69) / 12)
            som = sum(np.sin(2 * np.pi * hz * h * s) / h**1.3 for h in range(1, 7)) * env * 0.05
            inst[0, a:f] += som * (0.6 + 0.2 * i)
            inst[1, a:f] += som * (1.2 - 0.2 * i)
        ruido = rng.normal(0, 1, f - a) * np.exp(-40 * s) * 0.05
        bumbo = np.sin(2 * np.pi * (50 + 60 * np.exp(-30 * s)) * s) * np.exp(-9 * s) * 0.3
        inst[:, a:f] += (ruido + (bumbo if b % 2 == 0 else 0)).astype(np.float32)
    inst *= 0.35 / np.abs(inst).max()
    return voz, inst, gab


if __name__ == "__main__":
    import sys

    import soundfile as sf

    voz, inst, gab = gerar(Path(os.environ["TTS_DIR"]))
    sai = Path(sys.argv[1])
    sf.write(sai / "mix.flac", (inst + voz).T, SR)
    sf.write(sai / "voz.flac", voz, SR)
    sf.write(sai / "inst.flac", inst.T, SR)
    import json

    (sai / "gabarito.json").write_text(json.dumps(gab, ensure_ascii=False))
    print(len(gab), "palavras", len(voz) / SR, "s")
