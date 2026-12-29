"""Troca o programa pela versão que veio com o NAS. Se a nova não abrir, volta a anterior.

Baixa do próprio NAS, confere cada arquivo, guarda os atuais em .atualizacao/anterior e só então troca.
A configuração, o histórico e os modelos não são tocados.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

CASA = Path(__file__).parents[1]
SEGURO = re.compile(r"^(cantoria_pc/)?[A-Za-z0-9][\w-]*\.(py|txt|bat)$|^cantoria_pc/__(init|main)__\.py$")
ESCONDIDO = 0x08000000 if sys.platform == "win32" else 0


def _estado(casa: Path) -> dict:
    try:
        return json.loads((casa / ".atualizacao/estado.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def so_palco(casa: Path = CASA) -> bool:
    """O notebook da festa não tem as peças de preparar músicas."""
    try:
        return bool(json.loads((casa / "config.json").read_text(encoding="utf-8-sig")).get("so_palco"))
    except (OSError, ValueError, AttributeError):
        return False


def _anotar(casa: Path, **k) -> None:
    (casa / ".atualizacao").mkdir(exist_ok=True)
    (casa / ".atualizacao/estado.json").write_text(json.dumps(k), encoding="utf8")


def _trocar(de: Path, para: Path) -> None:
    """O antivírus do Windows pode segurar o arquivo por um instante."""
    for i in range(12):
        try:
            de.replace(para)
            return
        except PermissionError:
            if i == 11:
                raise
            time.sleep(0.25)


def selo(lista: dict) -> str:
    return hashlib.sha256(json.dumps(lista, sort_keys=True).encode()).hexdigest()


def mudaram(lista: dict[str, str], casa: Path = CASA) -> list[str]:
    """Arquivos diferentes dos do NAS. Vazio também quando essa versão já falhou aqui."""
    if "cantoria_pc/janela.py" not in lista or not all(SEGURO.match(n) for n in lista) or _estado(casa).get("ruim") == selo(lista):
        return []

    def meu(n: str) -> str:
        f = casa / n
        return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else ""

    return [n for n, h in lista.items() if meu(n) != h]


def instalar(zip_: bytes, lista: dict[str, str], casa: Path = CASA) -> None:
    novos, novo, velho = mudaram(lista, casa), casa / ".atualizacao/novo", casa / ".atualizacao/anterior"
    for p in (novo, velho):
        shutil.rmtree(p, ignore_errors=True)
        (p / "cantoria_pc").mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(zip_)) as z:
        for n in novos:
            b = z.read(n)
            if hashlib.sha256(b).hexdigest() != lista[n]:
                raise RuntimeError(f"{n} chegou diferente do esperado")
            if n.endswith(".py"):
                compile(b, n, "exec")
            (novo / n).write_bytes(b)
    uv = casa / "uv/uv.exe"
    pecas = "requirements-palco.txt" if so_palco(casa) else "requirements.txt"
    if pecas in novos and uv.is_file():
        subprocess.run([str(uv), "pip", "install", "-q", "--python", sys.executable, "-r", str(novo / pecas)],
                       check=True, creationflags=ESCONDIDO, timeout=1800)
    criados = [n for n in novos if not (casa / n).is_file()]
    for n in novos:
        if n not in criados:
            (velho / n).write_bytes((casa / n).read_bytes())
    _anotar(casa, fase="trocando", criados=criados, selo=selo(lista))
    for n in novos:
        _trocar(novo / n, casa / n)
    _anotar(casa, fase="testando", criados=criados, selo=selo(lista))


def voltar(casa: Path = CASA) -> None:
    e, velho = _estado(casa), casa / ".atualizacao/anterior"
    for f in velho.rglob("*"):
        if f.is_file():
            (casa / f.relative_to(velho)).write_bytes(f.read_bytes())
    for n in e.get("criados", []):
        if SEGURO.match(n):
            (casa / n).unlink(missing_ok=True)
    _anotar(casa, fase="ok", ruim=e.get("selo", ""))


def confirmar(casa: Path = CASA) -> None:
    """A versão nova abriu."""
    if _estado(casa).get("fase") == "testando":
        _anotar(casa, fase="ok")


def reabrir(args: list[str], casa: Path = CASA, prazo: float = 60) -> None:
    """Abre a versão nova e espera ela confirmar."""
    cmd = [sys.executable, "-m", "cantoria_pc.janela", "--espera", *args]
    filho = subprocess.Popen(cmd, cwd=casa)
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if _estado(casa).get("fase") == "ok":
            return
        if filho.poll() is not None:
            voltar(casa)
            subprocess.Popen(cmd, cwd=casa)
            return
        time.sleep(0.3)
