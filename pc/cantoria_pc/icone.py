"""O símbolo da Cantoria e os ícones da janela, desenhados aqui para não depender de arquivos."""

from __future__ import annotations

from pathlib import Path

import numpy as np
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


def palco(w: int, h: int, escala: float = 1) -> Image.Image:
    """O meio-tom do site: cores chapadas que trocam por pontos, com o centro no canto de baixo e o escuro do lado do texto."""
    cela, giro = 9 * escala, np.radians(28.7)
    c, s = np.cos(giro), np.sin(giro)
    y, x = np.mgrid[:h, :w] + 0.5
    gx, gy = (c * x + s * y) / cela, (c * y - s * x) / cela
    pontos = []  # os quatro pontos em volta de cada pixel: o lugar deles na lista de cores e a distância
    for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        px, py = np.floor(gx) + dx, np.floor(gy) + dy
        fora = np.hypot((c * px - s * py) * cela - 0.91 * w, (s * px + c * py) * cela - 0.97 * h) / (0.96 * (w * h) ** 0.5)
        pontos.append((5 * (0.86 - fora), np.hypot(gx - px, gy - py) * cela))
    im = np.full((h, w, 3), TINTA, float)
    for j, cor in enumerate((AZUL, CREME, LARANJA, VERMELHO, TINTA)):
        tinta = np.zeros((h, w))
        for lugar, longe in pontos:
            f = np.clip((lugar - j - 0.14) / 0.72, 0, 1)
            tinta = np.maximum(tinta, np.where(f > 0, np.clip(0.74 * cela * f**0.65 - longe + 0.5, 0, 1), 0))
        im += (np.array(cor) - im) * tinta[..., None]
    return Image.fromarray(im.round().astype(np.uint8))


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
