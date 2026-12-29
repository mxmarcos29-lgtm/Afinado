import hmac
import json
import socket
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import httpx
import pytest

from cantoria_pc import motor
from cantoria_pc.porta import Porta, pedido_para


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


class Publico(BaseHTTPRequestHandler):
    """O endereço público: https, com cookie seguro, devolvendo o que recebeu."""

    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path == "/caiu":
            self.close_connection = True
            return
        corpo = json.dumps({k.lower(): v for k, v in self.headers.items()} | {"caminho": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Set-Cookie", "cantoria=abc; HttpOnly; Path=/; SameSite=lax; Secure")
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["content-length"]))
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo[::-1])

    def log_message(self, *a): ...


@pytest.fixture
def publico(tmp_path, monkeypatch):
    chave, cert = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost", "-addext",
                    "subjectAltName=DNS:localhost", "-keyout", chave, "-out", cert], check=True, capture_output=True)
    s = ThreadingHTTPServer(("127.0.0.1", 0), Publico)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(cert, chave)
    s.socket = c.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(Porta, "certificados", str(cert))
    yield f"https://localhost:{s.server_port}"
    s.shutdown()


def test_leva_ao_endereco_publico_sem_sair_de_127(publico):
    p = Porta(lambda: publico, 18490, sempre=True)
    aqui = p.endereco()
    assert aqui.startswith("http://127.0.0.1:")
    with httpx.Client(base_url=aqui, trust_env=False) as c:
        for i in range(3):
            r = c.get(f"/x{i}", headers={"Origin": aqui})
            v = r.json()
            assert v["caminho"] == f"/x{i}" and v["host"] == publico[8:] and v["origin"] == publico and v["connection"] == "close"
            assert "secure" not in r.headers["set-cookie"].lower() and "HttpOnly" in r.headers["set-cookie"]
        # página de outro site: a origem segue como veio, e quem recusa é o NAS
        assert c.get("/", headers={"Origin": "https://outro.site"}).json()["origin"] == "https://outro.site"
        assert "O NAS não respondeu" in c.get("/caiu").text
        grande = bytes(range(256)) * 8000
        assert c.post("/x", content=grande).content == grande[::-1]


def test_tempo_real_pede_a_troca_como_veio():
    cab = b"GET /ws/1 HTTP/1.1\r\nHost: 127.0.0.1:8420\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nOrigin: http://127.0.0.1:8420\r\n\r\n"
    assert pedido_para(cab, urlsplit("https://nas.ts.net"), "http://127.0.0.1:8420") == \
        b"GET /ws/1 HTTP/1.1\r\nHost: nas.ts.net\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nOrigin: https://nas.ts.net\r\n\r\n"


class NasDeVerdade(BaseHTTPRequestHandler):
    chave = "chave-de-teste-1234"

    def responder(self, v):
        corpo = json.dumps(v).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        self.server.chaves.append(self.headers.get("authorization"))
        if self.path.startswith("/api/pc/prova?n="):
            return self.responder({"prova": hmac.new(self.chave.encode(), b"cantoria " + self.path.split("=")[1].encode(), "sha256").hexdigest()})
        self.responder({"rede": "", "publico": "https://nas.ts.net"})

    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        self.server.chaves.append(self.headers.get("authorization"))
        self.responder({})

    def log_message(self, *a): ...


class Impostor(NasDeVerdade):
    chave = "outra-coisa-qualquer"


def test_notebook_escolhe_o_caminho_e_nao_entrega_a_chave(tmp_path):
    servidores = []
    for h in (Impostor, NasDeVerdade):
        s = ThreadingHTTPServer(("127.0.0.1", 0), h)
        s.chaves = []
        threading.Thread(target=s.serve_forever, daemon=True).start()
        servidores.append((s, f"http://127.0.0.1:{s.server_port}"))
    (falso, u_falso), (nas_, u_nas) = servidores
    f = tmp_path / "config.json"
    motor.gravar_config(f, {"servidor": u_nas, "rede": u_falso, "chave": NasDeVerdade.chave, "so_palco": True})
    m = motor.SoPalco(f, tmp_path)
    m.rodar(uma=True)
    assert m.destino == u_nas and m.situacao == "esperando"
    assert falso.chaves == [None]  # o aparelho errado não viu a chave
    assert motor.ler_config(f)["publico"] == "https://nas.ts.net" and motor.ler_config(f)["rede"] == u_falso
    for s, _ in servidores:
        s.shutdown()
        s.server_close()
    motor.gravar_config(f, motor.ler_config(f) | {"publico": ""})
    m.rodar(uma=True)
    assert m.situacao == "sem_nas"
