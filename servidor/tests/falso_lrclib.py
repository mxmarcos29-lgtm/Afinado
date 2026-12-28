"""LRCLIB de mentira para o ensaio: a letra da música sintética, adiantada como num disco."""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import unquote_plus

GAB = os.environ.get("GABARITO")
linhas: dict[int, list] = {}
if GAB:
    for li, palavra, ini, _, _ in json.loads(Path(GAB).read_text()):
        linhas.setdefault(li, [ini - 1.7, []])[1].append(palavra)
LRC = "\n".join(f"[{int(t // 60):02}:{t % 60:05.2f}]{' '.join(p)}" for t, p in linhas.values())


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        x = [{"id": 1, "trackName": "Amanheceu no Sertão", "artistName": "Trio da Serra", "albumName": "Teste", "duration": 36,
              "syncedLyrics": LRC, "plainLyrics": None}] if LRC and "manheceu" in unquote_plus(self.path) else []
        b = json.dumps(x).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *_):
        pass


HTTPServer(("127.0.0.1", 8421), H).serve_forever()
