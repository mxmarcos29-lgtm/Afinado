"""Separação pelo MVSep (mvsep.com), opcional. A música sai de casa: só é usado se o dono ligar.

A API deles: https://mvsep.com/en/full_api. A chave vai no corpo do pedido, nunca em endereço nem em registro.
"""

from __future__ import annotations

import io
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
import numpy as np
import soundfile as sf

log = logging.getLogger("cantoria-pc")
BASE = "https://mvsep.com/api"
FLAC16 = "2"  # o de 24 bits é só para quem paga, e a música vira OGG depois: não faria diferença


@dataclass(frozen=True)
class Modelo:
    nome: str
    tipo: str
    opcoes: dict[str, str]


# Qualidade publicada pelo MVSep, em dB, para voz e instrumental. Na mesma régua, os do PC têm 9,6 e 9,45.
MODELOS = {
    "sub": Modelo("Sub Roformer (12,2 dB)", "146", {"add_opt1": "189"}),
    "bs": Modelo("BS Roformer 2025.07 (11,9 dB)", "40", {"add_opt1": "81", "add_opt2": "2"}),
    "conjunto": Modelo("Ensemble (12,5 dB, só com créditos)", "26", {"add_opt1": "0", "add_opt2": "10"}),
}


class Falha(Exception):
    pass


def motivo(d: dict, senao: str) -> str:
    """O que o MVSep explicou. Conforme a recusa, vem em data.message, em errors ou em message."""
    dados, erros = d.get("data"), d.get("errors")
    if isinstance(erros, dict):
        erros = [x for v in erros.values() for x in (v if isinstance(v, list) else [v])]
    ditos = [dados.get("message") if isinstance(dados, dict) else dados,
             "; ".join(map(str, erros)) if isinstance(erros, list) else erros, d.get("message")]
    return next((str(x) for x in ditos if x), senao)[:300]


class MVSep:
    def __init__(self, chave: str, modelo: str = "sub", base: str = BASE, espera: float = 5, prazo: float = 1200):
        self.chave, self.modelo, self.base, self.espera, self.prazo = chave, MODELOS[modelo], base, espera, prazo
        self.http = httpx.Client(timeout=httpx.Timeout(60, write=600, read=300), follow_redirects=False,
                                 headers={"User-Agent": "Cantoria", "Accept": "application/json"})
        self.tempos: dict[str, float] = {}

    def _json(self, metodo: str, caminho: str, **k) -> dict:
        for tentativa in range(5):
            try:
                r = self.http.request(metodo, f"{self.base}/{caminho}", **k)
            except httpx.TransportError as e:
                # Reenviar uma criação poderia gastar crédito duas vezes; consulta pode repetir.
                if metodo == "POST" or tentativa == 4:
                    raise Falha(f"sem contato ({type(e).__name__})") from None
                time.sleep(self.espera)
                continue
            if r.status_code == 429 or (r.status_code >= 500 and metodo == "GET"):
                s = r.headers.get("retry-after", "")
                time.sleep(min(60.0, float(s) if s.isdigit() else self.espera * 2))
                continue
            try:
                d = r.json()
            except ValueError:
                raise Falha(f"resposta inesperada (HTTP {r.status_code})") from None
            if r.status_code == 401:
                raise Falha("a chave não foi aceita. Pegue a atual em mvsep.com/user-api e cole em Ajustes")
            if not isinstance(d, dict):
                raise Falha(f"resposta inesperada (HTTP {r.status_code})")
            if not isinstance(d.get("data"), dict):
                d = {**d, "errors": d.get("errors") or d.get("data"), "data": {}}
            if r.status_code >= 400:
                d["success"] = False
                d["message"] = d.get("message") or f"o pedido foi recusado, sem explicação (HTTP {r.status_code})"
            return d
        raise Falha("o serviço está recusando pedidos agora")

    def _do_mvsep(self, url: str) -> bool:
        """O arquivo tem de vir deles: nada de seguir um endereço qualquer da resposta."""
        u, b = urlsplit(url), urlsplit(self.base)
        casa = b.hostname or ""
        return u.scheme == b.scheme and (u.hostname == casa or (u.hostname or "").endswith("." + casa))

    def _baixar(self, url: str) -> bytes:
        for _ in range(4):
            if not self._do_mvsep(url):
                raise Falha("o resultado veio de um endereço desconhecido")
            r = self.http.get(url)
            if r.is_redirect:
                url = str(r.next_request.url)
                continue
            if r.status_code != 200:
                raise Falha(f"o resultado não baixou (HTTP {r.status_code})")
            return r.content
        raise Falha("o resultado não baixou")

    def __call__(self, som: np.ndarray, avisar: Callable[[str, float], None] = lambda _e, _x: None
                 ) -> tuple[np.ndarray, np.ndarray]:
        """som [2, n] em 44,1 kHz -> (voz, instrumental), que somados dão o original."""
        t0 = time.monotonic()
        avisar("Enviando ao MVSep", 0.05)
        pico = max(1.0, float(np.abs(som).max()))
        f = io.BytesIO()
        sf.write(f, (som / pico).T, 44100, format="FLAC", subtype="PCM_16")
        # Nome neutro: o título da música não vai junto.
        d = self._json("POST", "separation/create", files={"audiofile": ("audio.flac", f.getvalue(), "audio/flac")}, data={
            "api_token": self.chave, "sep_type": self.modelo.tipo, "output_format": FLAC16, "is_demo": "0", **self.modelo.opcoes})
        dados = d.get("data") or {}
        if not d.get("success") or not dados.get("hash"):
            raise Falha(motivo(d, "o pedido foi recusado, sem explicação"))
        hash_ = dados["hash"]
        t1 = time.monotonic()
        comecou, terminou = None, False
        try:
            while True:
                r = self._json("GET", "separation/get", params={"hash": hash_})
                e, dados = r.get("status"), r.get("data") or {}
                if e == "done":
                    terminou = True
                    break
                if e in ("failed", "error", "not_found"):
                    terminou = True
                    raise Falha(motivo(r, "a separação falhou lá"))
                if e != "waiting" and comecou is None:
                    comecou = time.monotonic()
                n = dados.get("current_order")
                avisar(f"Na fila do MVSep ({n})" if e == "waiting" and n else "Separando no MVSep", 0.3 if comecou is None else 0.5)
                if time.monotonic() - t1 > self.prazo:
                    raise Falha("demorou demais")
                time.sleep(self.espera)
            t2 = time.monotonic()
            avisar("Baixando do MVSep", 0.8)
            voz = self._voz(dados.get("files") or [], som.shape[1]) * pico
        finally:
            self._apagar(hash_, terminou)
        prod = float((voz * voz).sum())
        # Voz e instrumental não se parecem; se a voz veio deslocada ou é outra faixa, esta conta sai longe de 1.
        if prod > 1e-4 * float((som * som).sum()) and not 0.6 < float((voz * som).sum()) / prod < 1.4:
            raise Falha("a voz recebida não encaixa na música")
        self.tempos = {"envio": t1 - t0, "fila": (comecou or t2) - t1, "separação": t2 - (comecou or t2), "volta": time.monotonic() - t2}
        return voz, som - voz

    def _voz(self, arquivos: list[dict], n: int) -> np.ndarray:
        for a in arquivos:
            rotulo = " ".join(str(v) for k, v in a.items() if k != "url").lower() or str(a.get("url", "")).lower()
            if "vocal" in rotulo and "instr" not in rotulo:
                x, taxa = sf.read(io.BytesIO(self._baixar(str(a["url"]))), dtype="float32", always_2d=True)
                if taxa != 44100 or abs(len(x) - n) > 4410:
                    raise Falha("a voz recebida tem outra duração")
                x = np.repeat(x, 2, 1) if x.shape[1] == 1 else x[:, :2]
                return np.pad(x, ((0, max(0, n - len(x))), (0, 0)))[:n].T
        raise Falha("a voz não veio no resultado")

    def _apagar(self, hash_: str, terminou: bool) -> None:
        """Não deixa a música guardada lá (eles apagariam sozinhos só depois de 3 dias)."""
        try:
            for acao in ([] if terminou else ["cancel"]) + ["delete"]:
                r = self._json("POST", f"separation/{acao}", data={"api_token": self.chave, "hash": hash_})
            if not r.get("success"):
                log.warning("O MVSep não confirmou que apagou a música. Eles apagam sozinhos em 3 dias.")
        except Falha as e:
            log.warning("Não consegui apagar a música do MVSep (%s). Eles apagam sozinhos em 3 dias.", e)
