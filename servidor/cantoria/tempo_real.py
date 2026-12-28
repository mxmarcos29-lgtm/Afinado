"""WebSockets: todo mundo do evento vê a mesma fila; o palco recebe os comandos."""

from __future__ import annotations

import asyncio
import json
import math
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


def canto(v: dict) -> dict | None:
    """Confere o que o celular mandou: hora dele e pares [há quantos ms, altura em MIDI ou nada]."""
    def num(x, de: float, ate: float) -> bool:
        return type(x) in (int, float) and math.isfinite(x) and de <= x <= ate

    vs = v.get("v")
    if not num(v.get("t"), 0, 1e13) or not isinstance(vs, list) or not 0 < len(vs) <= 40:
        return None
    if not all(isinstance(p, list) and len(p) == 2 and num(p[0], 0, 5000) and (p[1] is None or num(p[1], 0, 127)) for p in vs):
        return None
    return {"tipo": "canto", "t": v["t"], "v": vs}


async def _fechar(ws: WebSocket) -> None:
    try:
        await ws.close(1013)
    except RuntimeError:
        pass
