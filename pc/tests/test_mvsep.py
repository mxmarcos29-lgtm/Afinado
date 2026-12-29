"""O cliente do MVSep contra um servidor de mentira que segue a documentação deles."""

import email.parser
import email.policy
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pytest
import soundfile as sf

from cantoria_pc import mvsep
from cantoria_pc.processar import Oficina

N = 44100 * 2
t = np.arange(N) / 44100
VOZ = np.stack([0.3 * np.sin(2 * np.pi * 440 * t)] * 2).astype(np.float32)
SOM = VOZ + np.stack([0.2 * np.sin(2 * np.pi * 110 * t)] * 2).astype(np.float32)


@pytest.fixture
def falso():
    class S(BaseHTTPRequestHandler):
        pedidos: list = []
        estados = ["waiting", "processing", "done"]
        chave_certa, host_ruim, voz, recusa = "k", False, VOZ, None

        def log_message(self, *a): ...

        def _json(self, d, codigo=200):
            b = json.dumps(d).encode()
            self.send_response(codigo)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_POST(self):
            corpo = self.rfile.read(int(self.headers["Content-Length"]))
            campos, tipo = {}, self.headers["Content-Type"]
            if "multipart" in tipo:
                m = email.parser.BytesParser(policy=email.policy.default).parsebytes(b"Content-Type: " + tipo.encode() + b"\r\n\r\n" + corpo)
                for p in m.iter_parts():
                    campos[p.get_param("name", header="content-disposition")] = p.get_filename() or p.get_content().strip()
            else:
                campos = {k: v[0] for k, v in parse_qs(corpo.decode()).items()}
            S.pedidos.append((self.path, campos))
            if campos.get("api_token") != S.chave_certa:
                return self._json({"success": False, "data": {"message": "invalid token"}}, 401)
            if S.recusa and self.path.endswith("create"):
                return self._json(*S.recusa)
            if campos.get("output_format") == "5":  # como na conta grátis de verdade
                return self._json({"success": False, "errors": ["format not available"], "data": []}, 400)
            self._json({"success": True, "data": {"hash": "h1"}})

        def do_GET(self):
            u = urlsplit(self.path)
            if u.path == "/voz.flac":
                f = io.BytesIO()
                sf.write(f, S.voz.T, 44100, format="FLAC", subtype="PCM_24")
                self.send_response(200)
                self.send_header("Content-Length", str(len(f.getvalue())))
                self.end_headers()
                return self.wfile.write(f.getvalue())
            S.pedidos.append((self.path, {}))
            e = S.estados[0] if len(S.estados) == 1 else S.estados.pop(0)
            b = "http://exemplo.invalid" if S.host_ruim else f"http://127.0.0.1:{self.server.server_port}"
            fs = [{"url": f"{b}/inst.flac", "download": "audio_instrum.flac"}, {"url": f"{b}/voz.flac", "download": "audio_vocals.flac"}]
            self._json({"success": True, "status": e, "data": {"files": fs} if e == "done" else {"message": "x", "current_order": 2}})

    S.pedidos, S.estados = [], ["waiting", "processing", "done"]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), S)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    S.base = f"http://127.0.0.1:{srv.server_port}"
    yield S
    srv.shutdown()


def cliente(s, chave="k"):
    return mvsep.MVSep(chave, base=s.base, espera=0.01)


def test_separa_e_apaga(falso):
    voz, inst = cliente(falso)(SOM)
    assert np.abs(voz - VOZ).max() < 1e-3
    assert np.abs(voz + inst - SOM).max() < 1e-6
    caminho, campos = falso.pedidos[0]
    assert caminho == "/separation/create"
    assert campos["audiofile"] == "audio.flac" and campos["is_demo"] == "0" and campos["sep_type"] == "146"
    assert [p for p, _ in falso.pedidos if "delete" in p] == ["/separation/delete"]
    assert not any("api_token" in p for p, _ in falso.pedidos)  # a chave não aparece em endereço


@pytest.mark.parametrize("estraga", ["chave", "falhou", "host", "deslocada"])
def test_problema_vira_falha_e_o_pc_assume(falso, estraga, tmp_path, monkeypatch):
    if estraga == "chave":
        falso.chave_certa = "outra"
    elif estraga == "falhou":
        falso.estados = ["failed"]
    elif estraga == "host":
        falso.host_ruim = True
    else:
        falso.voz = np.roll(VOZ, 50, axis=1)
    with pytest.raises(mvsep.Falha):
        cliente(falso)(SOM)
    falso.estados = ["done"] if estraga != "falhou" else ["failed"]
    of = Oficina(tmp_path, usar_gpu=False, fora=cliente(falso))
    monkeypatch.setattr(of, "separador", lambda _som: lambda som, p: (som * 0.5, som * 0.5))
    voz, _ = of.separar(SOM, lambda e, x: None)
    assert np.allclose(voz, SOM * 0.5)
    assert (of.onde, of.recusa) == ("PC", True)


@pytest.mark.parametrize("resposta, dito", [
    (({"success": False, "errors": ["format not available"], "data": []}, 400), "format not available"),
    (({"success": False, "errors": {"audiofile": ["too long", "too big"]}}, 422), "too long; too big"),
    (({"success": False, "errors": ["x"], "data": {"message": "limite do dia"}}, 200), "limite do dia"),
    (({"success": False, "message": "manutenção"}, 403), "manutenção"),
    (({"success": False, "data": "ocupado"}, 200), "ocupado"),
    (({"success": False}, 400), "HTTP 400"),
    (([], 200), "HTTP 200"),
])
def test_o_motivo_da_recusa_aparece(falso, resposta, dito):
    falso.recusa = resposta
    with pytest.raises(mvsep.Falha, match=dito):
        cliente(falso)(SOM)
