"""Compara a separação de voz feita no processador, na placa de vídeo e no MVSep: qualidade e tempo.

Usa trechos de músicas de estúdio (base MUSDB18, de pesquisa) em que se conhece a voz e o instrumental de verdade.
Os trechos viram uma "música" só, de uns 4 minutos, igual para todos.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import logging
import platform
import time
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

from . import mvsep
from .motor import CASA
from .processar import Oficina, placas

log = logging.getLogger("cantoria-pc")
_HF = "https://huggingface.co/datasets/danjacobellis/musdb/resolve/main/"
TRECHO, FOLGA = 45, 1.0


def preparar(pasta: Path, fontes: list[str]) -> tuple[np.ndarray, np.ndarray, list[dict]]:
    """(mistura, voz, trechos); guarda os trechos para as próximas vezes."""
    f_mix, f_voz, f_js = pasta / "mistura.flac", pasta / "voz-real.flac", pasta / "trechos.json"
    if not f_js.is_file():
        import pyarrow.parquet as pq

        mixes, vozes, trechos, pos = [], [], [], 0
        vao = np.zeros((2, int(FOLGA * 44100)), np.float32)
        for fonte in fontes:
            f = Path(fonte)
            if not f.is_file():
                f = pasta / "baixando.parquet"
                log.info("Baixando músicas de referência (%s)...", fonte.split("/")[-1])
                with urllib.request.urlopen(_HF + fonte, timeout=60) as r, f.open("wb") as d:
                    while b := r.read(1 << 20):
                        d.write(b)
            for linha in pq.ParquetFile(f).iter_batches(batch_size=1):
                x = linha.to_pylist()[0]
                som = {}
                for k in ("vocals", "drums", "bass", "other"):
                    y, taxa = sf.read(io.BytesIO(x[k]["bytes"]), dtype="float32", always_2d=True)
                    som[k] = y.T if taxa == 44100 else soxr.resample(y, taxa, 44100).T
                voz, inst = som["vocals"], som["drums"] + som["bass"] + som["other"]
                n = TRECHO * 44100
                e = np.convolve((voz**2).sum(0)[::4410], np.ones(TRECHO * 10), "valid")
                a = int(e.argmax()) * 4410  # o pedaço em que mais se canta
                v, i = voz[:, a : a + n], inst[:, a : a + n]
                k = 0.9 / max(0.9, float(np.abs(v + i).max()))
                mixes += [(v + i) * k, vao]
                vozes += [v * k, vao]
                trechos.append({"nome": x["name"], "ini": pos, "fim": pos + v.shape[1]})
                pos += v.shape[1] + vao.shape[1]
            if f.parent == pasta:
                f.unlink()
        pasta.mkdir(parents=True, exist_ok=True)
        sf.write(f_mix, np.concatenate(mixes, 1).T, 44100, subtype="PCM_24")
        sf.write(f_voz, np.concatenate(vozes, 1).T, 44100, subtype="PCM_24")
        f_js.write_text(json.dumps(trechos, ensure_ascii=False), encoding="utf8")
    ler = lambda f: sf.read(f, dtype="float32", always_2d=True)[0].T  # noqa: E731
    return ler(f_mix), ler(f_voz), json.loads(f_js.read_text(encoding="utf8"))


def sdr(real: np.ndarray, obtido: np.ndarray) -> float:
    """Quantos dB o som certo está acima do erro. Mais é melhor; cada 3 dB é metade do erro."""
    return float(10 * np.log10((real**2).sum() / max(1e-12, ((real - obtido) ** 2).sum())))


def medir(nome: str, faz, mix: np.ndarray, voz: np.ndarray, trechos: list[dict], pasta: Path) -> dict:
    t = time.monotonic()
    v, i = faz(mix)
    s = time.monotonic() - t
    notas = []
    for x in trechos:
        c = slice(x["ini"], x["fim"])
        notas.append({"nome": x["nome"], "voz": round(sdr(voz[:, c], v[:, c]), 2),
                      "instrumental": round(sdr((mix - voz)[:, c], i[:, c]), 2)})
    a = "".join(c if c.isalnum() else "-" for c in nome.lower())
    sf.write(pasta / f"{a}-voz.flac", np.clip(v, -1, 1).T, 44100)
    sf.write(pasta / f"{a}-instrumental.flac", np.clip(i, -1, 1).T, 44100)
    r = {"nome": nome, "segundos": round(s, 1), "por_4min": round(s * 240 / (mix.shape[1] / 44100), 1),
         "voz": round(float(np.median([n["voz"] for n in notas])), 2),
         "instrumental": round(float(np.median([n["instrumental"] for n in notas])), 2),
         "trechos": notas, "arquivo": a, "quando": time.strftime("%d/%m/%Y %H:%M")}
    log.info("%s: %.0f s (%.0f s para uma música de 4 min); voz %.1f dB, instrumental %.1f dB",
             nome, s, r["por_4min"], r["voz"], r["instrumental"])
    return r


def relatorio(pasta: Path, rs: list[dict], maquina: str, duracao: float) -> Path:
    e = html.escape
    n = lambda x: f"{x:.1f}".replace(".", ",")  # noqa: E731
    seg = lambda s: f"{int(s // 60)} min {int(s % 60):02d} s" if s >= 60 else f"{n(s)} s"  # noqa: E731
    mv, mi, mt = max(r["voz"] for r in rs), max(r["instrumental"] for r in rs), min(r["por_4min"] for r in rs)
    linhas = "".join(
        f"<tr><th scope=row>{e(r['nome'])}</th><td{' class=m' * (r['voz'] == mv)}>{n(r['voz'])}</td>"
        f"<td{' class=m' * (r['instrumental'] == mi)}>{n(r['instrumental'])}</td>"
        f"<td{' class=m' * (r['por_4min'] == mt)}>{seg(r['por_4min'])}</td>"
        f"<td>{e(', '.join(f'{k} {seg(v)}' for k, v in r.get('etapas', {}).items())) or '–'}</td>"
        f"<td><audio controls preload=none src='{r['arquivo']}-voz.flac'></audio></td>"
        f"<td><audio controls preload=none src='{r['arquivo']}-instrumental.flac'></audio></td></tr>" for r in rs)
    cab = "".join(f"<th scope=col>{e(r['nome'])}</th>" for r in rs)
    det = "".join(f"<tr><th scope=row>{e(t['nome'])}</th>" + "".join(
        f"<td>{n(r['trechos'][k]['voz'])} / {n(r['trechos'][k]['instrumental'])}</td>" for r in rs) + "</tr>"
        for k, t in enumerate(rs[0]["trechos"]))
    f = pasta / "relatorio.html"
    f.write_text(f"""<!doctype html><html lang=pt-BR><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Comparativo de separação</title><style>
body{{font:16px/1.5 system-ui,sans-serif;background:#0b0c0e;color:#fff;max-width:1180px;margin:0 auto;padding:40px 24px}}
h1{{font-size:2rem;margin:0 0 8px}}h2{{margin:40px 0 8px}}p{{max-width:70ch;color:#a9adb5}}div{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%}}th,td{{text-align:left;padding:12px 16px 12px 0;border-bottom:1px solid #ffffff1a;white-space:nowrap}}
thead th{{color:#a9adb5;font-weight:500}}td{{font-variant-numeric:tabular-nums}}.m{{color:#ffb21a;font-weight:700}}audio{{width:220px;height:36px}}
</style><h1>Processador, placa de vídeo ou MVSep</h1>
<p>Medido em {e(maquina)}, com {len(rs[0]['trechos'])} músicas de estúdio juntas em {seg(duracao)} de áudio. Em amarelo, o melhor de cada coluna.</p>
<div><table><thead><tr><th>Como</th><th>Voz (dB)</th><th>Instrumental (dB)</th><th>Tempo por música de 4 min</th><th>Etapas</th><th>Ouvir a voz</th><th>Ouvir o instrumental</th></tr></thead><tbody>{linhas}</tbody></table></div>
<p>Qualidade em SDR: quantos dB o som certo está acima do erro. Mais é melhor. Diferenças abaixo de 0,5 dB quase não se ouvem; 3 dB é metade do erro. No karaokê o que mais importa é o instrumental.</p>
<h2>Música por música</h2><div><table><thead><tr><th>Voz / instrumental (dB)</th>{cab}</tr></thead><tbody>{det}</tbody></table></div></html>""", encoding="utf8")
    return f


def principal() -> None:
    a = argparse.ArgumentParser(prog="comparar", description=__doc__.splitlines()[0])
    a.add_argument("--pasta", type=Path, default=CASA / "comparacao")
    a.add_argument("--modelos", type=Path, default=CASA / "modelos")
    a.add_argument("--config", type=Path, default=CASA / "config.json")
    a.add_argument("--so", nargs="*", choices=["cpu", "gpu", "mvsep"], default=["cpu", "gpu", "mvsep"])
    a.add_argument("--mvsep-modelos", nargs="*", choices=list(mvsep.MODELOS), help="padrão: o que está ligado")
    a.add_argument("--fontes", nargs="*", default=FONTES)
    v = a.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    v.pasta.mkdir(parents=True, exist_ok=True)
    mix, voz, trechos = preparar(v.pasta, v.fontes)
    duracao = mix.shape[1] / 44100
    f = v.pasta / "resultados.json"
    rs = {r["nome"]: r for r in (json.loads(f.read_text(encoding="utf8")) if f.is_file() else [])}

    def roda(nome: str, faz, etapas=None) -> None:
        try:
            r = medir(nome, faz, mix, voz, trechos, v.pasta)
        except Exception as e:  # um que falha não derruba os outros
            log.error("%s: não deu certo (%s)", nome, e)
            return
        if etapas:
            r["etapas"] = {k: round(x, 1) for k, x in etapas().items()}
        rs[nome] = r
        f.write_text(json.dumps(list(rs.values()), ensure_ascii=False, indent=1), encoding="utf8")

    for tipo in ("cpu", "gpu"):
        if tipo not in v.so:
            continue
        if tipo == "gpu" and not placas():
            log.info("Nenhuma placa de vídeo disponível: pulando.")
            continue
        of = Oficina(v.modelos, tipo == "gpu")
        # Aquece: carregar o modelo não conta como tempo por música.
        of.separar(np.full((2, 44100 * 8), 1e-4, np.float32), lambda _e, _p: None)

        def faz(x, of=of, tipo=tipo):
            r = of.separar(x, lambda _e, _p: None)
            if tipo == "gpu" and not of.gpu:
                raise RuntimeError("a placa falhou e o processador assumiu")
            return r
        roda({"cpu": "Processador", "gpu": "Placa de vídeo"}[tipo], faz)
    if "mvsep" in v.so:
        c = json.loads(v.config.read_text(encoding="utf8")).get("mvsep") if v.config.is_file() else None
        if not c:
            log.info("MVSep desligado: pulando. Para incluir, ligue em Ajustes, na janela da Cantoria.")
        else:
            for m in v.mvsep_modelos or [c.get("modelo", "sub")]:
                x = mvsep.MVSep(c["chave"], m)
                roda(f"MVSep, {x.modelo.nome.split(' (')[0]}", x, lambda x=x: x.tempos)
    if rs:
        r = relatorio(v.pasta, sorted(rs.values(), key=lambda r: r["nome"], reverse=True), platform.node() or "este PC", duracao)
        log.info("Relatório pronto: %s", r)


FONTES = [f"data/test-{n}.parquet" for n in (
    "00001-of-00014-4558f2c74c4af25f", "00005-of-00014-3f31f36c8f573372",
    "00010-of-00014-80caa3ed90717553", "00011-of-00014-0858553ab88000ef")]  # uma música em cada, 980 MB no total

if __name__ == "__main__":
    principal()
