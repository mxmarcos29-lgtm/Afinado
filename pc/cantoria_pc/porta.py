"""O site do NAS também em 127.0.0.1, só para este PC: aí o navegador libera o microfone sem precisar de https."""

from __future__ import annotations

import asyncio
import logging
import re
import ssl
import threading
from typing import Callable
from urllib.parse import SplitResult, urlsplit

log = logging.getLogger("cantoria")
PORTA = 8420
SEM_NAS = "<!doctype html><meta charset=utf-8><title>Cantoria</title><h1>O NAS não respondeu</h1><p>Confira se ele está ligado e se este computador está na internet ou na mesma rede.</p>".encode()


async def _passar(de: asyncio.StreamReader, para: asyncio.StreamWriter) -> None:
    try:
        while dados := await de.read(65536):
            para.write(dados)
            await para.drain()
        # Em https não dá para avisar só "terminei de mandar": fecha.
        para.write_eof() if para.can_write_eof() else para.close()
    except (OSError, asyncio.IncompleteReadError):
        para.close()


def pedido_para(cabeca: bytes, u: SplitResult, daqui: str) -> bytes:
    """O pedido feito a 127.0.0.1, com o nome do endereço público. Origem de outro site segue como veio, e o NAS recusa."""
    linhas = cabeca.decode("latin-1").split("\r\n")
    troca = any(re.match(r"upgrade:", l, re.I) for l in linhas)
    saida = [linhas[0]]
    for l in linhas[1:]:
        nome, _, valor = l.partition(":")
        match nome.lower():
            case "host":
                l = f"Host: {u.netloc}"
            case "origin" if valor.strip() == daqui:
                l = f"Origin: {u.scheme}://{u.netloc}"
            case "connection" if not troca:
                continue
        saida.append(l)
    if not troca:  # um pedido por ligação: só o primeiro cabeçalho precisa ser trocado
        saida.insert(1, "Connection: close")
    return "\r\n".join(saida).encode("latin-1")


def resposta_de(cabeca: bytes) -> bytes:
    """Aqui é http: o cookie não pode exigir https. E o navegador precisa saber que esta ligação não continua."""
    cabeca = re.sub(rb"(?im)^(set-cookie:.*?);\s*secure\b", rb"\1", cabeca)
    if cabeca.split(b" ", 2)[1:2] == [b"101"]:
        return cabeca
    return re.sub(rb"(?im)^connection:.*\r\n", b"", cabeca)[:-2] + b"Connection: close\r\n\r\n"


async def _cabeca(de: asyncio.StreamReader) -> bytes:
    try:
        return await de.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError) as e:
        raise OSError("cabeçalho incompleto") from e


class Porta:
    """sempre: também leva ao endereço https por 127.0.0.1, para o login e as músicas baixadas valerem dentro e fora de casa."""

    def __init__(self, servidor: Callable[[], str], porta: int = PORTA, sempre: bool = False):
        self.servidor, self.porta, self.sempre, self._tls = servidor, 0, sempre, None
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
        seguro = u.scheme == "https"
        try:
            if u.hostname in ("127.0.0.1", "localhost") and u.port == self.porta:
                raise OSError("o endereço do NAS aponta para este programa")
            nde, npara = await asyncio.wait_for(asyncio.open_connection(
                u.hostname, u.port or (443 if seguro else 80), ssl=self._seguro() if seguro else None), 10)
        except (OSError, asyncio.TimeoutError):
            return await self._avisar(de, para)
        try:
            if seguro:
                npara.write(pedido_para(await _cabeca(de), u, f"http://127.0.0.1:{self.porta}"))
                ida = asyncio.create_task(_passar(de, npara))
                try:
                    resposta = resposta_de(await _cabeca(nde))
                except OSError:  # o endereço público atende, mas o NAS atrás dele não
                    ida.cancel()
                    return await self._avisar(de, para, False)
                para.write(resposta)
                await asyncio.gather(ida, _passar(nde, para))
                return
            await asyncio.gather(_passar(de, npara), _passar(nde, para))
        except OSError:
            pass
        finally:
            npara.close()
            para.close()

    async def _avisar(self, de: asyncio.StreamReader, para: asyncio.StreamWriter, ler: bool = True) -> None:
        try:
            if ler:
                await de.read(65536)
            para.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(SEM_NAS) + SEM_NAS)
            await para.drain()
        except OSError:
            pass
        para.close()

    def _seguro(self) -> ssl.SSLContext:
        if not self._tls:
            import certifi

            self._tls = ssl.create_default_context(cafile=self.certificados or certifi.where())
        return self._tls

    certificados = ""  # só os testes trocam

    def endereco(self) -> str:
        """O endereço para abrir no navegador deste PC."""
        servidor = self.servidor()
        if servidor.startswith("https:") and not self.sempre:
            return servidor
        self._pronta.wait(4)
        return f"http://127.0.0.1:{self.porta}" if self.porta and servidor else servidor
