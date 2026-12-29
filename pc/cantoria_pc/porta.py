"""O site do NAS também em 127.0.0.1, só para este PC: aí o navegador libera o microfone sem precisar de https."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Callable
from urllib.parse import urlsplit

log = logging.getLogger("cantoria")
PORTA = 8420
SEM_NAS = "<!doctype html><meta charset=utf-8><title>Cantoria</title><h1>O NAS não respondeu</h1><p>Confira se ele está ligado e na mesma rede.</p>".encode()


async def _passar(de: asyncio.StreamReader, para: asyncio.StreamWriter) -> None:
    try:
        while dados := await de.read(65536):
            para.write(dados)
            await para.drain()
        para.write_eof()
    except (OSError, asyncio.IncompleteReadError):
        para.close()


class Porta:
    def __init__(self, servidor: Callable[[], str], porta: int = PORTA):
        self.servidor, self.porta = servidor, 0
        self._pronta, self._laco, self._tarefa = threading.Event(), None, None
        self._fio = threading.Thread(target=lambda: asyncio.run(self._comecar(porta)), daemon=True)
        self._fio.start()

    async def _comecar(self, porta: int) -> None:
        self._laco, self._tarefa = asyncio.get_running_loop(), asyncio.current_task()
        try:
            await self._rodar(porta)
        except asyncio.CancelledError:
            pass

    def fechar(self) -> None:
        """Solta a porta e as conexões, para a versão nova do programa ficar no mesmo endereço."""
        if self._laco and self._fio.is_alive():
            self._laco.call_soon_threadsafe(self._tarefa.cancel)
            self._fio.join(3)

    async def _rodar(self, porta: int) -> None:
        # A preferida primeiro, com paciência: a versão antiga pode estar fechando.
        for p in [porta] * 8 + list(range(porta + 1, porta + 5)):
            try:
                s = await asyncio.start_server(self._atender, "127.0.0.1", p)
                break
            except OSError:
                if p == porta:
                    await asyncio.sleep(0.3)
        else:
            log.warning("As portas de %d a %d estão ocupadas: o site abre pelo endereço do NAS, sem microfone.", porta, porta + 4)
            self._pronta.set()
            return
        self.porta = p
        self._pronta.set()
        try:
            await asyncio.Event().wait()
        finally:
            s.close()

    async def _atender(self, de: asyncio.StreamReader, para: asyncio.StreamWriter) -> None:
        u = urlsplit(self.servidor())
        try:
            if u.hostname in ("127.0.0.1", "localhost") and u.port == self.porta:
                raise OSError("o endereço do NAS aponta para este programa")
            nde, npara = await asyncio.wait_for(asyncio.open_connection(u.hostname, u.port or 80), 10)
        except (OSError, asyncio.TimeoutError):
            try:
                await de.read(65536)
                para.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(SEM_NAS) + SEM_NAS)
                await para.drain()
            except OSError:
                pass
            para.close()
            return
        try:
            await asyncio.gather(_passar(de, npara), _passar(nde, para))
        finally:
            npara.close()
            para.close()

    def endereco(self) -> str:
        """O endereço para abrir no navegador deste PC."""
        servidor = self.servidor()
        if servidor.startswith("https:"):
            return servidor
        self._pronta.wait(4)
        return f"http://127.0.0.1:{self.porta}" if self.porta and servidor else servidor
