import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent))
os.environ |= {
    "CANTORIA_DADOS": tempfile.mkdtemp(prefix="cantoria-"), "CANTORIA_SENHA": "senha-de-teste",
    "CANTORIA_CHAVE_PC": "chave-do-pc-de-teste", "CANTORIA_YTDLP": f"{sys.executable} {AQUI / 'falso_ytdlp.py'}",
}
LRC = "[00:01.00]Lua cheia no portão\n[00:02.50]Meu coração não dorme\n[00:04.00]"


class Lrclib(BaseHTTPRequestHandler):
    def do_GET(self):
        q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        achou = "lua" in " ".join(q.values()).lower()
        x = json.dumps([{"id": 1, "trackName": "Lua Cheia", "artistName": "Banda Maré", "duration": 5,
                         "syncedLyrics": LRC, "plainLyrics": "x"}] if achou else []).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(x)))
        self.end_headers()
        self.wfile.write(x)

    def log_message(self, *_):
        pass


_s = HTTPServer(("127.0.0.1", 0), Lrclib)
threading.Thread(target=_s.serve_forever, daemon=True).start()
os.environ["CANTORIA_LRCLIB"] = f"http://127.0.0.1:{_s.server_port}"
os.environ["NO_PROXY"] = "127.0.0.1,localhost"

from fastapi.testclient import TestClient  # noqa: E402

from cantoria import config  # noqa: E402
from cantoria.app import criar_app  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DADOS", tmp_path)
    monkeypatch.setattr(config, "MUSICAS", tmp_path / "musicas")
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<html>oi")
    monkeypatch.setattr(config, "WEB", web)
    monkeypatch.setattr(config, "ESPACO_MIN", 0)
    a = criar_app()
    with TestClient(a) as c:
        a.c = c
        yield a


@pytest.fixture
def novo(app):
    return lambda: TestClient(app)


@pytest.fixture
def adm(app, novo):
    c = novo()
    assert c.post("/api/admin/entrar", json={"senha": "senha-de-teste"}).status_code == 200
    return c


@pytest.fixture
def evento(adm):
    id = adm.post("/api/eventos", json={"nome": "Festa", "data": "2027-01-16"}).json()["id"]
    return adm.get(f"/api/eventos/{id}/estado").json()["evento"]


@pytest.fixture
def convidado(novo, evento):
    def f(nome):
        c = novo()
        assert c.post(f"/api/convite/{evento['codigo']}", json={"nome": nome}).status_code == 200
        return c
    return f


def esperar(f, prazo=20):
    fim = time.time() + prazo
    while time.time() < fim:
        if x := f():
            return x
        time.sleep(0.05)
    raise AssertionError("demorou demais")
