"""Fica ligado no PC, pega tarefas no NAS e devolve o resultado.

O PC é que chama o NAS: não precisa abrir porta nem ter endereço fixo.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import platform
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf

from . import VERSAO, mvsep
from .processar import Oficina

log = logging.getLogger("cantoria-pc")
CASA = Path(__file__).parents[1]


def configurar(arquivo: Path) -> dict:
    c = json.loads(arquivo.read_text(encoding="utf8")) if arquivo.is_file() else {}
    if c.get("servidor") and c.get("chave"):
        return c
    print("\nPrimeira vez: vamos ligar este PC ao NAS.")
    print("Os dois dados estão na Cantoria, em Anfitrião > Ajustes > PC de processamento.\n")
    s = input("Endereço do NAS (ex.: http://192.168.0.10:8420): ").strip().rstrip("/")
    if not s.startswith("http"):
        s = "http://" + s
    c |= {"servidor": s, "chave": input("Chave do PC: ").strip()}
    arquivo.write_text(json.dumps(c, indent=2), encoding="utf8")
    return c


def configurar_mvsep(arquivo: Path) -> None:
    c = json.loads(arquivo.read_text(encoding="utf8")) if arquivo.is_file() else {}
    print("\nO MVSep separa a voz nos computadores deles: a música é enviada pela internet para fora da sua casa.")
    print("A Cantoria manda sem o título e pede para apagar assim que recebe o resultado.")
    print("Em outubro de 2026 o MVSep sofreu uma invasão. Use uma senha que você não usa em outro lugar.")
    print("A chave fica em https://mvsep.com/user-api. Deixe em branco para voltar a separar só neste PC.\n")
    chave = input("Chave do MVSep: ").strip()
    if chave:
        nomes = list(mvsep.MODELOS)
        for i, n in enumerate(nomes, 1):
            print(f"  {i}. {mvsep.MODELOS[n].nome}")
        q = input("Modelo [1]: ").strip()
        c["mvsep"] = {"chave": chave, "modelo": nomes[int(q) - 1] if q in "123"[: len(nomes)] and q else nomes[0]}
        print("\nPronto. Se o MVSep falhar, a música é separada neste PC.")
    else:
        c.pop("mvsep", None)
        print("\nMVSep desligado.")
    arquivo.write_text(json.dumps(c, indent=2), encoding="utf8")


def acordado(sim: bool) -> None:
    """Impede o Windows de dormir no meio de uma música."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (1 if sim else 0))


class Avisos:
    """Manda o andamento em segundo plano, para a rede não atrasar o processamento."""

    def __init__(self, http: httpx.Client, id: int):
        self.http, self.url = http, f"/api/pc/tarefa/{id}/andamento"
        self.ultimo = ("Preparando", 0.0)
        self.cancelada = False
        self._fim = threading.Event()
        self._t = threading.Thread(target=self._rodar, daemon=True)
        self._t.start()

    def __call__(self, etapa: str, x: float) -> None:
        if self.cancelada:
            raise Cancelada
        self.ultimo = (etapa, min(1.0, max(0.0, float(x))))

    def _rodar(self) -> None:
        while True:
            try:
                e, x = self.ultimo
                r = self.http.post(self.url, json={"etapa": e, "progresso": x})
                self.cancelada = r.status_code == 410
            except httpx.HTTPError:
                pass
            if self._fim.wait(2):
                return

    def parar(self) -> None:
        self._fim.set()
        self._t.join(15)


class Cancelada(Exception):
    pass


def baixar(http: httpx.Client, id: int, som: str, pasta: Path) -> np.ndarray:
    f = pasta / f"{som}.flac"
    with http.stream("GET", f"/api/pc/tarefa/{id}/{som}.flac") as r:
        r.raise_for_status()
        with f.open("wb") as d:
            for b in r.iter_bytes(1 << 20):
                d.write(b)
    x, taxa = sf.read(f, dtype="float32", always_2d=True)
    assert taxa == 44100 and x.shape[1] == 2
    return x.T


def fazer(http: httpx.Client, of: Oficina, t: dict) -> None:
    id = t["id"]
    nome = f"{t['titulo']} - {t['artista']}"
    log.info("%s: começando (%s)", nome, "música inteira" if t["tipo"] == "completa" else "só a letra")
    ini = time.time()
    avisos = Avisos(http, id)
    acordado(True)
    try:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            arquivos = {}
            if t["tipo"] == "completa":
                voz, inst, r = of.completa(baixar(http, id, "original", p), t["letra"], avisos)
                # Mesma redução nos dois: a soma precisa continuar igual ao original.
                pico = max(1.0, float(np.abs(voz).max()), float(np.abs(inst).max()))
                for n, x in (("voz", voz), ("instrumental", inst)):
                    sf.write(p / f"{n}-s.flac", (x / pico).T, 44100, subtype="PCM_16")
                    arquivos[n] = (p / f"{n}-s.flac").open("rb")
            else:
                r = of.so_letra(baixar(http, id, "voz", p), t["letra"], avisos)
            avisos("Guardando no NAS", 1.0)
            try:
                for tentativa in range(4):
                    try:
                        for a in arquivos.values():
                            a.seek(0)
                        q = http.post(f"/api/pc/tarefa/{id}/pronto", data={"resultado": json.dumps(r, ensure_ascii=False)},
                                      files=arquivos or None, timeout=600)
                        break
                    except httpx.TransportError:
                        if tentativa == 3:
                            raise
                        time.sleep(5 * (tentativa + 1))
            finally:
                for a in arquivos.values():
                    a.close()
            if q.status_code == 410:
                raise Cancelada
            q.raise_for_status()
        c = (r["letra"] or {}).get("certeza")
        log.info("%s: pronta em %.0f s. Letra: %s", nome, time.time() - ini,
                 f"{r['letra']['fonte']}, certeza {c:.0%}" if r["letra"] else "nenhuma")
    except (Cancelada, httpx.HTTPStatusError) as e:
        if isinstance(e, httpx.HTTPStatusError) and e.response.status_code != 410:
            raise
        log.info("%s: cancelada no NAS", nome)
    except httpx.TransportError:
        raise
    except Exception as e:
        log.exception("%s: falhou", nome)
        http.post(f"/api/pc/tarefa/{id}/falha", json={"motivo": f"{type(e).__name__}: {e}"[:900]})
    finally:
        avisos.parar()
        acordado(False)


def principal() -> None:
    a = argparse.ArgumentParser(prog="cantoria-pc", description=__doc__.splitlines()[0])
    a.add_argument("--config", type=Path, default=CASA / "config.json")
    a.add_argument("--modelos", type=Path, default=CASA / "modelos")
    a.add_argument("--sem-gpu", action="store_true")
    a.add_argument("--uma", action="store_true", help="faz uma tarefa e sai (para testes)")
    a.add_argument("--mvsep", action="store_true", help="liga ou desliga a separação pelo MVSep e sai")
    v = a.parse_args()
    if v.mvsep:
        return configurar_mvsep(v.config)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    c = configurar(v.config)
    fora = mvsep.MVSep(**c["mvsep"]) if c.get("mvsep") else None
    of = Oficina(v.modelos, not v.sem_gpu, fora)
    log.info("Cantoria PC %s, usando %s", VERSAO, of.aparelho)
    if fora:
        log.info("A voz é separada pelo MVSep, com %s.", fora.modelo.nome)
    http = httpx.Client(base_url=c["servidor"], headers={"Authorization": f"Bearer {c['chave']}"},
                        timeout=httpx.Timeout(60, connect=10), trust_env=False)
    oferta = {"nome": (c.get("nome") or platform.node() or "PC")[:40], "gpu": of.aparelho, "versao": VERSAO}
    calado = False
    while True:
        try:
            r = http.post("/api/pc/tarefa", json=oferta)
            if r.status_code == 401:
                log.error("O NAS recusou a chave. Apague %s e rode de novo.", v.config)
                sys.exit(2)
            r.raise_for_status()
            if calado is not False:
                log.info("Ligado ao NAS de novo.")
            elif not getattr(principal, "ok", False):
                log.info("Ligado ao NAS. Esperando músicas. Pode minimizar esta janela.")
                principal.ok = True
            calado = False
            if r.status_code == 200:
                fazer(http, of, r.json())
                if v.uma:
                    return
        except httpx.HTTPError as e:
            if not calado:
                log.warning("Sem contato com o NAS (%s). Tentando a cada 10 segundos.", e)
                calado = True
            time.sleep(10)


if __name__ == "__main__":
    try:
        principal()
    except KeyboardInterrupt:
        print("\nAté a próxima.")
        os._exit(0)
