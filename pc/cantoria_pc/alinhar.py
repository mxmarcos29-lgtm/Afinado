"""Sincroniza a letra com o canto, palavra por palavra.

O modelo diz, a cada 20 ms, a chance de cada letra estar sendo cantada. Um caminho de Viterbi
(CTC) encaixa a letra inteira nesse mapa. Entre os versos há um "curinga" que absorve o que é
cantado mas não está escrito (vocalizes, falas, backing). Os tempos da letra sincronizada da
internet, quando existem, só servem de cerca: o vídeo do YouTube quase nunca começa no mesmo
ponto que o disco.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .texto import cantado

TAXA = 16000
QUADRO = 320
Q_S = QUADRO / TAXA
CURINGA = -1.2  # custo por quadro de ignorar algo cantado que não está na letra
NADA = -1e9


@dataclass
class Palavra:
    texto: str
    ini: float = 0.0
    fim: float = 0.0


@dataclass
class Linha:
    texto: str
    t: float | None = None  # tempo da letra sincronizada, se houver
    palavras: list[Palavra] = field(default_factory=list)
    certeza: float = 0.0


class Ouvido:
    """O modelo acústico (Omnilingual ASR CTC, 1.600 línguas, letras com acento)."""

    def __init__(self, pasta: Path, provedores: list[str]):
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.log_severity_level = 3
        self.s = ort.InferenceSession(str(pasta / "model.int8.onnx"), o, providers=provedores)
        self.vocab: dict[str, int] = {}
        for linha in (pasta / "tokens.txt").read_text(encoding="utf8").split("\n"):
            if linha:
                simbolo, _, n = linha.rpartition(" ")
                self.vocab[simbolo] = int(n)
        self.letras = {k for k in self.vocab if len(k) == 1}

    def rascunho(self, voz: np.ndarray) -> str:
        """O que o modelo entende sem ajuda, letra por letra: serve para saber a língua."""
        nomes = {n: k for k, n in self.vocab.items()}
        partes = []
        n = len(voz)
        for a in {int(n * 0.25), int(n * 0.5), int(n * 0.7)}:
            x = voz[a : a + 15 * TAXA]
            if len(x) < TAXA or np.abs(x).max() < 1e-3:
                continue
            x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)
            ids = self.s.run(None, {"x": x[None].astype(np.float32)})[0][0].argmax(-1)
            ids = ids[np.insert(np.diff(ids) != 0, 0, True)]
            partes.append("".join(nomes[i] for i in ids if i > 3))
        return " ".join(partes)

    def ouvir(
        self, voz: np.ndarray, ids: list[int], progresso: Callable[[float], None] = lambda _: None
    ) -> tuple[np.ndarray, np.ndarray]:
        """(log-prob das colunas pedidas, melhor log-prob entre todas as letras) por quadro."""
        total = max(1, len(voz) // QUADRO)
        mapa = np.full((total, len(ids)), -12.0, np.float32)
        mapa[:, 0] = 0.0  # silêncio
        melhor = np.full(total, -12.0, np.float32)
        passo, ctx = 1000, 100
        for a in range(0, total, passo):
            b = min(total, a + passo)
            i, f = max(0, a - ctx), min(total, b + ctx)
            x = voz[i * QUADRO : f * QUADRO + 80]
            if len(x) >= 1600 and np.abs(x).max() > 1e-3:
                x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)
                y = self.s.run(None, {"x": x[None].astype(np.float32)})[0][0]
                y = y - y.max(-1, keepdims=True)
                y = y - np.log(np.exp(y).sum(-1, keepdims=True))
                y = y[a - i : b - i]
                mapa[a : a + len(y)] = y[:, ids]
                melhor[a : a + len(y)] = np.delete(y, ids[0], axis=1).max(1)
            progresso(b / total)
        return mapa, melhor


def _viterbi(mapa: np.ndarray, estados: np.ndarray, pula: np.ndarray, cerca=None) -> np.ndarray:
    """Caminho ótimo. estados[s] = coluna do mapa; pula[s] = pode vir direto de s-2."""
    T, S = len(mapa), len(estados)
    volta = np.zeros((T, S), np.uint8)
    p = np.full(S, NADA, np.float32)
    p[:2] = mapa[0, estados[:2]]
    pode = pula.copy()
    pode[:2] = False
    for t in range(1, T):
        um = np.concatenate(([NADA], p[:-1]))
        dois = np.where(pode, np.concatenate(([NADA, NADA], p[:-2])), NADA)
        q = p
        v = np.zeros(S, np.uint8)
        m = um > q
        q = np.where(m, um, q)
        v[m] = 1
        m = dois > q
        q = np.where(m, dois, q)
        v[m] = 2
        p = (q + mapa[t, estados]).astype(np.float32)
        if cerca is not None:
            p[(t < cerca[0]) | (t > cerca[1])] = NADA
        volta[t] = v
    s = S - 1 if p[S - 1] >= p[S - 2] else S - 2
    cam = np.empty(T, np.int32)
    for t in range(T - 1, -1, -1):
        cam[t] = s
        s -= int(volta[t, s])
    return cam


def alinhar(
    ouvido: Ouvido,
    voz: np.ndarray,
    linhas: list[Linha],
    lingua: str = "pt",
    progresso: Callable[[float], None] = lambda _: None,
) -> tuple[list[Linha], float]:
    """Preenche os tempos das palavras. Devolve as linhas e a certeza geral (0 a 1)."""
    colunas: dict[str, int] = {}
    alvo: list[tuple[int, int, str]] = []  # (linha, palavra, letra)
    for i, l in enumerate(linhas):
        l.palavras = [Palavra(p) for p in l.texto.split()]
        for j, p in enumerate(l.palavras):
            alvo += [(i, j, c) for c in cantado(p.texto, ouvido.letras, lingua)]
    if not alvo:
        return linhas, 0.0
    for _, _, c in alvo:
        colunas.setdefault(c, len(colunas) + 1)
    ids = [ouvido.vocab["<s>"]] + [ouvido.vocab[c] for c in colunas]
    mapa, melhor = ouvido.ouvir(voz, ids, progresso)
    T = len(mapa)
    # Coluna extra: o curinga custa pouco onde alguém canta e nada onde há silêncio.
    curinga = np.maximum(mapa[:, 0], CURINGA)
    mapa = np.concatenate([mapa, curinga[:, None]], 1)
    c_cur = mapa.shape[1] - 1

    estados, pula, dono = [c_cur], [False], [-1]
    for k, (i, j, c) in enumerate(alvo):
        ant = alvo[k - 1] if k else None
        estados.append(colunas[c])
        # pode pular o silêncio anterior, menos entre letras iguais (o CTC as juntaria)
        pula.append(bool(ant and ant[2] != c))
        dono.append(k)
        fim_linha = k + 1 == len(alvo) or alvo[k + 1][0] != i
        estados.append(c_cur if fim_linha else 0)
        pula.append(False)
        dono.append(-1)
    est, pul = np.array(estados), np.array(pula)
    if len(alvo) * 1.1 > T:
        return linhas, 0.0

    def rodar(cerca=None):
        cam = _viterbi(mapa, est, pul, cerca)
        ini = np.full(len(alvo), -1)
        fim = np.full(len(alvo), -1)
        d = np.array(dono)[cam]
        for t in np.flatnonzero(d >= 0):
            k = d[t]
            if ini[k] < 0:
                ini[k] = t
            fim[k] = t
        return ini, fim

    def certezas(ini, fim):
        """Por linha: quão perto a letra escrita ficou do melhor que o modelo ouviu."""
        s = np.zeros(len(linhas))
        n = np.zeros(len(linhas))
        for k, (i, _, _) in enumerate(alvo):
            if ini[k] >= 0:
                q = slice(ini[k], fim[k] + 1)
                falta = (np.maximum(melhor[q], mapa[q, 0]) - mapa[q, est[1 + 2 * k]]).min()
                s[i] += np.exp(-max(0.0, float(falta)) / 2)
            n[i] += 1
        return np.where(n > 0, s / np.maximum(n, 1), 1.0)

    ini, fim = rodar()
    cert = certezas(ini, fim)
    com_t = [i for i, l in enumerate(linhas) if l.t is not None and l.palavras]
    primeira = {}
    for k, (i, _, _) in enumerate(alvo):
        primeira.setdefault(i, k)
    com_t = [i for i in com_t if i in primeira]
    if len(com_t) >= 4:
        dif = np.array([ini[primeira[i]] * Q_S - linhas[i].t for i in com_t])
        bons = cert[com_t] > 0.5
        if bons.sum() >= 3:
            desl = float(np.median(dif[bons]))
            perto = np.abs(dif - desl) < 1.0
            # A maioria concorda com um deslocamento único: usa os tempos como cerca.
            if 0.5 <= perto.mean() < 1.0:
                a = np.zeros(len(est))
                b = np.full(len(est), T, float)
                ts = {i: (linhas[i].t + desl) / Q_S for i in com_t}
                ordem = sorted(ts)
                prox = {i: ts[ordem[n + 1]] if n + 1 < len(ordem) else T for n, i in enumerate(ordem)}
                for k, (i, _, _) in enumerate(alvo):
                    if i in ts:
                        a[1 + 2 * k] = ts[i] - 1.2 / Q_S
                        b[1 + 2 * k] = max(prox[i], ts[i] + 2 / Q_S) + 0.8 / Q_S
                i2, f2 = rodar((a, b))
                c2 = certezas(i2, f2)
                if (i2 >= 0).all() and c2.mean() > cert.mean() - 0.1:
                    ini, fim, cert = i2, f2, c2

    _tempos(linhas, alvo, ini, fim, voz, cert)
    pesos = np.array([max(1, len(l.palavras)) for l in linhas])
    return linhas, float((cert * pesos).sum() / pesos.sum())


def _tempos(linhas, alvo, ini, fim, voz, cert) -> None:
    n = len(voz) // QUADRO
    rms = np.sqrt((voz[: n * QUADRO].reshape(n, QUADRO) ** 2).mean(1) + 1e-12)
    limiar = max(1e-4, float(np.percentile(rms, 95)) * 0.06)
    marcas: dict[tuple[int, int], list[int]] = {}
    for k, (i, j, _) in enumerate(alvo):
        if ini[k] >= 0:
            m = marcas.setdefault((i, j), [ini[k], fim[k]])
            m[1] = fim[k]
    chaves = sorted(marcas)
    for x, ch in enumerate(chaves):
        a, b = marcas[ch]
        limite = marcas[chaves[x + 1]][0] if x + 1 < len(chaves) else n
        # O CTC marca só o começo do som: a palavra dura enquanto houver voz.
        f = b + 1
        while f < min(limite, b + 200) and rms[min(f, n - 1)] > limiar:
            f += 1
        w = linhas[ch[0]].palavras[ch[1]]
        w.ini, w.fim = a * Q_S, min(f, limite) * Q_S
    for i, l in enumerate(linhas):
        l.certeza = round(float(cert[i]), 3)
        ant = None
        for j, w in enumerate(l.palavras):  # sinais soltos ("-", "♪") herdam o tempo do vizinho
            if (i, j) not in marcas:
                w.ini = w.fim = ant.fim if ant else -1.0
            ant = w
        seg = None
        for w in reversed(l.palavras):
            if w.ini < 0:
                w.ini = w.fim = seg.ini if seg else 0.0
            seg = w


def requebrar(linhas: list[dict], maximo: int = 9) -> list[dict]:
    """Letra escrita de ouvido: as linhas passam a quebrar onde o cantor respira."""
    ps = [(p, l["certeza"]) for l in linhas for p in l["palavras"]]
    grupos: list[list] = []
    for k, (p, c) in enumerate(ps):
        pausa = p[1] - ps[k - 1][0][2] if k else 9
        if not grupos or pausa > 0.6 or len(grupos[-1]) >= maximo or (pausa > 0.25 and len(grupos[-1]) >= 5):
            grupos.append([])
        grupos[-1].append((p, c))
    saida = []
    for g in grupos:
        w = [p for p, _ in g]
        w[0] = [w[0][0][:1].upper() + w[0][0][1:], *w[0][1:]]
        w[-1] = [w[-1][0].rstrip(".,;"), *w[-1][1:]]
        saida.append({"ini": w[0][1], "fim": w[-1][2], "certeza": round(sum(c for _, c in g) / len(g), 3), "palavras": w})
    return saida
