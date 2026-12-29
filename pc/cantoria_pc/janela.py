"""A janela da Cantoria no PC. Ao fechar, continua na bandeja, ao lado do relógio.

    pythonw -m cantoria_pc.janela              abre a janela
    pythonw -m cantoria_pc.janela --bandeja    abre escondida (é assim que ela abre com o Windows)
    python  -m cantoria_pc.janela --atalhos    cria os atalhos (Cantoria.bat usa na instalação)
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from collections import deque
from pathlib import Path

import customtkinter as ctk

from . import atualizar, icone, motor, porta
from .mvsep import MODELOS as MVSEP

log = logging.getLogger("cantoria-pc")
CASA, WINDOWS = motor.CASA, sys.platform == "win32"
CONFIG, PORTA = CASA / "config.json", 47914
# (tema claro, tema escuro): as mesmas cores do site
FUNDO, LADO, SUAVE = ("#FFF0DC", "#07080F"), ("#F8E6CC", "#12131C"), ("#EFDAB9", "#252733")
TEXTO, FRACO, ERRO = ("#07080F", "#FFF0DC"), ("#5E564D", "#B5AC9F"), ("#B01E14", "#FF9D92")
FORTE, NO_FORTE, FORTE2 = ("#07080F", "#FF8F2B"), ("#FFF0DC", "#07080F"), ("#2B2D3A", "#FFA452")
FOCO = ("#1F4BFF", "#FFF0DC")


def rgb(c: str) -> tuple[int, int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


# -- Windows -----------------------------------------------------------------------------------------
def _lugares() -> dict[str, Path]:
    menu = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"
    return {"mesa": Path("mesa"), "menu": menu / "Cantoria PC.lnk", "inicio": menu / "Startup/Cantoria PC.lnk"}


def criar_atalho(onde: str, args: str = "") -> None:
    ico = CASA / "cantoria.ico"
    if not ico.is_file():
        icone.gravar_ico(ico)
    ps = ("$d=$env:C_ONDE; if($d -eq 'mesa'){$d=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Cantoria PC.lnk'};"
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($d);$s.TargetPath=$env:C_ALVO;$s.Arguments=$env:C_ARGS;"
          "$s.WorkingDirectory=$env:C_PASTA;$s.IconLocation=$env:C_ICO+',0';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=True, timeout=30,
                   creationflags=atualizar.ESCONDIDO,
                   env=os.environ | {"C_ONDE": str(_lugares()[onde]), "C_ALVO": str(Path(sys.executable).with_name("pythonw.exe")),
                                     "C_ARGS": f"-m cantoria_pc.janela {args}".strip(), "C_PASTA": str(CASA), "C_ICO": str(ico)})


def abre_com_o_windows() -> bool:
    return WINDOWS and _lugares()["inicio"].is_file()


def unica(ao_chamar, espera: float) -> socket.socket | None:
    """Uma janela por vez: a segunda só traz a primeira para a frente."""
    fim = time.monotonic() + espera
    while True:
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", PORTA))
            s.listen(2)
            break
        except OSError:
            s.close()
            if time.monotonic() < fim:
                time.sleep(0.5)
                continue
            try:
                socket.create_connection(("127.0.0.1", PORTA), 2).close()
            except OSError:
                pass
            return None

    s.settimeout(0.3)  # sem prazo, fechar não solta a porta, e a versão nova não consegue abrir

    def ouvir() -> None:
        while True:
            try:
                s.accept()[0].close()
            except TimeoutError:
                continue
            except OSError:
                return
            ao_chamar()

    threading.Thread(target=ouvir, daemon=True).start()
    return s


class Memoria(logging.Handler):
    """As últimas linhas do registro, para mostrar na janela."""

    def __init__(self):
        super().__init__()
        self.linhas, self.n = deque(maxlen=300), 0

    def emit(self, r: logging.LogRecord) -> None:
        self.linhas.append(self.format(r))
        self.n += 1


# -- janela ------------------------------------------------------------------------------------------
class Janela:
    def __init__(self, raiz: ctk.CTk, memoria: Memoria, escondida: bool):
        self.raiz, self.memoria = raiz, memoria
        self.so_palco = atualizar.so_palco()  # o notebook da festa
        self.motor = self.novo_motor()
        self.porta = porta.Porta(lambda: getattr(self.motor, "destino", "") or motor.ler_config(CONFIG).get("servidor", ""), sempre=self.so_palco)
        self.chamada = threading.Event()   # outra cópia ou a bandeja pediu para mostrar
        self.sair_pedido = threading.Event()
        self.reabrir: list[str] | None = None
        self.atualizando, self.avisou = False, False
        self.visto: dict = {}
        raiz.title("Cantoria")
        raiz.geometry("860x560")
        raiz.minsize(720, 480)
        raiz.configure(fg_color=FUNDO)
        raiz.protocol("WM_DELETE_WINDOW", self.fechar)
        if WINDOWS:
            ico = CASA / "cantoria.ico"
            if not ico.is_file():
                icone.gravar_ico(ico)
            raiz.after(250, lambda: raiz.iconbitmap(str(ico)))  # o CustomTkinter põe o dele logo ao abrir
        raiz.grid_columnconfigure(1, weight=1)
        raiz.grid_rowconfigure(0, weight=1)
        self.imagens: list = []
        self.lado = self.montar_lado()
        self.corpo = ctk.CTkFrame(raiz, fg_color=FUNDO, corner_radius=0)
        self.corpo.grid(row=0, column=1, sticky="nsew")
        self.telas = {"inicio": self.tela_inicio(), "ajustes": self.tela_ajustes(), "registro": self.tela_registro(),
                      "conectar": self.tela_conectar()}
        self.bandeja = self.montar_bandeja()
        c = motor.ler_config(CONFIG)
        if c.get("servidor") and c.get("chave"):
            self.ligar()
            self.mostrar("inicio")
        else:
            escondida = False
            self.mostrar("conectar")
        if escondida and self.bandeja:
            raiz.withdraw()
        self.passo()

    def novo_motor(self) -> motor.Motor:
        return (motor.SoPalco if self.so_palco else motor.Motor)(CONFIG, CASA / "modelos")

    # peças
    def fonte(self, tam: int = 14, forte: bool = False) -> ctk.CTkFont:
        return ctk.CTkFont("Segoe UI" if WINDOWS else None, tam, "bold" if forte else "normal")

    def texto(self, pai, t: str = "", tam: int = 14, forte: bool = False, cor=TEXTO, **k) -> ctk.CTkLabel:
        return ctk.CTkLabel(pai, text=t, font=self.fonte(tam, forte), text_color=cor, anchor="w", justify="left", **k)

    def figura(self, nome: str, cores=TEXTO, tam: int = 18) -> ctk.CTkImage:
        im = ctk.CTkImage(*(icone.desenho(nome, rgb(c), tam * 3) for c in cores), size=(tam, tam))
        self.imagens.append(im)
        return im

    def botao(self, pai, t: str, acao, forte: bool = False, figura: str = "", **k) -> ctk.CTkButton:
        cor = NO_FORTE if forte else TEXTO
        op = {"height": 44, "corner_radius": 12, "border_width": 2, "font": self.fonte(14, True), "text_color": cor,
              "fg_color": FORTE if forte else SUAVE, "hover_color": FORTE2 if forte else LADO, "border_color": FORTE if forte else SUAVE,
              "image": self.figura(figura, cor) if figura else None} | k
        b = ctk.CTkButton(pai, text=t, command=acao, **op)
        self.teclado(b, acao)
        return b

    def teclado(self, w, acao) -> None:
        """O CustomTkinter só atende o mouse: aqui entram Tab, Enter, espaço e a borda de foco."""
        w._canvas.configure(takefocus=1)
        for tecla in ("<Return>", "<space>"):
            w._canvas.bind(tecla, lambda _e: acao())
        normal = []
        opcao = "text_color" if isinstance(w, ctk.CTkSwitch) else "border_color"

        def entrou(_e) -> None:
            normal[:] = [w.cget(opcao)]
            w.configure(**{opcao: FOCO})

        def saiu(_e) -> None:
            if normal:
                w.configure(**{opcao: normal[0]})

        w._canvas.bind("<FocusIn>", entrou)
        w._canvas.bind("<FocusOut>", saiu)

    def campo(self, pai, **k) -> ctk.CTkEntry:
        e = ctk.CTkEntry(pai, height=44, corner_radius=12, border_width=2, fg_color=SUAVE, border_color=SUAVE, text_color=TEXTO,
                         placeholder_text_color=FRACO, font=self.fonte(14), **k)
        e.bind("<FocusIn>", lambda _e: e.configure(border_color=FOCO), add="+")
        e.bind("<FocusOut>", lambda _e: e.configure(border_color=SUAVE), add="+")
        return e

    def chave_liga(self, pai, t: str, ligada: bool, acao) -> ctk.CTkSwitch:
        s = ctk.CTkSwitch(pai, text=t, height=40, font=self.fonte(14), text_color=TEXTO, progress_color=("#1F4BFF", "#FF8F2B"),
                          fg_color=("#8C8377", "#5A5C6B"), button_color="#FFFFFF", button_hover_color="#FFFFFF",
                          switch_width=44, switch_height=24, command=lambda: acao(bool(s.get())))
        if ligada:
            s.select()
        self.teclado(s, s.toggle)
        s.pack(anchor="w")
        return s

    def so_se_precisar(self, f: ctk.CTkScrollableFrame) -> None:
        """Barra de rolagem só quando há o que rolar."""
        def ver(_e=None) -> None:
            cabe = f._parent_canvas.yview() == (0.0, 1.0)
            f._scrollbar.configure(button_color=FUNDO if cabe else SUAVE, button_hover_color=FUNDO if cabe else FRACO)

        for w in (f, f._parent_canvas):
            w.bind("<Configure>", lambda _e: f.after_idle(ver), add="+")

    # lateral
    def montar_lado(self) -> ctk.CTkFrame:
        f = ctk.CTkFrame(self.raiz, width=208, fg_color=LADO, corner_radius=0)
        f.grid(row=0, column=0, sticky="nsw")
        f.pack_propagate(False)
        logo = ctk.CTkFrame(f, fg_color="transparent")
        logo.pack(fill="x", padx=16, pady=(24, 24))
        im = ctk.CTkImage(icone.marca(96), size=(32, 32))
        self.imagens.append(im)
        ctk.CTkLabel(logo, text="", image=im).pack(side="left")
        self.texto(logo, "Cantoria", 18, True).pack(side="left", padx=(8, 0))
        self.abas = {}
        for nome, t in (("inicio", "Início"), ("ajustes", "Ajustes"), ("registro", "Registro")):
            b = self.botao(f, "  " + t, lambda n=nome: self.mostrar(n), figura=nome, anchor="w", fg_color="transparent",
                           border_color=LADO, hover_color=SUAVE)
            b.pack(fill="x", padx=8, pady=(0, 4))
            self.abas[nome] = b
        self.b_pausa = self.botao(f, "Pausar", self.pausar, figura="pausar")
        if not self.so_palco:  # nele, abrir a Cantoria é a ação principal da tela
            self.botao(f, "Abrir Cantoria", self.abrir_site, figura="abrir").pack(side="bottom", fill="x", padx=16, pady=(8, 24))
            self.b_pausa.pack(side="bottom", fill="x", padx=16)
        self.fig_pausa = {False: self.figura("pausar"), True: self.figura("continuar")}
        return f

    def mostrar(self, nome: str) -> None:
        self.tela = nome
        self.lado.grid_remove() if nome == "conectar" else self.lado.grid()
        for n, t in self.telas.items():
            t.pack(fill="both", expand=True) if n == nome else t.pack_forget()
        for n, b in self.abas.items():
            cor = SUAVE if n == nome else "transparent"
            b.configure(fg_color=cor, border_color=SUAVE if n == nome else LADO)
        if nome == "conectar":
            self.e_colar.focus()

    # início
    def tela_inicio(self) -> ctk.CTkFrame:
        f = ctk.CTkFrame(self.corpo, fg_color="transparent")
        self.esc = ctk.ScalingTracker.get_window_scaling(self.raiz)
        self.alto = int(176 * self.esc)
        self.palco = tk.Canvas(f, height=self.alto, bg="#07080F", highlightthickness=0)
        self.palco.pack(fill="x")
        from PIL import ImageTk

        self.arte = ImageTk.PhotoImage(icone.palco(int(390 * self.esc), self.alto, self.esc))
        self.i_arte = self.palco.create_image(0, 0, image=self.arte, anchor="ne")
        fam, px = "Segoe UI" if WINDOWS else "TkDefaultFont", lambda n: -int(n * self.esc)
        m = int(24 * self.esc)
        self.i_titulo = self.palco.create_text(m, int(40 * self.esc), anchor="nw", fill="#FFF0DC", font=(fam, px(28), "bold"))
        self.i_detalhe = self.palco.create_text(m, int(84 * self.esc), anchor="nw", fill="#FFF0DC", font=(fam, px(15)))
        self.i_trilho = self.palco.create_rectangle(0, 0, 0, 0, width=0, fill="#5A5C6B")
        self.i_barra = self.palco.create_rectangle(0, 0, 0, 0, width=0, fill="#FF8F2B")
        self.palco.bind("<Configure>", lambda _e: self.pintar(True))
        if self.so_palco:
            d = ctk.CTkFrame(f, fg_color="transparent")
            d.pack(fill="x", padx=24, pady=24)
            self.botao(d, "Abrir Cantoria", self.abrir_site, True, figura="abrir").pack(anchor="w")
            self.texto(d, "Antes da festa", 18, True).pack(anchor="w", pady=(32, 8))
            self.texto(d, "Em casa, abra o palco do evento e toque em Baixar músicas.").pack(anchor="w")
            self.texto(d, "Na festa", 18, True).pack(anchor="w", pady=(24, 8))
            self.texto(d, "Ligue o notebook na internet e na TV, e abra o palco por aqui.").pack(anchor="w")
            return f
        self.t_lista = self.texto(f, "Últimas músicas", 18, True)
        self.t_lista.pack(anchor="w", padx=24, pady=(24, 8))
        self.lista = ctk.CTkScrollableFrame(f, fg_color="transparent", corner_radius=0, scrollbar_button_color=SUAVE,
                                            scrollbar_button_hover_color=FRACO)
        self.lista.pack(fill="both", expand=True, padx=(16, 8), pady=(0, 8))
        self.so_se_precisar(self.lista)
        return f

    def situacao(self) -> tuple[str, str, float | None]:
        m = self.motor
        pc = f"{round(m.progresso * 100)}%"
        if self.atualizando:
            return "Atualizando", "A Cantoria reabre sozinha.", None
        if m.pausado and m.situacao in ("esperando", "trabalhando"):
            return "Em pausa", m.musica, m.progresso if m.musica else None
        return {
            "ligando": ("Ligando", "", None),
            "modelos": ("Baixando", f"{m.etapa} de modelos", m.progresso),
            "esperando": ("Esperando músicas", f"Usando {m.aparelho}", None) if not self.so_palco else (
                "Pronta para o palco", "Ligada ao NAS pela internet" if m.destino.startswith("https:") else "Ligada ao NAS pela rede de casa", None),
            "trabalhando": (m.musica, f"{m.etapa}, {pc}", m.progresso),
            "sem_nas": ("Sem contato com o NAS", "Nova tentativa a cada 10 segundos.", None),
            "recusada": ("O NAS recusou a chave", "", None),
            "erro": ("Algo deu errado", m.erro, None),
        }[m.situacao]

    def cortar(self, item: int, t: str, largura: int) -> None:
        self.palco.itemconfigure(item, text=t)
        while len(t) > 4 and (cx := self.palco.bbox(item)) and cx[2] - cx[0] > largura:
            t = t[:-2].rstrip()
            self.palco.itemconfigure(item, text=t + "…")

    def pintar(self, tudo: bool = False) -> None:
        estado = self.situacao()
        if not tudo and self.visto.get("palco") == estado:
            return
        self.visto["palco"] = estado
        w, m, (titulo, detalhe, x) = self.palco.winfo_width(), int(24 * self.esc), estado
        self.palco.coords(self.i_arte, w, 0)
        livre = max(int(260 * self.esc), w - m - int(350 * self.esc))
        self.cortar(self.i_titulo, titulo, livre)
        self.cortar(self.i_detalhe, detalhe, livre)
        y, h = int(128 * self.esc), max(4, int(6 * self.esc))
        for i in (self.i_trilho, self.i_barra):
            self.palco.itemconfigure(i, state="hidden" if x is None else "normal")
        self.palco.coords(self.i_trilho, m, y, m + livre, y + h)
        self.palco.coords(self.i_barra, m, y, m + int(livre * (x or 0)), y + h)

    def pintar_lista(self) -> None:
        if self.so_palco or self.visto.get("lista") is self.motor.feitas:
            return
        self.visto["lista"] = self.motor.feitas
        for w in self.lista.winfo_children():
            w.destroy()
        if not self.motor.feitas:
            self.texto(self.lista, "Nenhuma música preparada ainda.", cor=FRACO).pack(anchor="w", padx=8)
        for x in self.motor.feitas[:30]:
            l = ctk.CTkFrame(self.lista, fg_color="transparent")
            l.pack(fill="x", padx=8, pady=(0, 12))
            lado = ctk.CTkFrame(l, fg_color="transparent")
            lado.pack(side="right", padx=(16, 0))
            if x.get("onde"):
                self.texto(lado, f"Separada no {x['onde']}", 13, cor=FRACO, height=20).pack(anchor="e")
            if aviso := x["aviso"] or ("O MVSep não atendeu" if x.get("recusa") else ""):
                self.texto(lado, aviso, 13, cor=ERRO, height=18).pack(anchor="e")
            self.texto(l, x["titulo"], 15, True, height=20).pack(anchor="w")
            self.texto(l, x["artista"], 13, cor=FRACO, height=18).pack(anchor="w")

    # ajustes
    def secao(self, pai, t: str) -> ctk.CTkFrame:
        self.texto(pai, t, 16, True).pack(anchor="w", pady=(24, 8))
        f = ctk.CTkFrame(pai, fg_color="transparent")
        f.pack(fill="x")
        return f

    def tela_ajustes(self) -> ctk.CTkScrollableFrame:
        f = ctk.CTkScrollableFrame(self.corpo, fg_color="transparent", corner_radius=0, scrollbar_button_color=SUAVE,
                                   scrollbar_button_hover_color=FRACO)
        c = motor.ler_config(CONFIG)
        d = ctk.CTkFrame(f, fg_color="transparent")
        d.pack(fill="both", expand=True, padx=(20, 16), pady=(18, 24))
        self.texto(d, "Ajustes", 28, True).pack(anchor="w")
        s = self.secao(d, "Este notebook" if self.so_palco else "Este PC")
        self.s_inicio = self.chave_liga(s, "Abrir com o Windows, na bandeja", abre_com_o_windows(), self.mudar_inicio)
        if not self.so_palco:
            self.ajustes_do_preparo(d, s, c)
        self.so_se_precisar(f)
        s = self.secao(d, "NAS")
        self.t_nas = self.texto(s, c.get("servidor", ""))
        self.t_nas.pack(anchor="w", pady=(0, 8))
        self.botao(s, "Trocar NAS", lambda: self.mostrar("conectar")).pack(anchor="w")
        self.t_ajustes = self.texto(d, "", 13, cor=ERRO)
        self.t_ajustes.pack(anchor="w", pady=(8, 0))
        return f

    def ajustes_do_preparo(self, d, s, c: dict) -> None:
        self.chave_liga(s, "Usar a placa de vídeo", not c.get("sem_gpu"), lambda v: self.mudar(sem_gpu=not v))
        s = self.secao(d, "Separação da voz")
        self.chave_liga(s, "Caprichar no instrumental", not c.get("rapido"), lambda v: self.mudar(rapido=not v))
        self.texto(s, "Mantém melhor os instrumentos. Sem placa de vídeo, passa de 10 minutos por música.", 13, cor=FRACO).pack(anchor="w", pady=(0, 12))
        self.chave_liga(s, "Usar o MVSep", bool(c.get("mvsep")), self.mudar_mvsep)
        self.f_mvsep = ctk.CTkFrame(s, fg_color="transparent")
        self.texto(self.f_mvsep, "A música sai da sua casa, sem o título. O MVSep foi invadido em outubro de 2026:\nuse nele uma senha exclusiva.",
                   13, cor=FRACO).pack(anchor="w", pady=(0, 12))
        l = ctk.CTkFrame(self.f_mvsep, fg_color="transparent")
        l.pack(fill="x")
        self.texto(l, "Chave do MVSep", 13).pack(anchor="w")
        self.e_mvsep = self.campo(l, show="•", width=300)
        self.e_mvsep.insert(0, (c.get("mvsep") or {}).get("chave", ""))
        self.e_mvsep.pack(side="left")
        self.botao(l, "Salvar chave", self.salvar_mvsep, True).pack(side="left", padx=8)
        self.botao(l, "Pegar chave", lambda: webbrowser.open("https://mvsep.com/user-api")).pack(side="left")
        self.t_mvsep = self.texto(self.f_mvsep, "", 13, cor=FRACO)
        self.t_mvsep.pack(anchor="w", pady=(4, 0))
        if c.get("mvsep"):
            self.f_mvsep.pack(fill="x")

    def mudar(self, **k) -> None:
        c = motor.ler_config(CONFIG) | k
        motor.gravar_config(CONFIG, {x: v for x, v in c.items() if v not in (None, False)})
        self.motor.recarregar = True

    def mudar_inicio(self, v: bool) -> None:
        self.t_ajustes.configure(text="")
        try:
            criar_atalho("inicio", "--bandeja") if v else _lugares()["inicio"].unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("Atalho: %s", e)
            self.t_ajustes.configure(text="O Windows não deixou mudar isso.")
            self.s_inicio.deselect() if v else self.s_inicio.select()

    def mudar_mvsep(self, v: bool) -> None:
        self.t_mvsep.configure(text="")
        if v:
            self.f_mvsep.pack(fill="x")
            self.e_mvsep.focus()
        else:
            self.f_mvsep.pack_forget()
            self.mudar(mvsep=None)

    def salvar_mvsep(self) -> None:
        chave = self.e_mvsep.get().strip()
        if not chave:
            return self.t_mvsep.configure(text="Cole a chave antes de salvar.", text_color=ERRO)
        antes = (motor.ler_config(CONFIG).get("mvsep") or {}).get("modelo")
        self.mudar(mvsep={"chave": chave, "modelo": antes if antes in MVSEP else next(iter(MVSEP))})
        self.t_mvsep.configure(text="Chave salva. Vale a partir da próxima música.", text_color=FRACO)

    # registro
    def tela_registro(self) -> ctk.CTkFrame:
        f = ctk.CTkFrame(self.corpo, fg_color="transparent")
        topo = ctk.CTkFrame(f, fg_color="transparent")
        topo.pack(fill="x", padx=24, pady=(24, 16))
        self.texto(topo, "Registro", 28, True).pack(side="left")
        self.b_copiar = self.botao(topo, "Copiar registro", self.copiar, width=168)
        self.b_copiar.pack(side="right")
        self.caixa = ctk.CTkTextbox(f, fg_color=SUAVE, text_color=TEXTO, corner_radius=12, wrap="word",
                                    font=ctk.CTkFont("Consolas" if WINDOWS else None, 13), state="disabled")
        self.caixa.pack(fill="both", expand=True, padx=24, pady=(0, 24))
        return f

    def copiar(self) -> None:
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append("\n".join(self.memoria.linhas))
        self.b_copiar.configure(text="Registro copiado")
        self.raiz.after(1800, lambda: self.b_copiar.configure(text="Copiar registro"))

    # conectar
    def tela_conectar(self) -> ctk.CTkFrame:
        f = ctk.CTkFrame(self.corpo, fg_color="transparent")
        d = ctk.CTkFrame(f, fg_color="transparent")
        d.place(relx=0.5, rely=0.45, anchor="center")
        self.texto(d, "Conexão com o NAS", 28, True).pack(anchor="w")
        self.texto(d, "No site da Cantoria, abra Ajustes e toque em Copiar dados de conexão.", cor=FRACO).pack(anchor="w", pady=(4, 24))
        self.texto(d, "Dados de conexão", 13).pack(anchor="w")
        self.e_colar = self.campo(d, width=460)
        self.e_colar.pack(anchor="w", fill="x")
        self.e_colar.bind("<Return>", lambda _e: self.conectar())
        self.t_conectar = self.texto(d, "", 13, cor=ERRO)
        self.t_conectar.pack(anchor="w", pady=(4, 12))
        self.b_conectar = self.botao(d, "Conectar", self.conectar, True)
        self.b_conectar.pack(anchor="w", fill="x")
        self.b_voltar = self.botao(d, "Voltar", lambda: self.mostrar("ajustes"))
        return f

    def conectar(self) -> None:
        if self.b_conectar.cget("state") == "disabled":
            return
        dados = motor.entender(self.e_colar.get())
        if not dados:
            return self.t_conectar.configure(text="Isso não parece ser o texto copiado em Ajustes.")
        self.t_conectar.configure(text="")
        self.b_conectar.configure(state="disabled", text="Conectando")
        saida: list[str] = []
        threading.Thread(target=lambda: saida.append(motor.conferir(*dados)), daemon=True).start()

        def ver() -> None:
            if not saida:
                return self.raiz.after(100, ver)
            self.b_conectar.configure(state="normal", text="Conectar")
            if saida[0]:
                return self.t_conectar.configure(text=saida[0])
            motor.gravar_config(CONFIG, motor.ler_config(CONFIG) | {"servidor": dados[0], "chave": dados[1], "rede": "", "publico": ""})
            self.t_nas.configure(text=dados[0])
            if getattr(self, "fio", None) and self.fio.is_alive():  # já havia outro NAS: recomeça limpo
                self.reabrir = []
                return self.sair()
            self.motor = self.novo_motor()
            self.ligar()
            self.mostrar("inicio")

        ver()

    # vida
    def ligar(self) -> None:
        self.b_voltar.pack(anchor="w", fill="x", pady=(8, 0))
        self.fio = threading.Thread(target=self.motor.rodar, daemon=True)
        self.fio.start()

    def abrir_site(self) -> None:
        webbrowser.open(self.porta.endereco())

    def pausar(self) -> None:
        self.motor.pausado = not self.motor.pausado
        self.b_pausa.configure(text="Continuar" if self.motor.pausado else "Pausar", image=self.fig_pausa[self.motor.pausado])
        self.pintar()

    def passo(self) -> None:
        if self.chamada.is_set():
            self.chamada.clear()
            self.raiz.deiconify()
            self.raiz.lift()
            self.raiz.focus_force()
        if self.sair_pedido.is_set():
            return self.sair()
        if self.visto.get("pausa", False) != self.motor.pausado:
            self.visto["pausa"] = self.motor.pausado
            self.b_pausa.configure(text="Continuar" if self.motor.pausado else "Pausar", image=self.fig_pausa[self.motor.pausado])
        if self.motor.situacao == "recusada" and not self.visto.get("recusada"):
            self.visto["recusada"] = True
            self.b_voltar.pack_forget()
            self.t_conectar.configure(text="O NAS recusou a chave. Copie os dados de novo em Ajustes.")
            self.mostrar("conectar")
            self.chamada.set()
        elif self.motor.situacao != "recusada":
            self.visto["recusada"] = False
        self.pintar()
        self.pintar_lista()
        if self.tela == "registro" and self.visto.get("registro") != self.memoria.n:
            self.visto["registro"] = self.memoria.n
            no_fim = self.caixa.yview()[1] > 0.98
            self.caixa.configure(state="normal")
            self.caixa.delete("1.0", "end")
            self.caixa.insert("end", "\n".join(self.memoria.linhas))
            self.caixa.configure(state="disabled")
            if no_fim:
                self.caixa.see("end")
        self.pintar_bandeja()
        self.ver_versao()
        self.raiz.after(250, self.passo)

    def ver_versao(self) -> None:
        lista = self.motor.programa
        if self.atualizando or not lista or self.motor.situacao != "esperando" or self.visto.get("programa") == lista:
            return
        self.visto["programa"] = lista
        if not atualizar.mudaram(lista):
            return
        self.atualizando = True
        log.info("Chegou uma versão nova. Atualizando.")

        def fazer() -> None:
            try:
                with motor.cliente(motor.ler_config(CONFIG) | ({"servidor": self.motor.destino} if self.so_palco else {})) as h:
                    r = h.get("/api/pc/programa.zip")
                    r.raise_for_status()
                atualizar.instalar(r.content, lista)
                self.reabrir = [] if self.raiz.state() == "normal" else ["--bandeja"]
                self.sair_pedido.set()
            except Exception as e:
                log.warning("Não consegui atualizar: %s", e)
                self.atualizando = False

        threading.Thread(target=fazer, daemon=True).start()

    # bandeja
    def montar_bandeja(self):
        try:
            import pystray

            i = pystray.MenuItem
            b = pystray.Icon("cantoria", icone.marca(64), "Cantoria", pystray.Menu(
                i("Abrir janela", lambda: self.chamada.set(), default=True),
                i(lambda _: "Continuar" if self.motor.pausado else "Pausar", lambda: setattr(self.motor, "pausado", not self.motor.pausado),
                  visible=not self.so_palco),
                i("Abrir Cantoria", lambda: self.abrir_site()),
                pystray.Menu.SEPARATOR,
                i("Sair", lambda: self.sair_pedido.set())))
            b.run_detached()
            return b
        except Exception as e:
            log.warning("Sem bandeja neste computador: %s", e)
            return None

    def pintar_bandeja(self) -> None:
        if not self.bandeja:
            return
        m = self.motor
        cor = "pausado" if m.pausado else m.situacao
        if self.visto.get("cor") != cor:
            self.visto["cor"] = cor
            self.bandeja.icon = icone.marca(64, cor)
        titulo, detalhe, _ = self.situacao()
        dica = f"Cantoria: {titulo}" + (f"\n{detalhe}" if detalhe else "")
        if self.visto.get("dica") != dica:
            self.visto["dica"] = dica
            self.bandeja.title = dica[:120]

    def fechar(self) -> None:
        if not self.bandeja or self.tela == "conectar":
            return self.sair()
        self.raiz.withdraw()
        c = motor.ler_config(CONFIG)
        if not c.get("viu_bandeja"):
            motor.gravar_config(CONFIG, c | {"viu_bandeja": True})
            try:
                self.bandeja.notify(f"Ela continua {'ligada ao NAS' if self.so_palco else 'preparando músicas'}. Clique no ícone para abrir.", "Cantoria na bandeja")
            except Exception:
                pass

    def sair(self) -> None:
        if self.bandeja:
            self.bandeja.stop()
        self.raiz.quit()


def principal() -> None:
    os.chdir(CASA)
    if "--atalhos" in sys.argv:
        for onde, args in (("mesa", ""), ("menu", ""), ("inicio", "--bandeja")):
            if onde != "inicio" or not atualizar.so_palco():  # o notebook só abre quando for usar
                criar_atalho(onde, args)
        return
    memoria = Memoria()
    arquivo = logging.handlers.RotatingFileHandler(CASA / "cantoria.log", maxBytes=500_000, backupCount=1, encoding="utf8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%d/%m %H:%M:%S", handlers=[memoria, arquivo])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if sys.stdout is None:  # pythonw não tem terminal
        sys.stdout = sys.stderr = open(CASA / "cantoria.log", "a", encoding="utf8", buffering=1)
    janela: list[Janela] = []
    vez = unica(lambda: janela and janela[0].chamada.set(), 30 if "--espera" in sys.argv else 0)
    if not vez:
        return
    if WINDOWS:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Cantoria.PC")
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        if not atualizar.so_palco():
            k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)  # abaixo do normal: o PC continua leve
    ctk.set_appearance_mode(os.environ.get("CANTORIA_TEMA", "system"))
    raiz = ctk.CTk()
    janela.append(Janela(raiz, memoria, "--bandeja" in sys.argv))
    raiz.after(1500, atualizar.confirmar)
    raiz.mainloop()
    vez.close()
    janela[0].porta.fechar()
    if janela[0].reabrir is not None:
        raiz.withdraw()
        atualizar.reabrir(janela[0].reabrir)
    os._exit(0)


if __name__ == "__main__":
    principal()
