"""O programa do PC, entregue pelo próprio NAS: já conectado e sempre na mesma versão do site."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from functools import lru_cache

from . import config


@lru_cache(1)
def _ler(_pasta: str) -> dict[str, bytes]:
    p = config.PC
    fs = [*p.glob("*.bat"), *p.glob("requirements*.txt"), *(p / "cantoria_pc").glob("*.py")] if (p / "cantoria_pc").is_dir() else []
    return {f.relative_to(p).as_posix(): f.read_bytes() for f in sorted(fs)}


def arquivos() -> dict[str, bytes]:
    return _ler(str(config.PC))


def lista() -> dict[str, str]:
    return {n: hashlib.sha256(b).hexdigest() for n, b in arquivos().items()}


def pacote(ligacao: dict | None = None) -> bytes:
    """Com ligacao, é o que a pessoa baixa em Ajustes; sem, é o que o programa usa para se atualizar."""
    pasta = "Cantoria/" if ligacao else ""
    s = io.BytesIO()
    with zipfile.ZipFile(s, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in arquivos().items():
            z.writestr(pasta + n, b)
        if ligacao:
            z.writestr(pasta + "config.json", json.dumps(ligacao, indent=2))
    return s.getvalue()
