"""De um arquivo de áudio para voz, instrumental, letra sincronizada e melodia."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
import soxr

from . import afinar, alinhar, modelos, mvsep, separar, transcrever
from .texto import detectar_lingua

log = logging.getLogger("cantoria-pc")
CPU = ["CPUExecutionProvider"]
Avisar = Callable[[str, float], None]


def placas() -> list[str]:
    import onnxruntime as ort

    if "CUDAExecutionProvider" in ort.get_available_providers() and hasattr(ort, "preload_dlls"):
        ort.preload_dlls()  # usa o CUDA que veio pelo pip, sem precisar instalar o da NVIDIA
    tem = ort.get_available_providers()
    return [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider") if p in tem]


class Oficina:
    """Guarda os modelos carregados entre uma música e outra."""

    def __init__(self, pasta: Path, usar_gpu: bool = True,
                 fora: mvsep.MVSep | None = None, rapido: bool = False):
        self.pasta, self.gpu = pasta, placas() if usar_gpu else []
        self.fora, self.rapido = fora, rapido
        self.onde = ""  # quem separou a última música: "MVSep" ou "PC"
        self.recusa = False  # o MVSep estava ligado, mas não atendeu
        self._sep: separar.Separador | separar.Roformer | None = None
        self._ouvido: alinhar.Ouvido | None = None
        self._f0 = None

    @property
    def aparelho(self) -> str:
        return {"CUDA": "NVIDIA (CUDA)", "Dml": "placa de vídeo (DirectML)", "CoreML": "Apple (CoreML)"}.get(
            self.gpu[0].removesuffix("ExecutionProvider"), self.gpu[0]) if self.gpu else "processador"

    def separador(self, som: np.ndarray) -> separar.Separador | separar.Roformer:
        if self._sep is None:
            f = modelos.garantir(self.pasta, modelos.RAPIDO if self.rapido else modelos.MELHOR, log.info)
            self._sep = separar.carregar(f, self.gpu + CPU, 4 if self.gpu else 1)
            if self.gpu and not self.rapido:
                # Há placas que fazem esta conta errado sem avisar: um trecho tem de sair igual ao do processador.
                db = self._sep.parecido(separar.carregar(f, CPU), som)
                if db < 30:
                    raise RuntimeError(f"ela não deu o mesmo resultado que o processador, {db:.0f} dB")
                log.info("A placa de vídeo passou na conferência (%.0f dB).", db)
        return self._sep

    def separar(self, som: np.ndarray, avisar: Avisar) -> tuple[np.ndarray, np.ndarray]:
        self.onde, self.recusa = "PC", False
        if self.fora:
            try:
                pronto = self.fora(som, avisar)
                self.onde = "MVSep"
                return pronto
            except mvsep.Falha as e:
                self.recusa = True
                log.warning("O MVSep não atendeu: %s. Separando neste PC.", e)
        for tentativa in range(2):
            try:
                voz, _ = self.separador(som)(som, lambda x: avisar("Separando a voz", x))
                if not np.isfinite(voz).all():
                    raise RuntimeError("a placa de vídeo devolveu valores inválidos")
                return voz, som - voz
            except Exception as e:
                if not self.gpu or tentativa:
                    raise
                log.warning("A placa de vídeo falhou (%s). Continuando no processador.", e)
                self.gpu, self._sep = [], None
        raise AssertionError

    def sincronizar(self, voz16: np.ndarray, letra: dict | None, avisar: Avisar) -> tuple[dict | None, str]:
        """Letra com tempo por palavra. Sem letra, ou com a letra errada, escreve de ouvido."""
        if self._ouvido is None:
            self._ouvido = alinhar.Ouvido(modelos.garantir(self.pasta, "ouvido", log.info), CPU)

        def encaixar(linhas: list[dict], fonte: str) -> tuple[dict | None, str]:
            ls = [alinhar.Linha(l["texto"], l["t"]) for l in linhas if l["texto"].strip()]
            lingua = detectar_lingua("\n".join(l.texto for l in ls))
            ls, certeza = alinhar.alinhar(
                self._ouvido, voz16, ls, lingua, lambda x: avisar("Sincronizando a letra", x))
            saida = [
                {"ini": round(l.palavras[0].ini, 3), "fim": round(l.palavras[-1].fim, 3), "certeza": l.certeza,
                 "palavras": [[p.texto, round(p.ini, 3), round(p.fim, 3)] for p in l.palavras]}
                for l in ls if l.palavras and l.palavras[-1].fim > 0
            ]
            if not saida:
                return None, lingua
            return {"fonte": fonte, "estimada": False, "certeza": round(certeza, 3), "linhas": saida}, lingua

        pronta, lingua = (None, "pt")
        if letra and letra["linhas"]:
            pronta, lingua = encaixar(letra["linhas"], letra["fonte"])
            if pronta and (pronta["certeza"] >= 0.45 or letra["fonte"] == "Colada"):
                return pronta, lingua
        avisar("Escrevendo a letra de ouvido", 0.0)
        ouvidas = transcrever.transcrever(modelos.garantir(self.pasta, "transcritor", log.info), voz16,
                                         detectar_lingua(self._ouvido.rascunho(voz16)))
        if sum(len(l["texto"].split()) for l in ouvidas) < 8:
            return pronta, lingua  # quase não há canto
        if pronta:
            a = {p.lower().strip(".,!?") for l in ouvidas for p in l["texto"].split()}
            b = {p[0].lower().strip(".,!?") for l in pronta["linhas"] for p in l["palavras"]}
            if len(a & b) / max(1, min(len(a), len(b))) >= 0.4:
                return pronta, lingua  # a letra é essa mesma; o canto é que é difícil
        nova, lingua = encaixar(ouvidas, "Escrita de ouvido")
        if nova:
            nova["linhas"] = alinhar.requebrar(nova["linhas"])
        return nova, lingua

    def melodia(self, voz16: np.ndarray, letra: dict | None, avisar: Avisar) -> dict:
        import onnxruntime as ort

        avisar("Desenhando a melodia", 0.0)
        if self._f0 is None:
            f = modelos.garantir(self.pasta, "melodia", log.info) / "model.onnx"
            self._f0 = ort.InferenceSession(str(f), providers=CPU)
        midi, _ = afinar.melodia(self._f0, voz16)
        ps = ([(p[1], p[2]) for l in letra["linhas"] for p in l["palavras"] if p[2] > p[1]]
              if letra else [(0.0, len(voz16) / 16000)])
        return {"notas": afinar.notas(midi, ps)}

    def completa(self, som: np.ndarray, letra: dict | None, avisar: Avisar) -> tuple[np.ndarray, np.ndarray, dict]:
        """som [2, n] em 44,1 kHz."""
        voz, inst = self.separar(som, lambda e, x: avisar(e, 0.7 * x))
        return voz, inst, self.so_letra(voz, letra, lambda e, x: avisar(e, 0.7 + 0.3 * x))

    def so_letra(self, voz: np.ndarray, letra: dict | None, avisar: Avisar) -> dict:
        v = soxr.resample(voz.mean(0), 44100, 16000).astype(np.float32)
        pronta, lingua = self.sincronizar(v, letra, lambda e, x: avisar(e, 0.8 * x))
        notas = self.melodia(v, pronta, lambda e, _: avisar(e, 0.85))
        return {"letra": pronta, "lingua": lingua, "notas": notas}
