"""O símbolo da Cantoria e os ícones da janela, desenhados aqui para não depender de arquivos."""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw

CREME, LARANJA, VERMELHO, AZUL, TINTA = (255, 240, 220), (255, 143, 43), (232, 56, 44), (31, 75, 255), (7, 8, 15)
BOLINHA = {"trabalhando": (45, 200, 110), "modelos": (45, 200, 110), "pausado": (150, 150, 160),
           "sem_nas": (240, 70, 60), "recusada": (240, 70, 60), "erro": (240, 70, 60)}


def marca(tam: int, situacao: str = "", fundo: bool = True) -> Image.Image:
    """Com situação, uma bolinha no canto: verde trabalhando, cinza em pausa, vermelha com problema."""
    s = max(tam, 16) * 4
    k = s / 64
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if fundo:
        d.rounded_rectangle([0, 0, s - 1, s - 1], 14 * k, fill=TINTA)
    for cor, ps in ((LARANJA, ((16, 14), (29, 14), (22, 50), (9, 50))), (CREME, ((35, 14), (55, 14), (53, 24), (33, 24))),
                    (AZUL, ((31, 32), (51, 32), (49, 42), (29, 42)))):
        d.polygon([(x * k, y * k) for x, y in ps], fill=cor)
    if cor := BOLINHA.get(situacao):
        r, c = s * 0.2, s * 0.78
        d.ellipse([c - r * 1.25, c - r * 1.25, c + r * 1.25, c + r * 1.25], fill=TINTA)
        d.ellipse([c - r, c - r, c + r, c + r], fill=cor)
    return im.resize((tam, tam), Image.LANCZOS)


def gravar_ico(f: Path) -> Path:
    ts = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    ims = [marca(t) for t in ts]
    ims[-1].save(f, format="ICO", sizes=[(t, t) for t in ts], append_images=ims[:-1])
    return f


def palco(w: int, h: int) -> Image.Image:
    """O arco granulado da entrada do site, no canto do cartão."""
    rng = random.Random(7)
    im = Image.new("RGB", (w, h), TINTA)
    px = im.load()
    raio = h * 1.5
    for y in range(h):
        for x in range(max(0, int(w - raio * 1.35)), w):
            d = (((w * 1.02 - x) / 1.25) ** 2 + (h * 1.35 - y) ** 2) ** 0.5 / raio + rng.gauss(0, 0.07)
            if d < 0.42:
                px[x, y] = LARANJA
            elif d < 0.62:
                px[x, y] = VERMELHO if rng.random() < (0.62 - d) / 0.12 else TINTA
            elif d < 0.95:
                px[x, y] = AZUL if rng.random() < (0.95 - d) / 0.22 else TINTA
    return im


def desenho(nome: str, cor: tuple, tam: int) -> Image.Image:
    s, w = 128, 11
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def linha(*ps):
        d.line(ps, fill=cor, width=w, joint="curve")
        for x, y in (ps[0], ps[-1]):
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=cor)

    if nome == "inicio":
        linha((44, 98), (44, 30), (100, 20), (100, 88))
        for x, y in ((30, 98), (86, 88)):
            d.ellipse([x - 16, y - 14, x + 16, y + 14], outline=cor, width=w)
    elif nome == "ajustes":
        for y, x in ((34, 84), (64, 46), (94, 78)):
            linha((18, y), (110, y))
            d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=cor)
    elif nome == "registro":
        for y, x in ((34, 110), (64, 110), (94, 74)):
            linha((18, y), (x, y))
    elif nome == "pausar":
        linha((46, 30), (46, 98))
        linha((82, 30), (82, 98))
    elif nome == "continuar":
        d.polygon([(42, 24), (42, 104), (104, 64)], fill=cor)
    elif nome == "abrir":
        linha((56, 26), (24, 26), (24, 104), (102, 104), (102, 72))
        linha((62, 66), (106, 22))
        linha((76, 22), (106, 22), (106, 52))
    return im.resize((tam, tam), Image.LANCZOS)
