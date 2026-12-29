import hashlib
import io
import json
import threading
import time
import zipfile
from pathlib import Path

import httpx
import pytest

from cantoria_pc import atualizar, motor

CHAVE = "abcDEF-123_456789xyz"


@pytest.mark.parametrize("colado", [
    f"http://192.168.0.10:8420#{CHAVE}", f"  http://192.168.0.10:8420/#{CHAVE}\n", f"http://192.168.0.10:8420\n{CHAVE}"])
def test_entende_o_que_foi_colado(colado):
    assert motor.entender(colado) == ("http://192.168.0.10:8420", CHAVE)


@pytest.mark.parametrize("colado", ["", "http://192.168.0.10:8420", CHAVE, "oi", "http://192.168.0.10:8420#curta"])
def test_recusa_o_que_nao_serve(colado):
    assert motor.entender(colado) is None


def test_config_estragada_nao_derruba(tmp_path):
    f = tmp_path / "config.json"
    assert motor.ler_config(f) == {}
    f.write_text("{quebrou")
    assert motor.ler_config(f) == {}
    motor.gravar_config(f, {"servidor": "x", "nome": "João"})
    assert motor.ler_config(f)["nome"] == "João"


def nas(**arquivos):
    b = {n.replace("__", "/") + ".py": v.encode() for n, v in arquivos.items()}
    s = io.BytesIO()
    with zipfile.ZipFile(s, "w") as z:
        for n, x in b.items():
            z.writestr(n, x)
    return s.getvalue(), {n: hashlib.sha256(x).hexdigest() for n, x in b.items()}


@pytest.fixture
def casa(tmp_path):
    (tmp_path / "cantoria_pc").mkdir()
    (tmp_path / "cantoria_pc/janela.py").write_text("v = 1")
    (tmp_path / "config.json").write_text("{}")
    return tmp_path


def test_atualiza_e_volta(casa):
    z, lista = nas(cantoria_pc__janela="v = 2", cantoria_pc__novo="x = 1")
    assert sorted(atualizar.mudaram(lista, casa)) == ["cantoria_pc/janela.py", "cantoria_pc/novo.py"]
    atualizar.instalar(z, lista, casa)
    assert (casa / "cantoria_pc/janela.py").read_text() == "v = 2" and atualizar.mudaram(lista, casa) == []
    atualizar.voltar(casa)
    assert (casa / "cantoria_pc/janela.py").read_text() == "v = 1" and not (casa / "cantoria_pc/novo.py").exists()
    assert atualizar.mudaram(lista, casa) == []  # não tenta de novo a versão que não abriu
    assert atualizar.mudaram(nas(cantoria_pc__janela="v = 3")[1], casa)


def test_versao_quebrada_nem_entra(casa):
    z, lista = nas(cantoria_pc__janela="def (")
    with pytest.raises(SyntaxError):
        atualizar.instalar(z, lista, casa)
    z, _ = nas(cantoria_pc__janela="v = 9")
    with pytest.raises(RuntimeError):
        atualizar.instalar(z, nas(cantoria_pc__janela="v = 2")[1], casa)
    assert (casa / "cantoria_pc/janela.py").read_text() == "v = 1"


@pytest.mark.parametrize("nome", ["../fora.py", "config.json", "cantoria_pc/../../x.py", "C:/x.py", "cantoria_pc\\x.py"])
def test_nome_estranho_e_ignorado(casa, nome):
    assert atualizar.mudaram({"cantoria_pc/janela.py": "0", nome: "0"}, casa) == []


def test_reabrir_volta_se_a_nova_nao_abre(casa):
    """A nova fecha com erro: a anterior volta e é ela que abre."""
    (casa / "cantoria_pc/__init__.py").write_text("")
    (casa / "cantoria_pc/janela.py").write_text("open('abriu', 'w').write('1')")
    z, lista = nas(cantoria_pc__janela="raise SystemExit(1)")
    atualizar.instalar(z, lista, casa)
    atualizar.reabrir([], casa, 20)
    fim = time.time() + 10
    while not (casa / "abriu").exists() and time.time() < fim:
        time.sleep(0.1)
    assert (casa / "abriu").exists() and json.loads((casa / ".atualizacao/estado.json").read_text())["ruim"]


class Oficina:
    aparelho = "processador"

    def so_letra(self, _voz, _letra, avisar):
        for i in range(20):
            avisar("Sincronizando a letra", i / 20)
            time.sleep(0.05)
        return {"letra": None, "lingua": "pt", "notas": []}


@pytest.fixture
def ligado(tmp_path, monkeypatch):
    """Um NAS de mentira com uma tarefa na fila."""
    pedidos, tarefas = [], [{"id": 7, "tipo": "letra", "titulo": "Lua Cheia", "artista": "Banda Maré", "letra": None}]

    def responder(r: httpx.Request) -> httpx.Response:
        pedidos.append(r.url.path)
        if r.headers["authorization"] != f"Bearer {CHAVE}":
            return httpx.Response(401)
        if r.url.path == "/api/pc/tarefa":
            time.sleep(0.05)
            return httpx.Response(200, json=tarefas.pop()) if tarefas else httpx.Response(204)
        return httpx.Response(200, json={})

    monkeypatch.setattr(motor, "cliente", lambda c: httpx.Client(
        base_url=c["servidor"], headers={"Authorization": f"Bearer {c['chave']}"}, transport=httpx.MockTransport(responder)))
    monkeypatch.setattr(motor.Motor, "baixar", lambda *_: None)
    monkeypatch.setattr(motor.Motor, "baixar_modelos", lambda *_: None)

    def montar(self):
        self.recarregar, self.of, self.oferta, self.aparelho = False, Oficina(), {"nome": "PC"}, "processador"

    monkeypatch.setattr(motor.Motor, "montar", montar)
    motor.gravar_config(tmp_path / "config.json", {"servidor": "http://nas", "chave": CHAVE})
    return tmp_path / "config.json", pedidos


def ate(f, s=5):
    fim = time.time() + s
    while time.time() < fim:
        if f():
            return True
        time.sleep(0.02)
    return False


def test_pausa_no_meio_e_continua(ligado):
    config, pedidos = ligado
    m = motor.Motor(config, Path("."))
    threading.Thread(target=m.rodar, daemon=True).start()
    assert ate(lambda: m.situacao == "trabalhando" and m.progresso > 0.1) and m.musica == "Lua Cheia"
    m.pausado = True
    time.sleep(0.2)
    parou = m.progresso
    time.sleep(0.4)
    assert m.progresso == parou and "/api/pc/tarefa/7/pronto" not in pedidos
    m.pausado = False
    assert ate(lambda: m.situacao == "esperando") and "/api/pc/tarefa/7/pronto" in pedidos
    assert m.feitas[0]["titulo"] == "Lua Cheia" and m.feitas[0]["aviso"] == "Sem letra"
    assert motor.Motor(config, Path(".")).feitas == m.feitas  # o histórico fica guardado


def test_marca_quem_separou_cada_musica(tmp_path):
    config = tmp_path / "config.json"
    antiga = lambda n: {"titulo": n, "artista": "Trio", "aviso": "", "quando": 1}  # noqa: E731
    (tmp_path / "historico.json").write_text(json.dumps([antiga(n) for n in ("A", "B", "C", "D: ao vivo")]), encoding="utf8")
    (tmp_path / "cantoria.log").write_text("""28/12 19:00:00  Cantoria PC 1.0, usando processador
28/12 19:00:01  A: ao vivo - Trio: começando (música inteira)
28/12 19:00:02  A - Trio: começando (música inteira)
28/12 19:01:00  A - Trio: pronta em 60 s. Letra: nenhuma
28/12 19:02:00  Cantoria PC 1.0, usando processador
28/12 19:02:00  A voz é separada pelo MVSep, com x.
28/12 19:03:00  B - Trio: começando (música inteira)
28/12 19:03:10  O MVSep não atendeu: o pedido foi recusado. Separando neste PC.
28/12 19:04:00  B - Trio: pronta em 60 s. Letra: nenhuma
28/12 19:05:00  D: ao vivo - Trio: começando (música inteira)
28/12 19:06:00  D: ao vivo - Trio: pronta em 60 s. Letra: LRCLIB, certeza 90%
28/12 19:07:00  D: ao vivo - Trio: começando (só a letra)
28/12 19:07:10  D: ao vivo - Trio: pronta em 10 s. Letra: Colada, certeza 90%
""", encoding="utf8")
    m = motor.Motor(config, tmp_path)
    assert [(x["onde"], x.get("recusa", False)) for x in m.feitas] == [("PC", False), ("PC", True), ("", False), ("MVSep", False)]
    m.anotar(antiga("D: ao vivo"), "", None)  # só a letra: continua valendo a separação de antes
    assert m.feitas[0]["onde"] == "MVSep"
    m.anotar(antiga("E"), "", "PC", True)
    assert motor.Motor(config, tmp_path).feitas[0] | {"quando": 0} == {**antiga("E"), "quando": 0, "onde": "PC", "recusa": True}


def test_chave_recusada(ligado):
    config, _ = ligado
    motor.gravar_config(config, {"servidor": "http://nas", "chave": "outra"})
    m = motor.Motor(config, Path("."))
    m.rodar()
    assert m.situacao == "recusada"
    assert "recusou" in motor.conferir("http://nas", "outra") and motor.conferir("http://nas", CHAVE) == ""


def test_fechar_solta_a_porta_para_a_versao_nova(monkeypatch):
    janela = pytest.importorskip("cantoria_pc.janela")
    monkeypatch.setattr(janela, "PORTA", 18421)
    chamou = threading.Event()
    primeira = janela.unica(chamou.set, 0)
    assert primeira and janela.unica(lambda: None, 0) is None and chamou.wait(2)
    primeira.close()
    segunda = janela.unica(lambda: None, 5)
    assert segunda
    segunda.close()
