"""API e páginas da Cantoria."""

import asyncio
import hmac
import json
import logging
import re
import secrets
import shutil
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from starlette.background import BackgroundTask
from starlette.websockets import WebSocketDisconnect

from . import VERSAO, config, fila, letras, programa_pc, youtube
from .banco import Banco
from .preparo import Preparo, ffmpeg, ler
from .seguranca import DIAS_90, Freio, confere, embaralhar, marca, novo_codigo
from .tempo_real import Central, Linha, canto

log = logging.getLogger("cantoria")
Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
COOKIE = "cantoria"


class Quem(BaseModel):
    papel: Literal["admin", "convidado"]
    ficha: str
    convidado: int | None = None
    nome: str = "Anfitrião"
    evento: int | None = None

    @property
    def admin(self) -> bool:
        return self.papel == "admin"


def erro(status: int, msg: str) -> HTTPException:
    return HTTPException(status, msg)


def criar_app() -> FastAPI:
    config.MUSICAS.mkdir(parents=True, exist_ok=True)
    b = Banco(config.DADOS / "cantoria.db")
    central = Central()
    preparo = Preparo(b, lambda _id: central.mudou())
    pcs: dict[str, dict] = {}
    freio_senha, freio_global = Freio(8, 900), Freio(60, 900)
    freio_codigo, freio_busca = Freio(30, 900), Freio(40, 300)

    def primeira_vez() -> None:
        if config.SENHA:
            if len(config.SENHA) < 8:
                raise SystemExit("CANTORIA_SENHA precisa de pelo menos 8 caracteres.")
            atual = b.ajuste("senha")
            if not atual or not confere(config.SENHA, atual):
                b.ajustar("senha", embaralhar(config.SENHA))
                b.fazer("DELETE FROM sessoes WHERE papel='admin'")
        elif not b.ajuste("senha"):
            s = f"{novo_codigo(4)}-{novo_codigo(4)}-{novo_codigo(4)}"
            b.ajustar("senha", embaralhar(s))
            print(f"\n  Senha do anfitrião: {s}\n  (defina CANTORIA_SENHA para escolher a sua)\n", flush=True)
        if config.CHAVE_PC:
            if len(config.CHAVE_PC) < 16:
                raise SystemExit("CANTORIA_CHAVE_PC precisa de pelo menos 16 caracteres.")
            b.ajustar("chave_pc", config.CHAVE_PC)
        elif not b.ajuste("chave_pc"):
            b.ajustar("chave_pc", secrets.token_urlsafe(24))
        b.fazer("DELETE FROM sessoes WHERE visto<?", time.time() - DIAS_90)
        # um pedido que ficou "cantando" quando o servidor caiu volta para a frente da fila
        b.fazer("UPDATE pedidos SET estado='espera' WHERE estado='cantando'")

    @asynccontextmanager
    async def vida(_app: FastAPI):
        primeira_vez()
        central.laco = asyncio.get_running_loop()
        preparo.iniciar()
        t = asyncio.create_task(central.difundir(estado))
        yield
        t.cancel()
        preparo.parar()

    app = FastAPI(title="Cantoria", version=VERSAO, lifespan=vida, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.banco, app.state.preparo, app.state.central = b, preparo, central

    # -- proteção --------------------------------------------------------------------------------
    def mesma_origem(cab) -> bool:
        o = cab.get("origin")
        return not o or urlsplit(o).netloc == cab.get("host")

    @app.middleware("http")
    async def guarda(req: Request, seguir):
        if req.method not in ("GET", "HEAD") and not mesma_origem(req.headers):
            return JSONResponse({"detail": "Origem não permitida."}, 403)
        r = await seguir(req)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https://i.ytimg.com data: blob:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'wasm-unsafe-eval' blob:; worker-src 'self' blob:; "
            "connect-src 'self' ws: wss: blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if req.url.path.startswith("/api/"):
            r.headers.setdefault("Cache-Control", "no-store")
        return r

    def ip(req: Request) -> str:
        # O túnel põe o endereço de quem visita no fim da lista. O que vier antes pode ser inventado pelo visitante.
        if req.headers.get("tailscale-funnel-request"):
            return req.headers.get("x-forwarded-for", "?").split(",")[-1].strip()
        return req.headers.get("cf-connecting-ip") or (req.client.host if req.client else "?")

    def https(req: Request) -> bool:
        return req.url.scheme == "https" or req.headers.get("x-forwarded-proto") == "https"

    def sessao(ficha: str | None) -> Quem | None:
        if not ficha:
            return None
        s = b.um(
            "SELECT s.*, c.nome, c.evento, c.bloqueado FROM sessoes s LEFT JOIN convidados c"
            " ON c.id=s.convidado WHERE ficha=?", marca(ficha))
        if not s or s["visto"] < time.time() - DIAS_90 or s["bloqueado"]:
            return None
        if s["visto"] < time.time() - 86400:
            b.fazer("UPDATE sessoes SET visto=? WHERE ficha=?", time.time(), marca(ficha))
        if s["papel"] == "admin":
            return Quem(papel="admin", ficha=ficha)
        return Quem(papel="convidado", ficha=ficha, convidado=s["convidado"], nome=s["nome"], evento=s["evento"])

    def quem(req: Request) -> Quem:
        q = sessao(req.cookies.get(COOKIE))
        if not q:
            raise erro(401, "Entre com o código do evento.")
        return q

    def so_admin(q: Annotated[Quem, Depends(quem)]) -> Quem:
        if not q.admin:
            raise erro(403, "Só o anfitrião pode fazer isso.")
        return q

    Eu = Annotated[Quem, Depends(quem)]
    Admin = Annotated[Quem, Depends(so_admin)]

    def abrir_sessao(req: Request, r: Response, papel: str, convidado: int | None = None) -> None:
        ficha = secrets.token_urlsafe(32)
        b.fazer("INSERT INTO sessoes VALUES (?,?,?,?)", marca(ficha), papel, convidado, time.time())
        r.set_cookie(COOKIE, ficha, max_age=DIAS_90, httponly=True, samesite="lax", secure=https(req), path="/")

    def evento_de(id: int, q: Quem) -> dict:
        e = b.um("SELECT * FROM eventos WHERE id=?", id)
        if not e or (not q.admin and q.evento != id):
            raise erro(404, "Evento não encontrado.")
        return e

    # -- entrada ---------------------------------------------------------------------------------
    class Senha(BaseModel):
        senha: str = Field(max_length=200)

    @app.post("/api/admin/entrar")
    def admin_entrar(v: Senha, req: Request, r: Response):
        if not freio_senha.passou(ip(req)) or not freio_global.passou("*"):
            raise erro(429, "Muitas tentativas. Espere 15 minutos.")
        if not confere(v.senha.strip(), b.ajuste("senha")):
            raise erro(401, "Senha incorreta.")
        freio_senha.perdoar(ip(req))
        freio_global.perdoar("*")
        abrir_sessao(req, r, "admin")
        return {"ok": True}

    @app.post("/api/sair")
    def sair(q: Eu, r: Response):
        b.fazer("DELETE FROM sessoes WHERE ficha=?", marca(q.ficha))
        r.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.get("/api/eu")
    def eu(req: Request):
        q = sessao(req.cookies.get(COOKIE))
        if not q:
            return {"papel": None}
        return {"papel": q.papel, "nome": q.nome, "evento": q.evento, "convidado": q.convidado}

    def convite_de(codigo: str, req: Request) -> dict:
        if not freio_codigo.passou(ip(req), contar=False):
            raise erro(429, "Muitas tentativas. Espere 15 minutos.")
        e = b.um("SELECT * FROM eventos WHERE codigo=?", codigo.strip().upper())
        if not e:
            freio_codigo.passou(ip(req))
            raise erro(404, "Código não encontrado.")
        return e

    @app.get("/api/convite/{codigo}")
    def convite(codigo: str, req: Request):
        e = convite_de(codigo, req)
        return {k: e[k] for k in ("id", "nome", "data", "estado")}

    class Convidado(BaseModel):
        nome: Nome

    @app.post("/api/convite/{codigo}")
    def aceitar(codigo: str, v: Convidado, req: Request, r: Response):
        e = convite_de(codigo, req)
        if e["estado"] == "encerrado":
            raise erro(409, "Este evento já terminou.")
        q = sessao(req.cookies.get(COOKIE))
        if q and q.admin:
            return {"evento": e["id"]}
        if q and q.evento == e["id"]:
            b.mudar("convidados", q.convidado, nome=v.nome)
        else:
            if b.valor("SELECT COUNT(*) FROM convidados WHERE evento=?", e["id"]) >= 300:
                raise erro(409, "O evento está cheio.")
            abrir_sessao(req, r, "convidado", b.inserir("convidados", evento=e["id"], nome=v.nome))
        return {"evento": e["id"]}

    # -- estado ----------------------------------------------------------------------------------
    CAMPOS = ("id", "video", "titulo", "artista", "duracao", "estado", "etapa", "progresso", "erro", "tocavel",
              "separada", "tem_video", "tem_notas", "lingua", "letra_fonte", "certeza", "atraso", "ganho", "versao")

    def resumo(m: dict) -> dict:
        return {k: m[k] for k in CAMPOS}

    def estado(ev: int) -> dict:
        e = b.um("SELECT * FROM eventos WHERE id=?", ev)
        if not e:
            return {"evento": None}
        ps = b.todos(
            "SELECT * FROM pedidos WHERE evento=? AND estado IN ('pendente','espera','cantando') ORDER BY"
            " CASE estado WHEN 'cantando' THEN 0 WHEN 'espera' THEN 1 ELSE 2 END, ordem, id", ev)
        ms = {m["id"]: resumo(m) for m in b.todos(
            "SELECT * FROM musicas WHERE id IN (SELECT musica FROM pedidos WHERE evento=?"
            " AND estado IN ('pendente','espera','cantando'))", ev)}
        for p in ps:
            p["dados"] = ms.get(p["musica"])
        notas = b.todos(
            "SELECT n.id, n.cantor, CAST(ROUND(n.nota) AS INTEGER) AS nota, m.titulo, m.artista, n.criado FROM notas n JOIN musicas m ON m.id=n.musica"
            # enquanto o palco faz suspense, a nota não aparece nos celulares
            " WHERE n.evento=? AND NOT EXISTS (SELECT 1 FROM pedidos p WHERE p.id=n.pedido AND p.estado='cantando')"
            " ORDER BY ROUND(n.nota) DESC, n.id LIMIT 30", ev)
        cantadas = b.valor("SELECT COUNT(*) FROM pedidos WHERE evento=? AND estado='cantada'", ev)
        return {"evento": e, "fila": ps, "notas": notas, "cantadas": cantadas,
                "palco": central.tocando.get(ev), "pc": pc_ligado()}

    def pc_ligado() -> bool:
        return any(p["visto"] > time.time() - 60 for p in pcs.values())

    @app.get("/api/eventos/{ev}/estado")
    def ver_estado(ev: int, q: Eu):
        evento_de(ev, q)
        return estado(ev)

    # -- músicas e pedidos -----------------------------------------------------------------------
    @app.get("/api/musicas")
    def biblioteca(q: Eu, busca: str = "", limite: int = 60):
        limite = max(1, min(limite, 500))
        from .titulos import simples

        ps = simples(busca).split()
        ms = b.todos("SELECT * FROM musicas WHERE estado<>'erro' OR ? ORDER BY criado DESC", int(q.admin))
        if ps:
            ms = [m for m in ms if all(p in simples(f"{m['titulo']} {m['artista']} {m['titulo_video']}") for p in ps)]
        return {"total": len(ms), "musicas": [resumo(m) for m in ms[:limite]]}

    @app.get("/api/youtube")
    def buscar_youtube(q: Eu, busca: str):
        if not q.admin and not freio_busca.passou(f"c{q.convidado}"):
            raise erro(429, "Muitas buscas seguidas. Espere um pouco.")
        try:
            if v := youtube.id_do_link(busca) if "/" in busca else None:
                d = youtube.detalhes(v)
                achados = [{"video": v, "titulo": d["titulo"], "canal": d["canal"], "duracao": d["duracao"], "karaoke": False}]
            else:
                achados = youtube.buscar(busca)
        except youtube.Falha as e:
            raise erro(502, str(e)) from None
        tem = {m["video"]: m["id"] for m in b.todos("SELECT id, video FROM musicas WHERE estado<>'erro'")}
        return {"videos": [{**a, "musica": tem.get(a["video"])} for a in achados]}

    class Pedido(BaseModel):
        musica: int | None = None
        video: str | None = Field(None, pattern=youtube.VIDEO.pattern)
        titulo: Texto = ""
        canal: Texto = ""
        cantor: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""

    @app.post("/api/eventos/{ev}/pedidos")
    def pedir(ev: int, v: Pedido, q: Eu):
        e = evento_de(ev, q)
        if e["estado"] == "encerrado":
            raise erro(409, "Este evento já terminou.")
        m = None
        if v.musica:
            m = b.um("SELECT * FROM musicas WHERE id=?", v.musica)
            if not m:
                raise erro(404, "Música não encontrada.")
        elif v.video:
            m = b.um("SELECT * FROM musicas WHERE video=?", v.video)
        else:
            raise erro(422, "Escolha uma música.")
        cantor = v.cantor or q.nome
        with b.transacao():
            if not q.admin:
                n = b.valor("SELECT COUNT(*) FROM pedidos WHERE evento=? AND convidado=?"
                            " AND estado IN ('pendente','espera')", ev, q.convidado)
                if n >= e["max_por_pessoa"]:
                    raise erro(409, f"Você já tem {n} {'música' if n == 1 else 'músicas'} na fila, que é o limite. Cante ou tire uma.")
            igual = b.um(
                "SELECT cantor FROM pedidos WHERE evento=? AND estado IN ('pendente','espera')"
                " AND (musica=? OR video=?)", ev, m["id"] if m else -1, v.video or (m or {}).get("video"))
            if igual and not q.admin:
                raise erro(409, f"Essa música já está na fila, com {igual['cantor']}.")
            # Só vídeo novo gasta download e processamento: é o que o anfitrião aprova.
            nova = m is None or m["estado"] == "erro"
            pendente = bool(e["aprovar"]) and nova and not q.admin
            p = {"convidado": q.convidado, "cantor": cantor}
            id = b.inserir("pedidos", evento=ev, musica=m["id"] if m else None, estado="pendente" if pendente else "espera",
                           ordem=0, video=v.video, titulo=v.titulo, **p)
            b.mudar("pedidos", id, ordem=fila.lugar(b, e, {"id": id, **p}))
            if nova and not pendente:
                b.mudar("pedidos", id, musica=_adicionar(v.video or m["video"], v.titulo, v.canal))
        central.mudou(ev)
        return {"id": id, "pendente": pendente}

    def _adicionar(video: str, titulo: str = "", canal: str = "") -> int:
        try:
            return preparo.adicionar(video, titulo, canal)
        except youtube.Falha as e:
            raise erro(507, str(e)) from None

    def pedido_de(ev: int, id: int, q: Quem) -> dict:
        evento_de(ev, q)
        p = b.um("SELECT * FROM pedidos WHERE id=? AND evento=?", id, ev)
        if not p or (not q.admin and p["convidado"] != q.convidado):
            raise erro(404, "Pedido não encontrado.")
        return p

    @app.delete("/api/eventos/{ev}/pedidos/{id}")
    def tirar(ev: int, id: int, q: Eu):
        p = pedido_de(ev, id, q)
        if p["estado"] not in ("pendente", "espera"):
            raise erro(409, "Essa música já está no palco ou já foi cantada.")
        b.fazer("DELETE FROM pedidos WHERE id=?", id)
        central.mudou(ev)
        return {"ok": True}

    class MudarPedido(BaseModel):
        posicao: int | None = Field(None, ge=0)
        aprovar: bool | None = None
        cantor: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] | None = None

    @app.patch("/api/eventos/{ev}/pedidos/{id}")
    def mudar_pedido(ev: int, id: int, v: MudarPedido, q: Eu):
        p = pedido_de(ev, id, q)
        if (v.posicao is not None or v.aprovar is not None) and not q.admin:
            raise erro(403, "Só o anfitrião pode fazer isso.")
        with b.transacao():
            if v.cantor:
                b.mudar("pedidos", id, cantor=v.cantor)
            if v.aprovar and p["estado"] == "pendente":
                video = p["video"] or b.valor("SELECT video FROM musicas WHERE id=?", p["musica"])
                b.mudar("pedidos", id, musica=_adicionar(video, p["titulo"] or ""), estado="espera",
                        ordem=fila.lugar(b, evento_de(ev, q), p))
            if v.posicao is not None:
                fila.mover(b, ev, id, v.posicao)
        central.mudou(ev)
        return {"ok": True}

    # -- palco -----------------------------------------------------------------------------------
    class Palco(BaseModel):
        acao: Literal["chamar", "terminou", "pular", "devolver"]
        pedido: int

    # Palco fechado no meio: volta para a fila, a não ser que a nota já tenha saído.
    VOLTA = "CASE WHEN id IN (SELECT pedido FROM notas) THEN 'cantada' ELSE 'espera' END"

    @app.post("/api/eventos/{ev}/palco")
    def palco(ev: int, v: Palco, q: Admin):
        pedido_de(ev, v.pedido, q)
        with b.transacao():
            if v.acao == "chamar":
                b.fazer(f"UPDATE pedidos SET estado={VOLTA} WHERE evento=? AND estado='cantando' AND id<>?", ev, v.pedido)
                b.mudar("eventos", ev, estado="ao_vivo")
            if v.acao == "devolver":
                b.fazer(f"UPDATE pedidos SET estado={VOLTA} WHERE id=?", v.pedido)
            else:
                b.mudar("pedidos", v.pedido, estado={"chamar": "cantando", "terminou": "cantada", "pular": "pulada"}[v.acao])
        central.mudou(ev)
        return {"ok": True}

    class Nota(BaseModel):
        pedido: int
        nota: float = Field(ge=0, le=100)
        detalhes: dict[str, float] = Field(default_factory=dict, max_length=12)

    @app.post("/api/eventos/{ev}/notas")
    def dar_nota(ev: int, v: Nota, q: Admin):
        p = pedido_de(ev, v.pedido, q)
        b.fazer("DELETE FROM notas WHERE pedido=?", v.pedido)
        b.inserir("notas", evento=ev, pedido=v.pedido, musica=p["musica"], cantor=p["cantor"],
                  nota=round(v.nota), detalhes=json.dumps(v.detalhes))
        central.mudou(ev)
        posicao = b.valor("SELECT COUNT(*)+1 FROM notas WHERE evento=? AND ROUND(nota)>?", ev, round(v.nota))
        recorde = b.um("SELECT cantor, CAST(ROUND(nota) AS INTEGER) AS nota FROM notas WHERE musica=? AND pedido IS NOT ? ORDER BY nota DESC LIMIT 1",
                       p["musica"], v.pedido)
        return {"posicao": posicao, "recorde_anterior": recorde}

    class Controle(BaseModel):
        acao: Literal["tocar", "pausar", "reiniciar", "pular", "voz", "instrumental", "tom", "ir"]
        valor: float | None = None

    @app.post("/api/eventos/{ev}/controle")
    async def controle(ev: int, v: Controle, q: Eu):
        await asyncio.to_thread(evento_de, ev, q)
        if not q.admin:
            atual = await asyncio.to_thread(
                b.um, "SELECT convidado FROM pedidos WHERE evento=? AND estado='cantando'", ev)
            if not atual or atual["convidado"] != q.convidado or v.acao not in ("voz", "instrumental", "tom"):
                raise erro(403, "Você controla o tom e a voz guia só na sua vez.")
        if not central.mandar(ev, {"tipo": "controle", "acao": v.acao, "valor": v.valor}, so_palco=True):
            raise erro(409, "O palco não está aberto.")
        return {"ok": True}

    @app.get("/api/musicas/{id}/palco")
    def dados_palco(id: int, q: Eu):
        m = b.um("SELECT * FROM musicas WHERE id=?", id)
        if not m or not m["tocavel"]:
            raise erro(404, "A música ainda não está pronta.")
        p = preparo.pasta(id)
        video = next((f.name for f in p.glob("video.*")), None)
        notas = ler(p / "notas.json") or {}
        return {"musica": resumo(m), "letra": ler(p / "letra.json"), "notas": notas.get("notas") or [],
                "video": video if q.admin else None}

    MIDIA = re.compile(r"^(original|voz|instrumental)\.ogg$|^video\.(mp4|webm|mkv)$|^capa\.jpg$")

    @app.get("/midia/{id}/{arquivo}")
    def midia(id: int, arquivo: str, q: Eu):
        if not MIDIA.match(arquivo) or (arquivo != "capa.jpg" and not q.admin):
            raise erro(404, "Não encontrado.")
        f = preparo.pasta(id) / arquivo
        if not f.is_file():
            raise erro(404, "Não encontrado.")
        return FileResponse(f, headers={"Cache-Control": "private, max-age=604800"})

    @app.websocket("/ws/{ev}")
    async def ws(sock: WebSocket, ev: int, palco: int = 0):
        q = await asyncio.to_thread(sessao, sock.cookies.get(COOKIE))
        if not q or not mesma_origem(sock.headers) or (not q.admin and (q.evento != ev or palco)):
            await sock.close(4401)
            return
        await sock.accept()
        l = Linha(sock, ev, bool(palco))
        central.linhas.add(l)

        async def enviar():
            await sock.send_text(json.dumps({"tipo": "estado", **await asyncio.to_thread(estado, ev)}, ensure_ascii=False))
            while True:
                await sock.send_text(await l.saida.get())

        async def minha_vez() -> bool:
            atual = await asyncio.to_thread(b.um, "SELECT convidado FROM pedidos WHERE evento=? AND estado='cantando'", ev)
            return bool(atual) and atual["convidado"] == (None if q.admin else q.convidado)

        t = asyncio.create_task(enviar())
        conferido, pode = 0.0, False
        try:
            while True:
                texto = await sock.receive_text()
                if len(texto) > 2000:
                    continue
                v = json.loads(texto)
                if not isinstance(v, dict):
                    continue
                if v.get("tipo") == "canto" and not l.palco:
                    # O celular de quem canta manda só a altura da voz, e só o palco recebe.
                    if time.monotonic() - conferido > 1:
                        conferido, pode = time.monotonic(), await minha_vez()
                    if pode and (c := canto(v)):
                        central.mandar(ev, c, so_palco=True)
                elif v.get("tipo") == "tocando" and l.palco:
                    d = {k: v.get(k) for k in ("pedido", "tempo", "duracao", "tocando", "voz", "instrumental", "tom", "mic")}
                    central.tocando[ev] = d
                    central.mandar(ev, {"tipo": "tocando", **d})
        except (WebSocketDisconnect, ValueError, RuntimeError):
            pass
        finally:
            t.cancel()
            central.linhas.discard(l)
            if l.palco and not any(x.palco and x.evento == ev for x in central.linhas):
                central.tocando.pop(ev, None)
                central.mudou(ev)

    # -- anfitrião -------------------------------------------------------------------------------
    @app.get("/api/eventos")
    def eventos(q: Admin):
        return b.todos(
            "SELECT e.*, (SELECT COUNT(*) FROM pedidos p WHERE p.evento=e.id AND p.estado IN ('espera','pendente')) pedidos,"
            " (SELECT COUNT(*) FROM convidados c WHERE c.evento=e.id) convidados FROM eventos e ORDER BY criado DESC")

    class Evento(BaseModel):
        nome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None = None
        data: Annotated[str, StringConstraints(pattern=r"^\d{4}-\d\d-\d\d(T\d\d:\d\d)?$")] | None = None
        estado: Literal["aberto", "ao_vivo", "encerrado"] | None = None
        max_por_pessoa: int | None = Field(None, ge=1, le=50)
        aprovar: bool | None = None
        rodizio: bool | None = None

    @app.post("/api/eventos")
    def criar_evento(v: Evento, q: Admin):
        if not v.nome:
            raise erro(422, "Dê um nome ao evento.")
        return {"id": b.inserir("eventos", codigo=novo_codigo(), **v.model_dump(exclude_none=True))}

    @app.patch("/api/eventos/{ev}")
    def mudar_evento(ev: int, v: Evento, q: Admin):
        evento_de(ev, q)
        b.mudar("eventos", ev, **v.model_dump(exclude_none=True))
        central.mudou(ev)
        return {"ok": True}

    @app.delete("/api/eventos/{ev}")
    def apagar_evento(ev: int, q: Admin):
        b.fazer("DELETE FROM eventos WHERE id=?", ev)
        central.mudou(ev)
        return {"ok": True}

    @app.post("/api/eventos/{ev}/codigo")
    def trocar_codigo(ev: int, q: Admin):
        evento_de(ev, q)
        c = novo_codigo()
        b.mudar("eventos", ev, codigo=c)
        central.mudou(ev)
        return {"codigo": c}

    @app.get("/api/eventos/{ev}/convidados")
    def convidados(ev: int, q: Admin):
        return b.todos("SELECT id, nome, bloqueado FROM convidados WHERE evento=? ORDER BY nome", ev)

    @app.post("/api/convidados/{id}/bloquear")
    def bloquear(id: int, q: Admin, sim: bool = True):
        b.mudar("convidados", id, bloqueado=int(sim))
        if sim:
            b.fazer("DELETE FROM pedidos WHERE convidado=? AND estado IN ('pendente','espera')", id)
        central.mudou()
        return {"ok": True}

    class Achado(BaseModel):
        video: str = Field(pattern=youtube.VIDEO.pattern)
        titulo: Texto = ""
        canal: Texto = ""

    class Links(BaseModel):
        links: list[Annotated[str, StringConstraints(max_length=300)]] = Field(default_factory=list, max_length=200)
        videos: list[Achado] = Field(default_factory=list, max_length=50)

    @app.post("/api/musicas")
    def adicionar(v: Links, q: Admin):
        ids, ruins = [_adicionar(x.video, x.titulo, x.canal) for x in v.videos], []
        for l in v.links:
            if x := youtube.id_do_link(l):
                ids.append(_adicionar(x))
            elif l.strip():
                ruins.append(l)
        return {"musicas": ids, "ruins": ruins}

    def musica(id: int) -> dict:
        m = b.um("SELECT * FROM musicas WHERE id=?", id)
        if not m:
            raise erro(404, "Música não encontrada.")
        return m

    @app.get("/api/musicas/{id}")
    def ver_musica(id: int, q: Admin):
        m = musica(id)
        bruta = ler(preparo.pasta(id) / "bruta.json") or {}
        texto = "\n".join(x["texto"] for x in bruta.get("linhas", []))
        if not texto:  # escrita de ouvido pelo PC: mostra para o anfitrião poder corrigir
            letra = ler(preparo.pasta(m["id"]) / "letra.json") or {}
            texto = "\n".join(" ".join(p[0] for p in x["palavras"]) for x in letra.get("linhas", []))
        return {**resumo(m), "titulo_video": m["titulo_video"], "canal": m["canal"], "texto": texto}

    class MudarMusica(BaseModel):
        titulo: Texto | None = None
        artista: Texto | None = None
        atraso: float | None = Field(None, ge=-30, le=30)
        ganho: float | None = Field(None, ge=-20, le=12)

    @app.patch("/api/musicas/{id}")
    def mudar_musica(id: int, v: MudarMusica, q: Admin):
        musica(id)
        b.mudar("musicas", id, **v.model_dump(exclude_none=True))
        central.mudou()
        return {"ok": True}

    @app.delete("/api/musicas/{id}")
    def apagar_musica(id: int, q: Admin):
        musica(id)
        if b.valor("SELECT COUNT(*) FROM pedidos WHERE musica=? AND estado='cantando'", id):
            raise erro(409, "A música está no palco agora.")
        b.fazer("DELETE FROM musicas WHERE id=?", id)
        shutil.rmtree(preparo.pasta(id), ignore_errors=True)
        central.mudou()
        return {"ok": True}

    @app.post("/api/musicas/{id}/refazer")
    def refazer(id: int, q: Admin):
        m = musica(id)
        if m["estado"] in ("baixando", "letra", "processando"):
            raise erro(409, "A música ainda está sendo preparada.")
        if (preparo.pasta(id) / "original.ogg").is_file():
            preparo.enfileirar(id, "completa")
        else:
            b.mudar("musicas", id, estado="baixando", erro=None)
            preparo.fila.put(id)
            central.mudou()
        return {"ok": True}

    @app.get("/api/musicas/{id}/letras")
    def candidatas(id: int, q: Admin, busca: str = ""):
        m = musica(id)
        try:
            return letras.procurar(m["titulo"], m["artista"], m["duracao"], livre=busca.strip()[:150])[:20]
        except Exception as e:
            log.warning("LRCLIB: %s", e)
            raise erro(502, "O LRCLIB não respondeu. Tente de novo ou cole a letra.") from None

    class NovaLetra(BaseModel):
        texto: str = Field(min_length=1, max_length=20000)
        fonte: Texto = "Colada"

    @app.put("/api/musicas/{id}/letra")
    def trocar_letra(id: int, v: NovaLetra, q: Admin):
        m = musica(id)
        if m["estado"] in ("baixando", "letra"):
            raise erro(409, "Espere o download terminar.")
        if not preparo.usar_letra(id, v.texto, v.fonte):
            raise erro(422, "Não achei nenhum verso nesse texto.")
        preparo.enfileirar(id, "alinhar" if m["separada"] else "completa")
        return {"ok": True}

    @app.get("/api/sistema")
    def sistema(req: Request, q: Admin):
        d = shutil.disk_usage(config.DADOS)
        agora = time.time()
        return {
            "versao": VERSAO, "chave_pc": b.ajuste("chave_pc"), "livre": d.free, "total": d.total,
            "baixar_video": b.ajuste("baixar_video", True),
            "endereco": b.ajuste("endereco", ""), "daqui": origem(req),
            "pcs": [{"nome": n, **p, "ligado": p["visto"] > agora - 60} for n, p in pcs.items()],
            "esperando": b.valor("SELECT COUNT(*) FROM tarefas WHERE estado='espera'"),
        }

    class Ajustes(BaseModel):
        baixar_video: bool | None = None
        endereco: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^(https?://[^\s/]+)?/?$")] | None = None

    @app.patch("/api/sistema")
    def ajustar(v: Ajustes, q: Admin):
        for k, x in v.model_dump(exclude_none=True).items():
            b.ajustar(k, x.rstrip("/") if isinstance(x, str) else x)
        return {"ok": True}

    @app.get("/api/sistema/cantoria-pc.zip")
    def baixar_programa(req: Request, q: Admin):
        """O programa do Windows já com o endereço por onde o anfitrião abriu o site e com a chave."""
        if not programa_pc.arquivos():
            raise erro(404, "O programa do PC não veio nesta instalação.")
        return Response(programa_pc.pacote({"servidor": origem(req), "chave": b.ajuste("chave_pc")}), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="Cantoria PC.zip"', "Cache-Control": "no-store"})

    @app.get("/api/sistema/cantoria-notebook.zip")
    def baixar_programa_do_notebook(req: Request, q: Admin):
        """O mesmo programa, só para o palco: leva os dois caminhos até aqui, o da rede de casa e o público."""
        if not programa_pc.arquivos():
            raise erro(404, "O programa não veio nesta instalação.")
        ligacao = {"servidor": origem(req), "chave": b.ajuste("chave_pc"), "so_palco": True, **enderecos()}
        return Response(programa_pc.pacote(ligacao), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="Cantoria Notebook.zip"', "Cache-Control": "no-store"})

    def enderecos() -> dict[str, str]:
        return {"rede": b.ajuste("endereco_da_rede", ""), "publico": b.ajuste("endereco", "")}

    def origem(req: Request) -> str:
        """Por onde os outros aparelhos chegam aqui. O programa do PC abre o site em 127.0.0.1, que só serve para ele."""
        aqui = f"{'https' if https(req) else 'http'}://{req.headers.get('host')}"
        return (b.ajuste("endereco_da_rede") or aqui) if so_neste_pc(aqui) else aqui

    def so_neste_pc(endereco: str) -> bool:
        return urlsplit(endereco).hostname in ("127.0.0.1", "localhost", "::1")

    @app.get("/api/endereco")
    def endereco(req: Request, q: Eu):
        publico = b.ajuste("endereco", "")
        return {"endereco": publico or origem(req), "publico": publico}

    # -- PC com placa de vídeo -------------------------------------------------------------------
    def do_pc(req: Request) -> None:
        dado = req.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not dado or not secrets.compare_digest(dado.encode(), b.ajuste("chave_pc").encode()):
            if not freio_senha.passou(ip(req)):
                raise erro(429, "Muitas tentativas.")
            raise erro(401, "Chave do PC incorreta.")
        aqui = f"{'https' if https(req) else 'http'}://{req.headers.get('host')}"
        if not https(req) and not so_neste_pc(aqui) and aqui != b.ajuste("endereco_da_rede"):
            b.ajustar("endereco_da_rede", aqui)

    PC = [Depends(do_pc)]

    class Oferta(BaseModel):
        nome: Nome
        gpu: Texto = ""
        versao: Texto = ""
        espera: float = Field(25, ge=0, le=50)

    def tarefa_de(id: int) -> dict:
        t = b.um("SELECT * FROM tarefas WHERE id=? AND estado='andando'", id)
        if not t:
            raise erro(410, "A tarefa foi cancelada ou passou para outro PC.")
        return t

    class Ola(BaseModel):
        nome: Nome
        gpu: Texto = ""
        versao: Texto = ""

    @app.post("/api/pc/ola", dependencies=PC)
    def ola(v: Ola):
        """Confere a chave, avisa que o PC está ligado e diz qual programa ele deveria ter."""
        if v.gpu:
            pcs[v.nome] = {"gpu": v.gpu, "versao": v.versao, "visto": time.time()}
        return programa_pc.lista()

    @app.get("/api/pc/enderecos", dependencies=PC)
    def enderecos_daqui():
        return enderecos()

    @app.get("/api/pc/prova")
    def prova(n: Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{16,64}$")]):
        """O notebook confere que é este NAS antes de mandar a chave: em outra casa, o mesmo IP pode ser de outro aparelho."""
        return {"prova": hmac.new(b.ajuste("chave_pc").encode(), b"cantoria " + n.encode(), "sha256").hexdigest()}

    @app.get("/api/pc/programa.zip", dependencies=PC)
    def programa():
        return Response(programa_pc.pacote(), media_type="application/zip")

    @app.post("/api/pc/tarefa", dependencies=PC)
    def pegar(v: Oferta):
        fim = time.monotonic() + v.espera
        while True:
            pcs[v.nome] = {"gpu": v.gpu, "versao": v.versao, "visto": time.time()}
            if t := preparo.pegar_tarefa(v.nome):
                break
            falta = fim - time.monotonic()
            if falta <= 0 or preparo.parado:
                return Response(status_code=204)
            with preparo.nova_tarefa:
                preparo.nova_tarefa.wait(min(falta, 5))
        m = musica(t["musica"])
        return {"id": t["id"], "tipo": t["tipo"], "titulo": m["titulo"], "artista": m["artista"],
                "duracao": m["duracao"], "letra": ler(preparo.pasta(m["id"]) / "bruta.json")}

    @app.get("/api/pc/tarefa/{id}/{som}.flac", dependencies=PC)
    def som_da_tarefa(id: int, som: Literal["original", "voz"]):
        t = tarefa_de(id)
        f = tempfile.NamedTemporaryFile(suffix=".flac", dir=config.DADOS, delete=False)
        f.close()
        try:
            ffmpeg("-i", str(preparo.pasta(t["musica"]) / f"{som}.ogg"), "-ar", "44100", "-ac", "2",
                   "-sample_fmt", "s16", f.name)
        except Exception:
            Path(f.name).unlink(missing_ok=True)
            raise
        return FileResponse(f.name, background=BackgroundTask(Path(f.name).unlink, missing_ok=True))

    class Andamento(BaseModel):
        etapa: Texto
        progresso: float = Field(ge=0, le=1)

    @app.post("/api/pc/tarefa/{id}/andamento", dependencies=PC)
    def andamento(id: int, v: Andamento):
        t = tarefa_de(id)
        b.mudar("tarefas", id, renovada=time.time())
        if t["pc"] in pcs:
            pcs[t["pc"]]["visto"] = time.time()
        b.mudar("musicas", t["musica"], etapa=v.etapa, progresso=v.progresso)
        central.mudou()
        return {"ok": True}

    @app.post("/api/pc/tarefa/{id}/pronto", dependencies=PC)
    def pronto(id: int, resultado: Annotated[str, Form()], voz: Annotated[UploadFile | None, File()] = None,
               instrumental: Annotated[UploadFile | None, File()] = None):
        t = tarefa_de(id)
        r = json.loads(resultado)
        b.mudar("tarefas", id, renovada=time.time() + 300)
        with tempfile.TemporaryDirectory(dir=config.DADOS) as tmp:
            fs = []
            for nome, u in (("voz", voz), ("inst", instrumental)):
                if u:
                    fs.append(Path(tmp) / f"{nome}.flac")
                    with fs[-1].open("wb") as f:
                        shutil.copyfileobj(u.file, f)
            preparo.concluir(t, r, *(fs if len(fs) == 2 else (None, None)))
        return {"ok": True}

    class Motivo(BaseModel):
        motivo: str = Field(max_length=1000)

    @app.post("/api/pc/tarefa/{id}/falha", dependencies=PC)
    def falha(id: int, v: Motivo):
        preparo.falhou(tarefa_de(id), v.motivo)
        return {"ok": True}

    @app.get("/api/saude")
    def saude():
        return {"ok": True, "versao": VERSAO}

    # -- páginas ---------------------------------------------------------------------------------
    @app.get("/{caminho:path}")
    def pagina(caminho: str):
        if caminho.startswith(("api/", "midia/")):
            raise erro(404, "Não encontrado.")
        f = (config.WEB / caminho).resolve()
        if caminho and f.is_file() and f.is_relative_to(config.WEB.resolve()):
            fixo = caminho.startswith("assets/")
            return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable" if fixo else "no-cache"})
        return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-cache"})

    return app
