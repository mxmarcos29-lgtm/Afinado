"""Conversa com o NAS: pega uma música, processa, devolve. Serve à janela e ao terminal.

O PC é que chama o NAS: não precisa abrir porta nem ter endereço fixo.
"""

from __future__ import annotations

import hmac
import json
import logging
import platform
import re
import secrets
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

from . import VERSAO, modelos

log = logging.getLogger("cantoria-pc")
CASA = Path(__file__).parents[1]


# -- configuração ------------------------------------------------------------------------------------
def ler_config(arquivo: Path) -> dict:
    try:
        c = json.loads(arquivo.read_text(encoding="utf-8-sig"))
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_config(arquivo: Path, c: dict) -> None:
    tmp = arquivo.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(arquivo)


def entender(colado: str) -> tuple[str, str] | None:
    """Endereço e chave a partir do texto copiado em Ajustes: http://192.168.0.10:8420#chave"""
    m = re.search(r"(https?://[^\s/#]+)/?\s*#?\s*([A-Za-z0-9_-]{16,})\s*$", colado.strip())
    return (m[1], m[2]) if m else None


def cliente(c: dict) -> httpx.Client:
    return httpx.Client(base_url=c["servidor"], headers={"Authorization": f"Bearer {c['chave']}"},
                        timeout=httpx.Timeout(60, connect=10), trust_env=False)


def conferir(servidor: str, chave: str) -> str:
    """Vazio se o NAS respondeu e aceitou a chave; senão, o que dizer para a pessoa."""
    try:
        with cliente({"servidor": servidor, "chave": chave}) as h:
            r = h.post("/api/pc/ola", json={"nome": meu_nome({}), "versao": VERSAO}, timeout=12)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return "O NAS não respondeu. Confira se ele está ligado e na mesma rede."
    if r.status_code in (401, 429):
        return "O NAS recusou a chave. Copie os dados de novo em Ajustes."
    if r.status_code != 200:
        return "O NAS está com uma versão antiga. Reinicie o app Cantoria no ZimaOS."
    return ""


def e_o_nas(servidor: str, chave: str, espera: float = 3) -> bool:
    """O NAS prova que tem a chave, sem a chave sair daqui. Em outra casa, o mesmo IP pode ser de outro aparelho."""
    n = secrets.token_urlsafe(16)
    try:
        r = httpx.get(f"{servidor}/api/pc/prova", params={"n": n}, timeout=httpx.Timeout(10, connect=espera), trust_env=False)
        veio = r.json()["prova"]
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError):
        return False
    return hmac.compare_digest(str(veio).encode(), hmac.new(chave.encode(), b"cantoria " + n.encode(), "sha256").hexdigest().encode())


def meu_nome(c: dict) -> str:
    return (c.get("nome") or platform.node() or "PC")[:40]


def acordado(sim: bool) -> None:
    """Impede o Windows de dormir no meio de uma música."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (1 if sim else 0))


def quem_separou(linhas) -> dict[str, dict]:
    """Do registro, quem separou cada música: para marcar as que ficaram prontas antes de isso ser guardado."""
    achadas, ligado, recusa, atual = {}, False, False, ""
    for l in linhas:
        if " usando " in l and "Cantoria PC " in l:
            ligado = False
        elif "A voz é separada pelo MVSep" in l:
            ligado = True
        elif "O MVSep não atendeu" in l:
            recusa = True
        elif m := re.search(r"^(?:\d\d/\d\d )?(?:\d\d:\d\d:\d\d\s+)?(.+): (começando \(música inteira\)|pronta em )", l):
            if m[2].startswith("começando"):
                atual, recusa = m[1], False
            elif m[1] == atual:
                achadas[atual] = {"onde": "MVSep" if ligado and not recusa else "PC", "recusa": recusa}
                atual = ""
    return achadas


class Cancelada(Exception):
    pass


class Recusada(Exception):
    pass


class Avisos:
    """Manda o andamento em segundo plano, para a rede não atrasar o processamento."""

    def __init__(self, http: httpx.Client, id: int, motor: Motor):
        self.http, self.url, self.motor = http, f"/api/pc/tarefa/{id}/andamento", motor
        self.cancelada = False
        self._fim = threading.Event()
        self._t = threading.Thread(target=self._rodar, daemon=True)
        self._t.start()

    def __call__(self, etapa: str, x: float) -> None:
        self.motor.etapa, self.motor.progresso = etapa, min(1.0, max(0.0, float(x)))
        if self.motor.pausado:
            acordado(False)
            while self.motor.pausado and not self.cancelada:
                time.sleep(0.2)
            acordado(True)
        if self.cancelada:
            raise Cancelada

    def _rodar(self) -> None:
        while True:
            try:
                r = self.http.post(self.url, json={"etapa": self.motor.etapa, "progresso": self.motor.progresso})
                self.cancelada = r.status_code == 410
            except httpx.HTTPError:
                pass
            if self._fim.wait(2):
                return

    def parar(self) -> None:
        self._fim.set()
        self._t.join(15)


class Motor:
    """situacao: ligando, modelos, esperando, trabalhando, sem_nas, recusada, erro."""

    def __init__(self, config: Path, pasta: Path, sem_gpu: bool = False):
        self.config, self.pasta, self.sem_gpu = config, pasta, sem_gpu
        self.situacao, self.musica, self.etapa, self.progresso = "ligando", "", "Preparando", 0.0
        self.erro, self.aparelho, self.pausado = "", "", False
        self.programa: dict | None = None  # o que o NAS tem para instalar aqui
        self.recarregar = False
        self.arquivo_historico = config.with_name("historico.json")
        try:
            self.feitas: list[dict] = json.loads(self.arquivo_historico.read_text(encoding="utf8"))[:50]
        except (OSError, ValueError):
            self.feitas = []
        if any("onde" not in x for x in self.feitas):
            self.marcar_antigas()

    def marcar_antigas(self) -> None:
        linhas = []
        for f in ("cantoria.log.1", "cantoria.log"):
            try:
                linhas += self.config.with_name(f).read_text(encoding="utf8", errors="replace").splitlines()
            except OSError:
                pass
        achadas = quem_separou(linhas)
        self.feitas = [x if "onde" in x else {**x, **achadas.get(f"{x['titulo']} - {x['artista']}", {"onde": ""})} for x in self.feitas]
        self.guardar()

    def anotar(self, t: dict, aviso: str, onde: str | None = "", recusa: bool = False) -> None:
        """Sem onde (None), só a letra foi refeita: vale quem separou da outra vez."""
        if onde is None:
            antes = next((x for x in self.feitas if (x["titulo"], x["artista"]) == (t["titulo"], t["artista"]) and x.get("onde")), {})
            onde, recusa = antes.get("onde", ""), antes.get("recusa", False)
        self.feitas = [{"titulo": t["titulo"], "artista": t["artista"], "aviso": aviso, "quando": time.time(),
                        "onde": onde, "recusa": recusa}, *self.feitas][:50]
        self.guardar()

    def guardar(self) -> None:
        try:
            self.arquivo_historico.write_text(json.dumps(self.feitas, ensure_ascii=False), encoding="utf8")
        except OSError as e:
            log.warning("Não consegui guardar o histórico: %s", e)

    def ola(self, http: httpx.Client) -> None:
        r = http.post("/api/pc/ola", json=self.oferta)
        if r.status_code == 401:
            raise Recusada
        if r.status_code == 200:  # NAS antigo responde 404 ou 405
            self.programa = r.json()

    def montar(self) -> None:
        from . import mvsep
        from .processar import Oficina

        self.recarregar = False
        c = ler_config(self.config)
        fora = None
        if c.get("mvsep"):
            fora = mvsep.MVSep(**c["mvsep"])
        self.rapido = bool(c.get("rapido"))
        self.of = Oficina(self.pasta, not (self.sem_gpu or c.get("sem_gpu")), fora, self.rapido)
        self.aparelho = self.of.aparelho
        self.oferta = {"nome": meu_nome(c), "gpu": self.aparelho, "versao": VERSAO}
        log.info("Cantoria PC %s, usando %s", VERSAO, self.aparelho)
        if fora:
            log.info("A voz é separada pelo MVSep, com %s.", fora.modelo.nome)

    def baixar_modelos(self, http: httpx.Client) -> None:
        """Tudo antes da primeira música, para ela não parecer travada."""
        faltam = [n for n in modelos.precisos(self.rapido) if not modelos.pronto(self.pasta, n)]
        total = sum(modelos.MODELOS[n].mb for n in faltam)
        feito, visto = 0, time.monotonic()
        for n in faltam:
            mb = modelos.MODELOS[n].mb

            def andar(x: float) -> None:
                nonlocal visto
                self.situacao, self.etapa, self.progresso = "modelos", f"{feito + mb * x:.0f} de {total} MB", (feito + mb * x) / total
                if time.monotonic() - visto > 20:
                    visto = time.monotonic()
                    try:
                        self.ola(http)
                    except httpx.HTTPError:
                        pass

            andar(0)
            try:
                modelos.garantir(self.pasta, n, log.info, andar)
            except Exception as e:
                if n != modelos.MELHOR or not modelos.pronto(self.pasta, modelos.RAPIDO):
                    raise
                log.warning("O modelo de mais qualidade não baixou (%s). Por enquanto, usando o rápido.", e)
                self.of.rapido = True
            feito += mb

    def rodar(self, uma: bool = False) -> None:
        self.montar()
        c = ler_config(self.config)
        http = cliente(c)
        falhas, ligado = 0, False
        while True:
            try:
                if self.recarregar:
                    self.montar()
                    ligado = False  # o modelo pode ter mudado: baixa agora, com o andamento na janela
                if not ligado:
                    self.ola(http)
                    self.baixar_modelos(http)
                    log.info("Ligado ao NAS. Esperando músicas.")
                    ligado, falhas = True, 0
                self.situacao, self.musica, self.progresso, self.erro = "esperando", "", 0.0, ""
                if self.pausado:
                    self.ola(http)
                    self._dormir(20, lambda: not self.pausado)
                    continue
                r = http.post("/api/pc/tarefa", json=self.oferta)
                if r.status_code == 401:
                    raise Recusada
                r.raise_for_status()
                if r.status_code == 200:
                    self.fazer(http, r.json())
                    if uma:
                        return
                else:
                    self.ola(http)
            except Recusada:
                self.situacao = "recusada"
                log.error("O NAS recusou a chave.")
                return
            except httpx.HTTPError as e:
                if not falhas:
                    log.warning("Sem contato com o NAS (%s). Tentando a cada 10 segundos.", e)
                falhas, ligado = falhas + 1, False
                self.situacao = "sem_nas"
                self._dormir(10)
            except Exception as e:
                log.exception("Erro")
                self.situacao, self.erro, ligado = "erro", str(e)[:200], False
                self._dormir(20)

    @staticmethod
    def _dormir(s: float, ate=lambda: False) -> None:
        fim = time.monotonic() + s
        while time.monotonic() < fim and not ate():
            time.sleep(0.2)

    def baixar(self, http: httpx.Client, id: int, som: str, pasta: Path):
        import soundfile as sf

        f = pasta / f"{som}.flac"
        with http.stream("GET", f"/api/pc/tarefa/{id}/{som}.flac") as r:
            r.raise_for_status()
            with f.open("wb") as d:
                for b in r.iter_bytes(1 << 20):
                    d.write(b)
        x, taxa = sf.read(f, dtype="float32", always_2d=True)
        assert taxa == 44100 and x.shape[1] == 2
        return x.T

    def fazer(self, http: httpx.Client, t: dict) -> None:
        import numpy as np
        import soundfile as sf

        id = t["id"]
        nome = f"{t['titulo']} - {t['artista']}"
        log.info("%s: começando (%s)", nome, "música inteira" if t["tipo"] == "completa" else "só a letra")
        ini = time.time()
        self.musica, self.etapa, self.progresso, self.situacao = t["titulo"], "Preparando", 0.0, "trabalhando"
        avisos = Avisos(http, id, self)
        acordado(True)
        try:
            with tempfile.TemporaryDirectory() as d:
                p = Path(d)
                arquivos = {}
                if t["tipo"] == "completa":
                    voz, inst, r = self.of.completa(self.baixar(http, id, "original", p), t["letra"], avisos)
                    # Mesma redução nos dois: a soma precisa continuar igual ao original.
                    pico = max(1.0, float(np.abs(voz).max()), float(np.abs(inst).max()))
                    for n, x in (("voz", voz), ("instrumental", inst)):
                        sf.write(p / f"{n}-s.flac", (x / pico).T, 44100, subtype="PCM_16")
                        arquivos[n] = (p / f"{n}-s.flac").open("rb")
                else:
                    r = self.of.so_letra(self.baixar(http, id, "voz", p), t["letra"], avisos)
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
            inteira = t["tipo"] == "completa"
            self.anotar(t, "" if r["letra"] else "Sem letra", self.of.onde if inteira else None, inteira and self.of.recusa)
        except (Cancelada, httpx.HTTPStatusError) as e:
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code != 410:
                raise
            log.info("%s: cancelada no NAS", nome)
        except httpx.TransportError:
            raise
        except Exception as e:
            log.exception("%s: falhou", nome)
            self.anotar(t, "Não deu certo")
            http.post(f"/api/pc/tarefa/{id}/falha", json={"motivo": f"{type(e).__name__}: {e}"[:900]})
        finally:
            avisos.parar()
            acordado(False)


class SoPalco(Motor):
    """No notebook da festa: não prepara músicas. Só mantém o caminho até o NAS, pela rede de casa ou pela internet."""

    destino = ""

    def montar(self) -> None:
        self.oferta = {"nome": meu_nome(ler_config(self.config)), "versao": VERSAO}
        log.info("Cantoria %s, só para o palco", VERSAO)

    def escolher(self) -> str:
        """O primeiro caminho que responde, com o de casa na frente. Vazio se nenhum."""
        c = ler_config(self.config)
        for s in dict.fromkeys(x.rstrip("/") for x in (c.get("rede"), c.get("servidor"), c.get("publico")) if x):
            if e_o_nas(s, c["chave"]):
                return s
        return ""

    def aprender(self, http: httpx.Client) -> None:
        """Endereços trocados em Ajustes chegam aqui sem instalar de novo."""
        novos = {k: v for k, v in http.get("/api/pc/enderecos").raise_for_status().json().items() if k in ("rede", "publico") and v}
        c = ler_config(self.config)
        if c | novos != c:
            gravar_config(self.config, c | novos)

    def rodar(self, uma: bool = False) -> None:
        self.montar()
        while True:
            try:
                achou = self.escolher()
                if not achou:
                    if self.situacao != "sem_nas":
                        log.warning("Sem contato com o NAS. Tentando a cada 10 segundos.")
                    self.situacao = "sem_nas"
                else:
                    if achou != self.destino or self.situacao != "esperando":
                        log.info("Ligado ao NAS por %s", achou)
                    self.destino = achou
                    with cliente(ler_config(self.config) | {"servidor": achou}) as http:
                        self.ola(http)
                        self.aprender(http)
                    self.situacao = "esperando"
            except Recusada:
                self.situacao = "recusada"
                log.error("O NAS recusou a chave.")
                return
            except httpx.HTTPError as e:
                log.warning("O NAS não respondeu direito: %s", e)
                self.situacao = "sem_nas"
            except Exception as e:
                log.exception("Erro")
                self.situacao, self.erro = "erro", str(e)[:200]
            if uma:
                return
            self._dormir(20 if self.situacao == "esperando" else 10)
