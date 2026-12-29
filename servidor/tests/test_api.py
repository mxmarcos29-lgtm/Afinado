import json
import time

import pytest
from conftest import esperar

PC = {"Authorization": "Bearer chave-do-pc-de-teste"}


def flac(seg=5):
    import subprocess
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=330:duration={seg}", "-ar", "44100",
                           "-ac", "2", "-f", "flac", "-"], capture_output=True, check=True).stdout


def pedir(c, ev, **v):
    return c.post(f"/api/eventos/{ev}/pedidos", json=v)


def nomes(c, ev):
    return [p["cantor"] for p in c.get(f"/api/eventos/{ev}/estado").json()["fila"] if p["estado"] == "espera"]


def musicas_prontas(app, n):
    b = app.state.banco
    return [b.inserir("musicas", video=f"{i:011d}", titulo=f"Canção {i}", artista="A", estado="pronta", tocavel=1) for i in range(n)]


def test_do_pedido_ate_a_musica_pronta(app, adm, evento, convidado):
    ana, ev = convidado("Ana"), evento["id"]
    vs = ana.get("/api/youtube", params={"busca": "lua cheia"}).json()["videos"]
    assert "eeeeeeeeeee" not in [v["video"] for v in vs]  # show de 2 horas
    assert vs[-1]["karaoke"]  # versão sem voz vai para o fim
    r = pedir(ana, ev, video="bbbbbbbbbbb", titulo=vs[1]["titulo"], canal=vs[1]["canal"])
    assert r.status_code == 200 and not r.json()["pendente"]

    def pronta_para_pc():
        p = ana.get(f"/api/eventos/{ev}/estado").json()["fila"][0]
        assert p["dados"]["estado"] != "erro", p
        return p["dados"] if p["dados"]["estado"] == "fila" else None

    m = esperar(pronta_para_pc)
    assert (m["titulo"], m["artista"], m["letra_fonte"], m["tocavel"], m["tem_video"]) == ("Lua Cheia", "Banda Maré", "LRCLIB", 1, 1)
    palco = adm.get(f"/api/musicas/{m['id']}/palco").json()
    assert palco["letra"]["estimada"] and palco["letra"]["linhas"][1]["palavras"][1][0] == "coração"

    assert app.c.post("/api/pc/tarefa", json={"nome": "PC"}).status_code == 401
    t = app.c.post("/api/pc/tarefa", json={"nome": "PC", "gpu": "RTX", "espera": 0}, headers=PC).json()
    assert t["tipo"] == "completa" and len(t["letra"]["linhas"]) == 3
    assert app.c.post("/api/pc/tarefa", json={"nome": "PC2", "espera": 0}, headers=PC).status_code == 204
    assert app.c.get(f"/api/pc/tarefa/{t['id']}/original.flac", headers=PC).content[:4] == b"fLaC"
    app.c.post(f"/api/pc/tarefa/{t['id']}/andamento", json={"etapa": "Separando a voz", "progresso": 0.5}, headers=PC)
    assert ana.get(f"/api/eventos/{ev}/estado").json()["fila"][0]["dados"]["progresso"] == 0.5
    letra = {"fonte": "LRCLIB", "certeza": 0.8, "estimada": False, "linhas": [{"ini": 1, "fim": 2, "certeza": 0.8, "palavras": [["Lua", 1, 2]]}]}
    r = app.c.post(f"/api/pc/tarefa/{t['id']}/pronto", headers=PC,
                   data={"resultado": json.dumps({"letra": letra, "lingua": "pt", "notas": {"notas": [[1, 2, 60]]}})},
                   files={"voz": flac(), "instrumental": flac()})
    assert r.status_code == 200, r.text
    m = adm.get(f"/api/musicas/{m['id']}").json()
    assert (m["estado"], m["separada"], m["tem_notas"], m["certeza"]) == ("pronta", 1, 1, 0.8)
    assert adm.get(f"/midia/{m['id']}/voz.ogg", headers={"Range": "bytes=0-3"}).content == b"OggS"
    assert ana.get(f"/midia/{m['id']}/voz.ogg").status_code == 404  # convidado não leva os arquivos
    assert ana.get(f"/midia/{m['id']}/capa.jpg").status_code == 200

    # letra nova: só realinha, sem separar de novo
    assert adm.put(f"/api/musicas/{m['id']}/letra", json={"texto": "Outra letra\naqui"}).status_code == 200
    t = app.c.post("/api/pc/tarefa", json={"nome": "PC", "espera": 0}, headers=PC).json()
    assert t["tipo"] == "alinhar" and t["letra"]["fonte"] == "Colada"
    assert app.c.get(f"/api/pc/tarefa/{t['id']}/voz.flac", headers=PC).status_code == 200


def test_pc_que_some_devolve_a_tarefa(app, adm):
    p, b = app.state.preparo, app.state.banco
    (m,) = musicas_prontas(app, 1)
    p.enfileirar(m, "completa")
    for _ in range(3):
        t = p.pegar_tarefa("PC")
        assert t
        b.mudar("tarefas", t["id"], renovada=time.time() - 999)
        p.devolver_abandonadas()
    assert p.pegar_tarefa("PC") is None
    assert b.um("SELECT * FROM musicas")["estado"] == "erro" and b.um("SELECT * FROM musicas")["tocavel"]
    assert app.c.post(f"/api/pc/tarefa/{t['id']}/andamento", json={"etapa": "x", "progresso": 0}, headers=PC).status_code == 410


def test_rodizio(app, adm, evento, convidado):
    ev = evento["id"]
    ms = musicas_prontas(app, 8)
    ana, bia, cid = convidado("Ana"), convidado("Bia"), convidado("Cid")
    for c, m in ((ana, 0), (ana, 1), (ana, 2), (bia, 3), (bia, 4), (cid, 5)):
        assert pedir(c, ev, musica=ms[m]).status_code == 200
    assert nomes(adm, ev) == ["Ana", "Bia", "Cid", "Ana", "Bia", "Ana"]
    fila = adm.get(f"/api/eventos/{ev}/estado").json()["fila"]
    adm.patch(f"/api/eventos/{ev}/pedidos/{fila[5]['id']}", json={"posicao": 0})
    assert nomes(adm, ev) == ["Ana", "Ana", "Bia", "Cid", "Ana", "Bia"]
    # Ana já cantou: quem chega agora passa na frente das repetidas
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "chamar", "pedido": fila[0]["id"]})
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "terminou", "pedido": fila[0]["id"]})
    pedir(convidado("Duda"), ev, musica=ms[6])
    ordem = nomes(adm, ev)
    assert ordem.index("Duda") < len(ordem) - 1


def test_limites_do_convidado(app, adm, evento, convidado):
    ev = evento["id"]
    ms = musicas_prontas(app, 4)
    adm.patch(f"/api/eventos/{ev}", json={"max_por_pessoa": 2, "aprovar": True})
    ana, bia = convidado("Ana"), convidado("Bia")
    assert not pedir(ana, ev, musica=ms[0]).json()["pendente"]  # já está na biblioteca
    assert pedir(bia, ev, musica=ms[0]).status_code == 409  # repetida
    r = pedir(ana, ev, video="bbbbbbbbbbb", titulo="Lua").json()
    assert r["pendente"] and not app.state.banco.valor("SELECT COUNT(*) FROM musicas WHERE video='bbbbbbbbbbb'")
    assert pedir(ana, ev, musica=ms[1]).status_code == 409  # passou do limite
    assert bia.delete(f"/api/eventos/{ev}/pedidos/{r['id']}").status_code == 404
    assert ana.patch(f"/api/eventos/{ev}/pedidos/{r['id']}", json={"aprovar": True}).status_code == 403
    assert adm.patch(f"/api/eventos/{ev}/pedidos/{r['id']}", json={"aprovar": True}).status_code == 200
    assert app.state.banco.valor("SELECT COUNT(*) FROM musicas WHERE video='bbbbbbbbbbb'") == 1


def test_convidado_so_ve_o_proprio_evento(adm, evento, convidado, novo):
    outro = adm.post("/api/eventos", json={"nome": "Outra"}).json()["id"]
    ana = convidado("Ana")
    assert ana.get(f"/api/eventos/{outro}/estado").status_code == 404
    for rota in ("/api/eventos", "/api/sistema"):
        assert ana.get(rota).status_code == 403
        assert novo().get(rota).status_code == 401
    assert ana.get("/midia/1/..%2f..%2fcantoria.db").status_code == 404
    with pytest.raises(Exception), ana.websocket_connect(f"/ws/{outro}") as w:
        w.receive_json()


def test_bloqueado_sai_na_hora(adm, evento, convidado):
    ana = convidado("Ana")
    id = adm.get(f"/api/eventos/{evento['id']}/convidados").json()[0]["id"]
    adm.post(f"/api/convidados/{id}/bloquear")
    assert ana.get(f"/api/eventos/{evento['id']}/estado").status_code == 401


def test_forca_bruta_e_origem(novo):
    c = novo()
    assert c.post("/api/admin/entrar", json={"senha": "senha-de-teste"}, headers={"Origin": "https://mau.com"}).status_code == 403
    for _ in range(12):  # entrar certo em vários aparelhos não trava ninguém
        assert c.post("/api/admin/entrar", json={"senha": "senha-de-teste"}).status_code == 200
    s = [c.post("/api/admin/entrar", json={"senha": "x"}).status_code for _ in range(9)]
    assert s == [401] * 8 + [429]
    s = [c.get(f"/api/convite/ERRAD{i}").status_code for i in range(31)]
    assert s[-1] == 429 and s[0] == 404


def test_quem_erra_a_senha_pelo_tailscale_nao_trava_os_outros(novo):
    c = novo()

    def entrar(senha, de):
        cab = {"Tailscale-Funnel-Request": "?1", "X-Forwarded-For": de, "CF-Connecting-IP": "9.9.9.9"}
        return c.post("/api/admin/entrar", json={"senha": senha}, headers=cab).status_code

    # o começo da lista vem de quem visita: trocá-lo não dá tentativas novas
    assert [entrar("x", f"1.1.1.{i}, 200.0.0.1") for i in range(9)] == [401] * 8 + [429]
    assert entrar("senha-de-teste", "200.0.0.2") == 200


def test_tempo_real_e_controle(app, adm, evento, convidado):
    ev = evento["id"]
    (m, _) = musicas_prontas(app, 2)
    ana, bia = convidado("Ana"), convidado("Bia")
    p = pedir(ana, ev, musica=m).json()["id"]
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "chamar", "pedido": p})
    tom = {"acao": "tom", "valor": -2}
    assert ana.post(f"/api/eventos/{ev}/controle", json=tom).status_code == 409  # palco fechado
    # os sockets precisam do mesmo laço de eventos do servidor
    app.c.cookies = adm.cookies
    with app.c.websocket_connect(f"/ws/{ev}?palco=1") as w:
        assert w.receive_json()["fila"][0]["estado"] == "cantando"
        assert ana.post(f"/api/eventos/{ev}/controle", json={"acao": "pular"}).status_code == 403
        assert bia.post(f"/api/eventos/{ev}/controle", json=tom).status_code == 403
        w.send_json({"tipo": "tocando", "pedido": p, "tempo": 3, "duracao": 9, "tocando": True})
        assert w.receive_json()["tempo"] == 3
    r = adm.post(f"/api/eventos/{ev}/notas", json={"pedido": p, "nota": 91.24, "detalhes": {"afinacao": 90}}).json()
    assert r["posicao"] == 1
    def notas():
        return [n["nota"] for n in adm.get(f"/api/eventos/{ev}/estado").json()["notas"]]

    assert notas() == []  # o palco ainda faz suspense: o celular não conta antes
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "terminou", "pedido": p})
    assert notas() == [91]
    # palco recarregado no meio do suspense: quem já tem nota não canta de novo
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "chamar", "pedido": p})
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "devolver", "pedido": p})
    assert notas() == [91] and nomes(adm, ev) == []
    app.state.banco.fazer("UPDATE notas SET nota=91.2")  # dada por uma versão antiga, com vírgula
    assert notas() == [91]
    # o pedido apagado não leva a nota junto, nem com outra pessoa cantando
    outro = pedir(bia, ev, musica=m).json()["id"]
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "chamar", "pedido": outro})
    app.state.banco.fazer("DELETE FROM pedidos WHERE id=?", p)
    assert notas() == [91]


def test_celular_manda_so_a_altura_e_so_na_vez(app, adm, evento, convidado):
    ev = evento["id"]
    (m, _) = musicas_prontas(app, 2)
    ana, bia = convidado("Ana"), convidado("Bia")
    p = pedir(ana, ev, musica=m).json()["id"]
    adm.post(f"/api/eventos/{ev}/palco", json={"acao": "chamar", "pedido": p})
    canto = {"tipo": "canto", "t": 1000.5, "v": [[50, 61.2], [0, None]]}
    prova = {"tipo": "tocando", "pedido": p, "tempo": 7}

    def liga(cookies, fim=""):
        app.c.cookies = cookies
        return app.c.websocket_connect(f"/ws/{ev}{fim}")

    with liga(adm.cookies, "?palco=1") as palco, liga(ana.cookies) as wa, liga(bia.cookies) as wb:
        for w in (palco, wa, wb):
            assert w.receive_json()["tipo"] == "estado"
        wb.send_json(canto)  # não é a vez da Bia
        for ruim in ({"tipo": "canto", "t": 1, "v": "x"}, {"tipo": "canto", "t": 1, "v": [[0, 500]]}, {**canto, "v": []}, [1]):
            wa.send_json(ruim)
        wa.send_json(canto)
        assert palco.receive_json() == canto
        palco.send_json(prova)
        assert wa.receive_json()["tipo"] == "tocando"  # os convidados não recebem o canto dos outros
        assert wb.receive_json()["tipo"] == "tocando"


def test_video_ruim_explica_o_motivo(app, adm, evento):
    pedir(adm, evento["id"], video="zzzzzzzzzzz")
    m = esperar(lambda: next((x for x in adm.get("/api/musicas").json()["musicas"] if x["estado"] == "erro"), None))
    assert "não está disponível" in m["erro"]


def test_programa_do_pc_ja_vem_ligado(app, adm):
    import hashlib
    import io
    import zipfile

    from fastapi.testclient import TestClient

    anonimo = TestClient(app)
    assert anonimo.get("/api/sistema/cantoria-pc.zip").status_code == 401
    r = adm.get("/api/sistema/cantoria-pc.zip", headers={"host": "192.168.0.10:8420"})
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert json.loads(z.read("Cantoria/config.json")) == {"servidor": "http://192.168.0.10:8420", "chave": "chave-do-pc-de-teste"}
    assert z.read("Cantoria/Cantoria.bat").count(b"\r\n") == z.read("Cantoria/Cantoria.bat").count(b"\n") > 20

    assert anonimo.post("/api/pc/ola", json={"nome": "PC"}).status_code == 401
    assert anonimo.get("/api/pc/programa.zip").status_code == 401
    lista = anonimo.post("/api/pc/ola", json={"nome": "PC", "gpu": "placa"}, headers=PC).json()
    z = zipfile.ZipFile(io.BytesIO(anonimo.get("/api/pc/programa.zip", headers=PC).content))
    assert {n: hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()} == lista
    assert "config.json" not in lista
    assert adm.get("/api/sistema").json()["pcs"][0]["ligado"]

    adm.patch("/api/sistema", json={"endereco": "https://nas.ts.net"})
    assert anonimo.get("/api/sistema/cantoria-notebook.zip").status_code == 401
    r = adm.get("/api/sistema/cantoria-notebook.zip", headers={"host": "192.168.0.10:8420"})
    z = zipfile.ZipFile(io.BytesIO(r.content))
    ligacao = json.loads(z.read("Cantoria/config.json"))
    assert ligacao["so_palco"] and ligacao["servidor"] == "http://192.168.0.10:8420" and ligacao["publico"] == "https://nas.ts.net"
    assert "Cantoria/requirements-palco.txt" in z.namelist()


def test_notebook_confere_o_nas_e_nao_troca_o_endereco_da_rede(app, adm):
    import hmac

    from fastapi.testclient import TestClient

    anonimo, n = TestClient(app), "a" * 22
    assert anonimo.get("/api/pc/prova", params={"n": n}).json()["prova"] == hmac.new(b"chave-do-pc-de-teste", b"cantoria " + n.encode(), "sha256").hexdigest()
    assert anonimo.get("/api/pc/prova", params={"n": "x"}).status_code == 422
    assert anonimo.get("/api/pc/enderecos").status_code == 401
    anonimo.post("/api/pc/ola", json={"nome": "PC"}, headers=PC | {"host": "192.168.0.10:8420"})
    # pela internet, o endereço que chega é o público: não é o da rede de casa
    anonimo.post("/api/pc/ola", json={"nome": "Notebook"}, headers=PC | {"host": "nas.ts.net", "x-forwarded-proto": "https"})
    assert anonimo.get("/api/pc/enderecos", headers=PC | {"host": "192.168.0.10:8420"}).json() == {"rede": "http://192.168.0.10:8420", "publico": ""}
    assert not adm.get("/api/sistema").json()["pcs"]  # o notebook não prepara músicas


def test_anfitriao_adiciona_o_que_achou_na_busca(app, adm, convidado):
    v = adm.get("/api/youtube", params={"busca": "lua cheia"}).json()["videos"][0]
    corpo = {"videos": [{k: v[k] for k in ("video", "titulo", "canal")}]}
    assert convidado("Ana").post("/api/musicas", json=corpo).status_code == 403
    (id,) = adm.post("/api/musicas", json=corpo).json()["musicas"]
    m = adm.get(f"/api/musicas/{id}").json()
    assert (m["video"], m["titulo_video"]) == (v["video"], v["titulo"]) and m["titulo"] and m["artista"]  # já com nome, antes de baixar
    assert adm.post("/api/musicas", json=corpo).json()["musicas"] == [id]
    achado = next(x for x in adm.get("/api/youtube", params={"busca": "lua cheia"}).json()["videos"] if x["video"] == v["video"])
    assert achado["musica"] == id
    assert adm.post("/api/musicas", json={"videos": [{"video": "../fora"}]}).status_code == 422


def test_aberto_pelo_programa_do_pc_o_convite_usa_o_endereco_da_rede(app, adm):
    local = {"host": "127.0.0.1:8420"}
    chave = {"Authorization": f"Bearer {app.state.banco.ajuste('chave_pc')}"}
    onde = lambda: adm.get("/api/endereco", headers=local).json()  # noqa: E731
    assert onde() == {"endereco": "http://127.0.0.1:8420", "publico": ""}
    for host in ("192.168.0.10:8420", "127.0.0.1:8420"):  # o segundo não ensina nada
        assert adm.post("/api/pc/ola", json={"nome": "PC"}, headers=chave | {"host": host}).status_code == 200
    assert onde()["endereco"] == "http://192.168.0.10:8420"
    assert adm.get("/api/sistema", headers=local).json()["daqui"] == "http://192.168.0.10:8420"
    assert adm.get("/api/sistema", headers={"host": "nas.local:8420"}).json()["daqui"] == "http://nas.local:8420"
    adm.patch("/api/sistema", json={"endereco": "https://festa.ts.net"})
    assert onde() == {"endereco": "https://festa.ts.net", "publico": "https://festa.ts.net"}
