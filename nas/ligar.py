"""Liga a Cantoria num NAS sem usar o terminal: baixa o programa, instala o que falta e abre.

Roda dentro do contêiner de nas/cantoria.yml. Enquanto prepara, mostra o andamento na própria porta do site
e, na primeira vez, pede a senha do anfitrião. Reiniciar o app busca a versão nova; sem internet, usa a que já tem.
"""
import hashlib, html, io, os, shutil, sqlite3, subprocess, sys, tarfile, threading, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DADOS = Path(os.environ.get("CANTORIA_DADOS", "/data"))
PORTA = int(os.environ.get("CANTORIA_PORTA", "8420"))
PACOTE = os.environ.get("CANTORIA_PACOTE", "https://codeload.github.com/mxmarcos29-lgtm/afinado/tar.gz/refs/heads/main")
CASA, SELO = DADOS / "programa", Path("/opt/cantoria-pronta")
passo, erro, senha = "Baixando a Cantoria", "", os.environ.get("CANTORIA_SENHA", "").strip()
tem_senha = threading.Event()

PAGINA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Cantoria</title>{recarrega}<style>body{{margin:0;padding:48px 16px;background:#07080f;color:#fff0dc;font:1.125rem/1.5 system-ui}}
main{{max-width:420px;margin:auto}}h1{{font-size:2rem;margin:0 0 16px}}label{{display:block;margin-bottom:8px}}
input,button{{box-sizing:border-box;width:100%;height:52px;border-radius:12px;font:inherit;padding:0 16px}}
input{{background:#15161f;color:inherit;border:2px solid #5a5a63}}button{{margin-top:16px;border:0;background:#ff8f2b;color:#07080f;font-weight:650}}
:focus-visible{{outline:3px solid #fff0dc;outline-offset:2px}}.erro{{color:#ff9d92}}</style><main>{corpo}</main></html>"""
FORMULARIO = """<h1>Senha do anfitrião</h1><form method="post"><label for="s">Crie uma senha com 8 letras ou mais</label>
<input id="s" name="senha" type="password" minlength="8" autocomplete="new-password" required autofocus>
<p class="erro" role="alert">{aviso}</p><button>Salvar senha</button></form>"""


def ja_tem_senha() -> bool:
    try:
        with sqlite3.connect(f"file:{DADOS / 'cantoria.db'}?mode=ro", uri=True) as b:
            return b.execute("SELECT 1 FROM ajustes WHERE chave='senha'").fetchone() is not None
    except sqlite3.Error:
        return False


class Espera(BaseHTTPRequestHandler):
    def responder(self, corpo: str, recarrega: bool) -> None:
        r = PAGINA.format(corpo=corpo, recarrega='<meta http-equiv="refresh" content="3;url=/">' if recarrega else "").encode()
        self.send_response(503 if recarrega else 200)
        for k, v in {"Content-Type": "text/html; charset=utf-8", "Content-Length": len(r), "Cache-Control": "no-store", "X-Frame-Options": "DENY"}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(r)

    def de_fora(self) -> bool:
        return "cf-connecting-ip" in self.headers or "tailscale-funnel-request" in self.headers

    def do_GET(self) -> None:
        if not tem_senha.is_set() and not self.de_fora():
            return self.responder(FORMULARIO.format(aviso=""), False)
        self.responder(f"<h1>Preparando a Cantoria</h1><p role='status'>{html.escape(passo)}</p><p class='erro'>{html.escape(erro)}</p>", True)

    def do_POST(self) -> None:
        global senha
        origem = self.headers.get("origin")
        if tem_senha.is_set() or self.de_fora() or (origem and urllib.parse.urlsplit(origem).netloc != self.headers.get("host")):
            return self.do_GET()
        dados = self.rfile.read(min(int(self.headers.get("content-length") or 0), 4096)).decode("utf8", "replace")
        nova = urllib.parse.parse_qs(dados).get("senha", [""])[0].strip()
        if len(nova) < 8:
            return self.responder(FORMULARIO.format(aviso="A senha precisa de 8 letras ou mais."), False)
        senha = nova
        tem_senha.set()
        self.do_GET()

    def log_message(self, *a) -> None: ...


def dizer(texto: str) -> None:
    global passo
    passo = texto
    print(texto, flush=True)


def baixar() -> None:
    novo, velho = DADOS / "programa.novo", DADOS / "programa.velho"
    for p in (novo, velho):
        shutil.rmtree(p, ignore_errors=True)
    with urllib.request.urlopen(PACOTE, timeout=60) as r, tarfile.open(fileobj=io.BytesIO(r.read())) as t:
        t.extractall(novo, filter="data")
    raiz = next(novo.iterdir())
    if not (raiz / "web/dist/index.html").is_file():
        raise OSError("o pacote veio incompleto")
    if CASA.exists():
        CASA.rename(velho)
    raiz.rename(CASA)
    for p in (novo, velho):
        shutil.rmtree(p, ignore_errors=True)


def rodar(*cmd: str) -> None:
    subprocess.run(cmd, check=True)


def preparar() -> None:
    dizer("Baixando a Cantoria")
    try:
        baixar()
    except Exception as e:
        if not (CASA / "web/dist/index.html").is_file():
            raise
        print(f"Sem versão nova ({e}). Usando a que já está aqui.", flush=True)
    if not shutil.which("ffmpeg"):
        dizer("Instalando o conversor de áudio")
        rodar("apt-get", "update", "-qq")
        rodar("apt-get", "install", "-y", "-qq", "--no-install-recommends", "ffmpeg")
    lista = CASA / "servidor/requirements.txt"
    marca = hashlib.sha256(lista.read_bytes()).hexdigest()
    if not SELO.is_file() or SELO.read_text() != marca:
        dizer("Instalando o servidor")
        rodar(sys.executable, "-m", "pip", "install", "-q", "--no-cache-dir", "--root-user-action=ignore", "-r", str(lista))
        SELO.write_text(marca)


def main() -> None:
    global erro
    DADOS.mkdir(parents=True, exist_ok=True)
    if senha or ja_tem_senha():
        tem_senha.set()
    site = ThreadingHTTPServer(("0.0.0.0", PORTA), Espera)
    site.daemon_threads = True
    threading.Thread(target=site.serve_forever, daemon=True).start()
    while True:
        try:
            preparar()
            break
        except Exception as e:
            erro = f"Não deu certo: {e}. Confira a internet do NAS. Nova tentativa em 20 segundos."
            print(erro, flush=True)
            threading.Event().wait(20)
    erro = ""
    dizer("Abrindo")
    tem_senha.wait()
    site.shutdown()
    site.server_close()
    os.chdir(CASA / "servidor")
    amb = os.environ | {"CANTORIA_DADOS": str(DADOS), "HOME": str(DADOS), "PYTHONUNBUFFERED": "1"}
    if senha:
        amb["CANTORIA_SENHA"] = senha
    os.execve(sys.executable, [sys.executable, "-m", "cantoria"], amb)


main()
