"""O que o NAS faz com cada música: baixar, achar a letra e deixar pronta para o PC.

Depois disto a música já toca (áudio original e letra por linha). O PC melhora: tira a voz,
sincroniza palavra por palavra e desenha a melodia.
"""

from __future__ import annotations

import json
import logging
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import config, letras, titulos, youtube
from .banco import Banco

log = logging.getLogger("cantoria")
PRAZO_PC = 120  # segundos sem notícia do PC até devolver a tarefa à fila


def ffmpeg(*args: str, prazo: int = 600) -> str:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args],
                       capture_output=True, text=True, timeout=prazo)
    if r.returncode:
        raise RuntimeError(f"ffmpeg: {r.stderr[-600:]}")
    return r.stderr


def escrever(arquivo: Path, dados) -> None:
    """Troca de uma vez: quem estiver lendo nunca vê meio arquivo."""
    tmp = arquivo.with_suffix(arquivo.suffix + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf8")
    tmp.replace(arquivo)


def ler(arquivo: Path):
    return json.loads(arquivo.read_text(encoding="utf8")) if arquivo.is_file() else None


class Preparo:
    def __init__(self, banco: Banco, avisar):
        self.b, self.avisar = banco, avisar
        self.fila: queue.Queue[int | None] = queue.Queue()
        self._parar = threading.Event()
        self._fios: list[threading.Thread] = []
        self.nova_tarefa = threading.Condition()

    def pasta(self, id: int) -> Path:
        return config.MUSICAS / str(id)

    # -- ciclo de vida ---------------------------------------------------------------------------
    def iniciar(self) -> None:
        for m in self.b.todos("SELECT id FROM musicas WHERE estado IN ('baixando','letra')"):
            self.fila.put(m["id"])
        for alvo in (self._baixador, self._baixador, self._vigia):
            t = threading.Thread(target=alvo, daemon=True)
            t.start()
            self._fios.append(t)

    def parar(self) -> None:
        self._parar.set()
        self.fila.put(None)
        self.fila.put(None)
        with self.nova_tarefa:
            self.nova_tarefa.notify_all()

    @property
    def parado(self) -> bool:
        return self._parar.is_set()

    def _vigia(self) -> None:
        proxima = 0.0
        while not self._parar.wait(10):
            self.devolver_abandonadas()
            if time.time() > proxima and self.b.ajuste("atualizar_ytdlp", True):
                proxima = time.time() + 86400
                try:
                    youtube.atualizar()
                except Exception as e:
                    log.warning("yt-dlp não atualizou: %s", e)

    def _baixador(self) -> None:
        while (id := self.fila.get()) is not None:
            try:
                self.preparar(id)
            except Exception as e:
                msg = str(e) if isinstance(e, youtube.Falha) else "Algo deu errado ao preparar a música."
                if not isinstance(e, youtube.Falha):
                    log.exception("música %s", id)
                self.b.mudar("musicas", id, estado="erro", erro=msg, etapa="", progresso=0)
                self.avisar(id)

    # -- entrada ---------------------------------------------------------------------------------
    def adicionar(self, video: str, titulo: str = "", canal: str = "", duracao: float = 0) -> int:
        """Põe o vídeo na biblioteca (ou acha o que já está lá) e começa a preparar."""
        with self.b.transacao():
            m = self.b.um("SELECT * FROM musicas WHERE video=?", video)
            if m and m["estado"] != "erro":
                return m["id"]
            if shutil.disk_usage(config.DADOS).free < config.ESPACO_MIN:
                raise youtube.Falha("O servidor está sem espaço para músicas novas.")
            if m:
                id = m["id"]
                self.b.mudar("musicas", id, estado="baixando", erro=None, progresso=0)
            else:
                artista, nome = titulos.separar(titulo or video, canal)
                id = self.b.inserir("musicas", video=video, titulo=nome or titulo or video, artista=artista,
                                    titulo_video=titulo, canal=canal, duracao=duracao)
        self.fila.put(id)
        self.avisar(id)
        return id

    def preparar(self, id: int) -> None:
        m = self.b.um("SELECT * FROM musicas WHERE id=?", id)
        if not m:
            return
        pasta = self.pasta(id)
        pasta.mkdir(parents=True, exist_ok=True)
        if not (pasta / "original.ogg").is_file():
            self._baixar(m, pasta)
        m = self.b.um("SELECT * FROM musicas WHERE id=?", id)
        self.b.mudar("musicas", id, estado="letra", etapa="Procurando a letra", progresso=0, tocavel=1)
        self.avisar(id)
        if not (pasta / "bruta.json").is_file():
            self.achar_letra(m)
        self.enfileirar(id, "completa")

    def _baixar(self, m: dict, pasta: Path) -> None:
        id = m["id"]
        ultimo = 0.0

        def progresso(etapa: str, de: float, ate: float):
            def f(x: float) -> None:
                nonlocal ultimo
                if time.monotonic() - ultimo > 1:
                    ultimo = time.monotonic()
                    self.b.mudar("musicas", id, etapa=etapa, progresso=round(de + (ate - de) * x, 3))
                    self.avisar(id)
            return f

        d = youtube.detalhes(m["video"])
        artista, titulo = titulos.separar(d["titulo"], d["canal"])
        if d["musica"] and d["artista"]:
            artista, titulo = d["artista"], titulos.limpar(d["musica"])
        self.b.mudar("musicas", id, titulo=titulo or d["titulo"], artista=artista,
                     titulo_video=d["titulo"], canal=d["canal"], duracao=d["duracao"])
        tmp = pasta / "tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir()
        try:
            som = youtube.baixar(m["video"], tmp, "ba/b", "som", progresso("Baixando", 0, 0.6))
            for capa in tmp.glob("som.jpg"):
                capa.replace(pasta / "capa.jpg")
            ffmpeg("-i", str(som), "-vn", "-ac", "2", "-ar", "48000", "-c:a", "libopus", "-b:a", "192k",
                   str(tmp / "original.ogg"))
            v = ffmpeg("-i", str(tmp / "original.ogg"), "-af", "ebur128", "-f", "null", "-")
            lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", v)
            dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", v)
            # Todas no mesmo volume: ninguém precisa correr para o botão entre uma e outra.
            ganho = max(-12.0, min(8.0, -15.0 - float(lufs[-1]))) if lufs else 0.0
            duracao = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else d["duracao"]
            self.b.mudar("musicas", id, ganho=round(ganho, 1), duracao=duracao)
            if self.b.ajuste("baixar_video", True):
                try:
                    f = youtube.baixar(
                        m["video"], tmp,
                        "bv*[height<=720][vcodec^=avc1]/bv*[height<=720]/bv*", "video",
                        progresso("Baixando o vídeo", 0.6, 1))
                    f.replace(pasta / f"video{f.suffix}")
                    self.b.mudar("musicas", id, tem_video=1)
                except youtube.Falha as e:  # o vídeo é só enfeite
                    log.warning("sem vídeo para %s: %s", m["video"], e)
            (tmp / "original.ogg").replace(pasta / "original.ogg")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # -- letra -----------------------------------------------------------------------------------
    def achar_letra(self, m: dict) -> None:
        try:
            c = letras.melhor(m["titulo"], m["artista"], m["duracao"])
        except Exception as e:
            log.warning("LRCLIB: %s", e)
            c = None
        if c:
            def bate(t: str, a: str) -> bool:
                return titulos.parecidos(c["titulo"], t) > 0.8 and titulos.parecidos(c["artista"], a) > 0.5

            if bate(m["titulo"], m["artista"]) or bate(m["artista"], m["titulo"]):
                self.b.mudar("musicas", m["id"], titulo=c["titulo"], artista=c["artista"])
            self.usar_letra(m["id"], c["texto"], "LRCLIB")

    def usar_letra(self, id: int, texto: str, fonte: str) -> bool:
        linhas = letras.ler(texto)
        if not any(l["texto"] for l in linhas):
            return False
        m = self.b.um("SELECT * FROM musicas WHERE id=?", id)
        p = self.pasta(id)
        p.mkdir(parents=True, exist_ok=True)
        escrever(p / "bruta.json", {"fonte": fonte, "linhas": linhas})
        escrever(p / "letra.json", letras.montar(linhas, m["duracao"], fonte))
        self.b.mudar("musicas", id, letra_fonte=fonte, certeza=None, versao=m["versao"] + 1)
        return True

    # -- tarefas do PC ---------------------------------------------------------------------------
    def enfileirar(self, id: int, tipo: str) -> None:
        with self.b.transacao():
            self.b.fazer("DELETE FROM tarefas WHERE musica=? AND estado<>'andando'", id)
            urgente = self.b.valor(
                "SELECT COUNT(*) FROM pedidos p JOIN eventos e ON e.id=p.evento"
                " WHERE p.musica=? AND p.estado='espera' AND e.estado='ao_vivo'", id)
            self.b.inserir("tarefas", musica=id, tipo=tipo, prioridade=1 if urgente else 0)
            self.b.mudar("musicas", id, estado="fila", etapa="Esperando o PC", progresso=0, erro=None)
        self.avisar(id)
        with self.nova_tarefa:
            self.nova_tarefa.notify_all()

    def pegar_tarefa(self, pc: str) -> dict | None:
        with self.b.transacao():
            t = self.b.um(
                "SELECT t.* FROM tarefas t WHERE t.estado='espera' AND NOT EXISTS"
                " (SELECT 1 FROM tarefas a WHERE a.musica=t.musica AND a.estado='andando')"
                " ORDER BY t.prioridade DESC, t.criado, t.id LIMIT 1")
            if not t:
                return None
            self.b.mudar("tarefas", t["id"], estado="andando", pc=pc, renovada=time.time(),
                         tentativas=t["tentativas"] + 1)
            self.b.mudar("musicas", t["musica"], estado="processando", etapa="Enviando ao PC", progresso=0)
        self.avisar(t["musica"])
        return t

    def devolver_abandonadas(self) -> None:
        for t in self.b.todos("SELECT * FROM tarefas WHERE estado='andando' AND renovada<?",
                              time.time() - PRAZO_PC):
            self.falhou(t, "O PC parou de responder.")

    def falhou(self, t: dict, motivo: str) -> None:
        log.warning("tarefa %s (música %s): %s", t["id"], t["musica"], motivo)
        with self.b.transacao():
            if t["tentativas"] < 3:
                self.b.mudar("tarefas", t["id"], estado="espera", pc=None, renovada=None)
                self.b.mudar("musicas", t["musica"], estado="fila", etapa="Esperando o PC", progresso=0)
            else:
                self.b.mudar("tarefas", t["id"], estado="falhou")
                self.b.mudar("musicas", t["musica"], estado="erro", etapa="", progresso=0, erro=motivo[:300])
        self.avisar(t["musica"])

    def concluir(self, t: dict, resultado: dict, voz: Path | None, inst: Path | None) -> None:
        id, p = t["musica"], self.pasta(t["musica"])
        novos = {}
        if voz and inst:
            for origem, nome in ((voz, "voz"), (inst, "instrumental")):
                ffmpeg("-i", str(origem), "-ar", "48000", "-c:a", "libopus", "-b:a", "160k",
                       str(p / f"{nome}.tmp.ogg"))
            for nome in ("voz", "instrumental"):
                (p / f"{nome}.tmp.ogg").replace(p / f"{nome}.ogg")
            novos["separada"] = 1
        m = self.b.um("SELECT * FROM musicas WHERE id=?", id)
        if letra := resultado.get("letra"):
            escrever(p / "letra.json", letra)
            novos |= {"certeza": letra.get("certeza"), "letra_fonte": letra.get("fonte")}
        if resultado.get("lingua"):
            novos["lingua"] = resultado["lingua"]
        if resultado.get("notas") is not None:
            escrever(p / "notas.json", resultado["notas"])
            novos["tem_notas"] = int(bool(resultado["notas"].get("notas")))
        with self.b.transacao():
            self.b.mudar("tarefas", t["id"], estado="feita")
            pendente = self.b.valor("SELECT COUNT(*) FROM tarefas WHERE musica=? AND estado='espera'", id)
            self.b.mudar("musicas", id, estado="fila" if pendente else "pronta",
                         etapa="Esperando o PC" if pendente else "", progresso=0, erro=None,
                         versao=m["versao"] + 1, **novos)
        self.avisar(id)
