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


def cores(n: int = 1024) -> np.ndarray:
    """O degradê da casa em n passos. Mistura em OKLab, como o site, para o meio não ficar cinza."""
    a = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
    b = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
    c = np.array([TINTA, AZUL, CREME, LARANJA, VERMELHO, TINTA]) / 255
    lab = np.cbrt(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ a.T) @ b.T
    p = np.linspace(0, 1, n)
    lab = np.stack([np.interp(p, np.linspace(0, 1, 6), lab[:, k]) for k in range(3)], 1)
    x = np.clip((lab @ np.linalg.inv(b).T) ** 3 @ np.linalg.inv(a).T, 0, 1)
    return np.round(255 * np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)).astype(np.uint8)


def palco(w: int, h: int, cela: int = 1) -> Image.Image:
    """O degradê granulado do site: o centro no canto de baixo e a parte escura do lado do texto."""
    lw, lh = -(-w // cela), -(-h // cela)
    y, x = np.mgrid[:lh, :lw]
    t = 0.86 - np.hypot(x - 0.91 * lw, y - 0.97 * lh) / (1.07 * 0.9 * (lw * lh) ** 0.5)
    t += (np.random.default_rng(7).random((lh, lw, 3)).sum(2) - 1.5) * 0.18  # o grão muda o lugar na lista, não a luz
    im = Image.fromarray(cores()[np.clip(t * 1023, 0, 1023).astype(int)])
    return im.resize((lw * cela, lh * cela), Image.NEAREST).crop((0, 0, w, h))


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
