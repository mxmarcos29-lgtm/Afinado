"""Ordem dos pedidos. No rodízio, a 2ª música de alguém espera a 1ª de todo mundo."""

from __future__ import annotations

from .banco import Banco


def _dono(p: dict) -> str:
    return f"c{p['convidado']}" if p["convidado"] else f"n{p['cantor'].casefold()}"


def lugar(b: Banco, evento: dict, pedido: dict) -> float:
    """Posição (ordem) de um pedido novo."""
    ps = b.todos(
        "SELECT * FROM pedidos WHERE evento=? AND estado IN ('espera','cantando','cantada') AND id<>?"
        " ORDER BY CASE estado WHEN 'cantada' THEN 0 WHEN 'cantando' THEN 1 ELSE 2 END, ordem",
        evento["id"], pedido.get("id", 0),
    )
    fila = [p for p in ps if p["estado"] == "espera"]
    fim = (max((p["ordem"] for p in ps), default=0.0)) + 1024
    if not evento["rodizio"] or not fila:
        return fim
    vez: dict[str, int] = {}
    vezes = {}
    for p in ps:
        vez[_dono(p)] = vez.get(_dono(p), 0) + 1
        vezes[p["id"]] = vez[_dono(p)]
    minha = vez.get(_dono(pedido), 0) + 1
    antes = [i for i, p in enumerate(fila) if vezes[p["id"]] <= minha]
    if not antes:
        return fila[0]["ordem"] - 1024
    i = antes[-1]
    if i + 1 == len(fila):
        return fim
    return (fila[i]["ordem"] + fila[i + 1]["ordem"]) / 2


def mover(b: Banco, evento: int, pedido: int, para: int) -> None:
    """Coloca o pedido na posição `para` (0 = próximo) e renumera a fila."""
    with b.transacao():
        ids = [x["id"] for x in b.todos(
            "SELECT id FROM pedidos WHERE evento=? AND estado='espera' ORDER BY ordem, id", evento)]
        if pedido not in ids:
            return
        base = b.valor("SELECT MAX(ordem) FROM pedidos WHERE evento=? AND estado NOT IN ('espera','pendente')", evento) or 0
        ids.remove(pedido)
        ids.insert(max(0, min(para, len(ids))), pedido)
        for i, x in enumerate(ids):
            b.mudar("pedidos", x, ordem=base + 1024 * (i + 1))
