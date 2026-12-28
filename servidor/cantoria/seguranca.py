"""Senha, sessões e freio contra tentativa e erro. O app fica aberto na internet."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I/L
DIAS_90 = 90 * 86400


def novo_codigo(n: int = 6) -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(n))


def embaralhar(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1)
    return f"{sal.hex()}${h.hex()}"


def confere(senha: str, guardada: str) -> bool:
    sal, h = guardada.split("$")
    x = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=2**14, r=8, p=1)
    return hmac.compare_digest(x.hex(), h)


def marca(ficha: str) -> str:
    """No banco fica só o resumo: quem copiar o arquivo não consegue entrar com ele."""
    return hashlib.sha256(ficha.encode()).hexdigest()


class Freio:
    """No máximo `limite` ocorrências por `janela` segundos, por chave."""

    def __init__(self, limite: int, janela: float):
        self.limite, self.janela = limite, janela
        self._v: dict[str, deque[float]] = defaultdict(deque)
        self._t = threading.Lock()

    def passou(self, chave: str, contar: bool = True) -> bool:
        agora = time.monotonic()
        with self._t:
            if len(self._v) > 5000:
                self._v = defaultdict(
                    deque, {k: d for k, d in self._v.items() if d and d[-1] > agora - self.janela}
                )
            d = self._v[chave]
            while d and d[0] < agora - self.janela:
                d.popleft()
            if len(d) >= self.limite:
                return False
            if contar:
                d.append(agora)
            return True

    def perdoar(self, chave: str) -> None:
        """Tira a última contagem: a tentativa estava certa. Contar antes e tirar depois não deixa brecha para rajadas."""
        with self._t:
            if self._v[chave]:
                self._v[chave].pop()
