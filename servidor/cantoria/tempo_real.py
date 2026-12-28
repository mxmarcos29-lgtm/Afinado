"""WebSockets: todo mundo do evento vê a mesma fila; o palco recebe os comandos."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field

from fastapi import WebSocket


@dataclass(eq=False)
class Linha:
    ws: WebSocket
    evento: int
    palco: bool
    saida: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=100))


class Central:
    def __init__(self):
        self.linhas: set[Linha] = set()
        self.laco: asyncio.AbstractEventLoop | None = None
        self._sujos: set[int] = set()
        self._acordar = asyncio.Event()
        self.tocando: dict[int, dict] = {}  # evento -> o que o palco contou por último

    def mudou(self, evento: int | None = None) -> None:
        """Pode ser chamado de qualquer thread. None = todos os eventos abertos na tela."""
        if self.laco and not self.laco.is_closed():
            self.laco.call_soon_threadsafe(self._marcar, evento)

    def _marcar(self, evento: int | None) -> None:
        self._sujos |= {l.evento for l in self.linhas} if evento is None else {evento}
        self._acordar.set()

    async def difundir(self, estado_de) -> None:
        """Junta mudanças próximas e manda no máximo ~4 vezes por segundo."""
        while True:
            await self._acordar.wait()
            self._acordar.clear()
            sujos, self._sujos = self._sujos, set()
            for ev in sujos:
                if any(l.evento == ev for l in self.linhas):
                    self.mandar(ev, {"tipo": "estado", **await asyncio.to_thread(estado_de, ev)})
            await asyncio.sleep(0.25)

    def mandar(self, evento: int, msg: dict, so_palco: bool = False) -> int:
        n = 0
        texto = json.dumps(msg, ensure_ascii=False)
        for l in list(self.linhas):
            if l.evento == evento and (l.palco or not so_palco):
                try:
                    l.saida.put_nowait(texto)
                    n += 1
                except asyncio.QueueFull:  # celular dormindo: que reconecte
                    self.linhas.discard(l)
                    l.saida = asyncio.Queue()
                    asyncio.ensure_future(_fechar(l.ws))
        return n


async def _fechar(ws: WebSocket) -> None:
    try:
        await ws.close(1013)
    except RuntimeError:
        pass
