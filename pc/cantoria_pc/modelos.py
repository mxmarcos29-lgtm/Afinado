"""Baixa e confere os modelos na primeira vez. Tudo com conferência SHA-256."""

from __future__ import annotations

import hashlib
import shutil
import tarfile
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_UVR = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"
_SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
_ROF = "https://huggingface.co/phuongnse/mel-roformer-kim-onnx/resolve/9151f81ee8e4f7dd96598dbeeb1b186b939911be/"
_SWIFT = "https://raw.githubusercontent.com/lars76/swift-f0/9495fd31a532c28aa799fb24b93df77dd8bd7d31/swift_f0/model.onnx"


@dataclass(frozen=True)
class Modelo:
    url: str
    mb: int
    confere: dict[str, str]  # arquivo -> sha256


MELHOR, RAPIDO = "mel-roformer.fp16.onnx", "Kim_Vocal_2.onnx"  # os dois que separam a voz: só o escolhido é baixado
MODELOS = {
    MELHOR: Modelo(_ROF + MELHOR, 464, {MELHOR: "adcbbb826f12453fbb86652b503242d565a9c81cdef1bca2fe0e54752eba91ef"}),
    "Kim_Vocal_2.onnx": Modelo(_UVR + "Kim_Vocal_2.onnx", 67, {"Kim_Vocal_2.onnx": "ce74ef3b6a6024ce44211a07be9cf8bc6d87728cc852a68ab34eb8e58cde9c8b"}),
    "ouvido": Modelo(
        _SHERPA + "sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12.tar.bz2", 293,
        {"model.int8.onnx": "e7c4e54ee4c4c47829cc6667d5d00ed8ea7bef1dcfeef0fce766f77752a2726c", "tokens.txt": "a7a044c52cb29cbe8b0dc1953e92cefd4ca16b0ed968177b6beab21f9a7d0b31"}),
    "transcritor": Modelo(
        _SHERPA + "sherpa-onnx-whisper-turbo.tar.bz2", 564,
        {"turbo-encoder.int8.onnx": "b02dcdf54f348741e93fe732b67d933c8dcb6735655f710640143081db38878b",
         "turbo-decoder.int8.onnx": "20accd02388482eb3a46bd615631adfdc85e1eb2c7db9ea3f02a40ffe6b81547",
         "turbo-tokens.txt": "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126"}),
    "melodia": Modelo(_SWIFT, 1, {"model.onnx": "6385e8c2ebc3872e82c9ff5946228de44cd3be77a750ea53698b7dbfe94b0a22"}),
}


def precisos(rapido: bool) -> list[str]:
    return [n for n in MODELOS if n != (MELHOR if rapido else RAPIDO)]


def _sha(f: Path) -> str:
    with f.open("rb") as x:
        return hashlib.file_digest(x, "sha256").hexdigest()


def pronto(raiz: Path, nome: str) -> bool:
    pasta = raiz / nome.removesuffix(".onnx")
    return (pasta / ".pronto").is_file() and all((pasta / a).is_file() for a in MODELOS[nome].confere)


def garantir(raiz: Path, nome: str, avisar: Callable[[str], None] = print,
             andar: Callable[[float], None] = lambda _x: None) -> Path:
    """Pasta (ou arquivo, para os de separação) do modelo, baixando se faltar."""
    m, pasta = MODELOS[nome], raiz / nome.removesuffix(".onnx")
    fim = pasta / nome if nome.endswith(".onnx") else pasta
    if pronto(raiz, nome):
        return fim
    avisar(f"Baixando o modelo {nome} ({m.mb} MB)...")
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    tmp = pasta / "baixando"
    pedido = urllib.request.Request(m.url, headers={"User-Agent": "Cantoria"})
    with urllib.request.urlopen(pedido, timeout=60) as r, tmp.open("wb") as f:
        total, veio = int(r.headers.get("content-length") or m.mb * 1e6), 0
        while pedaco := r.read(1 << 18):
            f.write(pedaco)
            veio += len(pedaco)
            andar(min(1.0, veio / total))
    if m.url.endswith(".tar.bz2"):
        with tarfile.open(tmp) as t:
            for membro in t:  # só os arquivos esperados, sem confiar nos caminhos do pacote
                base = Path(membro.name).name
                if membro.isfile() and base in m.confere and not (pasta / base).exists():
                    with t.extractfile(membro) as o, (pasta / base).open("wb") as d:
                        shutil.copyfileobj(o, d, 1 << 20)
        tmp.unlink()
    else:
        tmp.replace(pasta / next(iter(m.confere)))
    for a, h in m.confere.items():
        if not (pasta / a).is_file() or _sha(pasta / a) != h:
            shutil.rmtree(pasta, ignore_errors=True)
            raise RuntimeError(f"O modelo {nome} veio corrompido ou mudou na origem ({a}).")
    (pasta / ".pronto").touch()
    return fim
