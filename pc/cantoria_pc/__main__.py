"""Cantoria no PC pelo terminal (Linux e testes). No Windows, use a janela: Cantoria.bat."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from . import motor, mvsep


def configurar(arquivo: Path) -> None:
    c = motor.ler_config(arquivo)
    while not (c.get("servidor") and c.get("chave")):
        print("\nNo site da Cantoria, abra Ajustes e toque em Copiar dados de conexão.")
        if d := motor.entender(input("Cole aqui: ")):
            c["servidor"], c["chave"] = d
            motor.gravar_config(arquivo, c)


def configurar_mvsep(arquivo: Path) -> None:
    c = motor.ler_config(arquivo)
    print("\nO MVSep separa a voz nos computadores deles: a música é enviada pela internet para fora da sua casa.")
    print("A Cantoria manda sem o título e pede para apagar assim que recebe o resultado.")
    print("Em outubro de 2026 o MVSep sofreu uma invasão. Use uma senha que você não usa em outro lugar.")
    print("A chave fica em https://mvsep.com/user-api. Deixe em branco para voltar a separar só neste PC.\n")
    chave = input("Chave do MVSep: ").strip()
    if chave:
        nomes = list(mvsep.MODELOS)
        for i, n in enumerate(nomes, 1):
            print(f"  {i}. {mvsep.MODELOS[n].nome}")
        q = input("Modelo [1]: ").strip()
        c["mvsep"] = {"chave": chave, "modelo": nomes[int(q) - 1] if q in "123"[: len(nomes)] and q else nomes[0]}
        print("\nPronto. Se o MVSep falhar, a música é separada neste PC.")
    else:
        c.pop("mvsep", None)
        print("\nMVSep desligado.")
    motor.gravar_config(arquivo, c)


def principal() -> None:
    a = argparse.ArgumentParser(prog="cantoria-pc", description=__doc__.splitlines()[0])
    a.add_argument("--config", type=Path, default=motor.CASA / "config.json")
    a.add_argument("--modelos", type=Path, default=motor.CASA / "modelos")
    a.add_argument("--sem-gpu", action="store_true")
    a.add_argument("--uma", action="store_true", help="faz uma tarefa e sai (para testes)")
    a.add_argument("--mvsep", action="store_true", help="liga ou desliga a separação pelo MVSep e sai")
    v = a.parse_args()
    if v.mvsep:
        return configurar_mvsep(v.config)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    configurar(v.config)
    m = motor.Motor(v.config, v.modelos, v.sem_gpu)
    m.rodar(v.uma)
    if m.situacao == "recusada":
        print(f"Apague {v.config} e rode de novo.")
        sys.exit(2)


if __name__ == "__main__":
    try:
        principal()
    except KeyboardInterrupt:
        print("\nAté a próxima.")
        os._exit(0)
