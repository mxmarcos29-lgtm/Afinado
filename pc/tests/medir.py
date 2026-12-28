"""Mede separação, sincronia e afinação contra o gabarito da música sintética."""

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

sys.path.insert(0, str(Path(__file__).parents[1]))
from cantoria_pc import afinar, alinhar, separar  # noqa: E402

M, som = Path(os.environ["MODELOS"]), Path(sys.argv[1])
CPU = ["CPUExecutionProvider"]


def sdr(ref, est):
    return 10 * np.log10((ref**2).sum() / ((ref - est) ** 2).sum())


mix = sf.read(som / "mix.flac", dtype="float32")[0].T
voz = sf.read(som / "voz.flac", dtype="float32")[0]
inst = sf.read(som / "inst.flac", dtype="float32")[0].T
gab = json.loads((som / "gabarito.json").read_text())
dur = mix.shape[1] / 44100
nome = sys.argv[2] if len(sys.argv) > 2 else "Kim_Vocal_2.onnx"
t = time.time()
v, i = separar.carregar(next(M.rglob(nome)), CPU)(mix)
print(f"{nome}: {(time.time() - t) / dur:.2f}x a duração; SDR voz {sdr(np.stack([voz, voz]), v):.1f} dB, instrumental {sdr(inst, i):.1f} dB")
mono = soxr.resample(v.mean(0), 44100, 16000).astype(np.float32)
t = time.time()
ouv = alinhar.Ouvido(next(M.rglob("model.int8.onnx")).parent, CPU)
n = max(g[0] for g in gab) + 1
textos = [" ".join(g[1] for g in gab if g[0] == k) for k in range(n)]
real = [next(g[2] for g in gab if g[0] == k) for k in range(n)]
for rotulo, lrc in (("sem tempos", None), ("LRC adiantada 7,3 s", 7.3)):
    ls = [alinhar.Linha(x, None if lrc is None else real[k] - lrc) for k, x in enumerate(textos)]
    ls, cert = alinhar.alinhar(ouv, mono, ls)
    ps = [p for l in ls for p in l.palavras]
    e = np.array([p.ini - g[2] for p, g in zip(ps, gab, strict=True)]) * 1000
    f = np.array([p.fim - g[3] for p, g in zip(ps, gab, strict=True)]) * 1000
    print(f"{rotulo}: certeza {cert:.2f}; início viés {np.median(e):+.0f} ms, mediana |erro| {np.median(abs(e)):.0f}, p95 {np.percentile(abs(e), 95):.0f}, máx {abs(e).max():.0f}; fim mediana {np.median(abs(f)):.0f}")
print(f"alinhamento 2x: {(time.time() - t) / dur:.2f}x")
import onnxruntime as ort  # noqa: E402

midi, _ = afinar.melodia(ort.InferenceSession(str(M / "f0/model.onnx"), providers=CPU), mono)
bons = tot = 0
for g in gab:
    a, b = int((g[2] + 0.05) / afinar.PASSO_S), int((g[3] - 0.05) / afinar.PASSO_S)
    x = midi[a:b][np.isfinite(midi[a:b])]
    tot += len(x)
    bons += (abs(x - g[4]) < 0.6).sum()
ns = afinar.notas(midi, [(p.ini, p.fim) for p in ps])
certas = sum(any(abs(x[2] - g[4]) < 0.6 and x[0] < g[3] and x[1] > g[2] for x in ns) for g in gab)
print(f"afinação: {bons / tot:.1%} dos quadros certos; {len(ns)} notas para {len(gab)} palavras; {certas} palavras com a nota certa")
