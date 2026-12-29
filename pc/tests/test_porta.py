import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from cantoria_pc.porta import Porta


class Nas(BaseHTTPRequestHandler):
    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["content-length"]))
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("X-Host", self.headers["host"])
        self.end_headers()
        self.wfile.write(corpo[::-1])

    def log_message(self, *a): ...


@pytest.fixture
def nas():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Nas)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def test_passa_tudo_e_so_neste_pc(nas):
    p = Porta(lambda: nas, 18450)
    aqui = p.endereco()
    assert aqui.startswith("http://127.0.0.1:1845")
    grande = bytes(range(256)) * 20000
    with httpx.Client(base_url=aqui, trust_env=False) as c:
        for _ in range(3):
            r = c.post("/x", content=grande)
            assert r.content == grande[::-1] and r.headers["x-host"] == f"127.0.0.1:{p.porta}"
    outra = Porta(lambda: nas, 18450)  # porta ocupada: usa a seguinte
    outra.endereco()
    assert outra.porta > p.porta
    with socket.create_connection(("127.0.0.1", p.porta)):  # um navegador ainda ligado não segura a porta
        p.fechar()
        nova = Porta(lambda: nas, p.porta)
        assert nova.endereco() == aqui


def test_nas_fora_do_ar_e_https():
    livre = socket.create_server(("127.0.0.1", 0))
    morta = livre.getsockname()[1]
    livre.close()
    r = httpx.get(Porta(lambda: f"http://127.0.0.1:{morta}", 18460).endereco(), trust_env=False)
    assert r.status_code == 502 and "O NAS não respondeu" in r.text
    dela_mesma = Porta(lambda: f"http://127.0.0.1:{dela_mesma.porta}", 18480)
    dela_mesma._pronta.wait(3)
    assert httpx.get(dela_mesma.endereco(), trust_env=False).status_code == 502
    assert Porta(lambda: "https://karaoke.casa.com", 18470).endereco() == "https://karaoke.casa.com"
