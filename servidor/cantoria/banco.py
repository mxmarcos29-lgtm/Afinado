"""SQLite com uma conexão protegida por trava. Um evento caseiro não precisa de mais que isso."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ajustes (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS eventos (
  id INTEGER PRIMARY KEY, codigo TEXT UNIQUE NOT NULL, nome TEXT NOT NULL, data TEXT,
  estado TEXT NOT NULL DEFAULT 'aberto',           -- aberto | ao_vivo | encerrado
  max_por_pessoa INTEGER NOT NULL DEFAULT 5,
  aprovar INTEGER NOT NULL DEFAULT 0, rodizio INTEGER NOT NULL DEFAULT 1,
  criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS convidados (
  id INTEGER PRIMARY KEY, evento INTEGER NOT NULL REFERENCES eventos ON DELETE CASCADE,
  nome TEXT NOT NULL, bloqueado INTEGER NOT NULL DEFAULT 0, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessoes (
  ficha TEXT PRIMARY KEY, papel TEXT NOT NULL,     -- admin | convidado
  convidado INTEGER REFERENCES convidados ON DELETE CASCADE, visto REAL NOT NULL);
CREATE TABLE IF NOT EXISTS musicas (
  id INTEGER PRIMARY KEY, video TEXT UNIQUE NOT NULL, titulo TEXT NOT NULL,
  artista TEXT NOT NULL DEFAULT '', titulo_video TEXT NOT NULL DEFAULT '',
  canal TEXT NOT NULL DEFAULT '', duracao REAL NOT NULL DEFAULT 0,
  estado TEXT NOT NULL DEFAULT 'baixando',         -- baixando | letra | fila | processando | pronta | erro
  etapa TEXT NOT NULL DEFAULT '', progresso REAL NOT NULL DEFAULT 0, erro TEXT,
  tocavel INTEGER NOT NULL DEFAULT 0,              -- já dá para cantar com o áudio original
  separada INTEGER NOT NULL DEFAULT 0, tem_video INTEGER NOT NULL DEFAULT 0,
  tem_notas INTEGER NOT NULL DEFAULT 0,
  lingua TEXT NOT NULL DEFAULT 'pt', letra_fonte TEXT, certeza REAL,
  atraso REAL NOT NULL DEFAULT 0, ganho REAL NOT NULL DEFAULT 0, versao INTEGER NOT NULL DEFAULT 0,
  criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS pedidos (
  id INTEGER PRIMARY KEY, evento INTEGER NOT NULL REFERENCES eventos ON DELETE CASCADE,
  musica INTEGER REFERENCES musicas ON DELETE CASCADE,
  convidado INTEGER REFERENCES convidados ON DELETE SET NULL, cantor TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'espera',           -- pendente | espera | cantando | cantada | pulada
  ordem REAL NOT NULL, video TEXT, titulo TEXT, criado REAL NOT NULL);
CREATE INDEX IF NOT EXISTS pedidos_evento ON pedidos (evento, estado, ordem);
CREATE TABLE IF NOT EXISTS notas (
  id INTEGER PRIMARY KEY, evento INTEGER REFERENCES eventos ON DELETE CASCADE,
  pedido INTEGER REFERENCES pedidos ON DELETE SET NULL,
  musica INTEGER NOT NULL REFERENCES musicas ON DELETE CASCADE,
  cantor TEXT NOT NULL, nota REAL NOT NULL, detalhes TEXT NOT NULL, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tarefas (
  id INTEGER PRIMARY KEY, musica INTEGER NOT NULL REFERENCES musicas ON DELETE CASCADE,
  tipo TEXT NOT NULL,                              -- completa | alinhar
  estado TEXT NOT NULL DEFAULT 'espera',           -- espera | andando | feita | falhou
  prioridade INTEGER NOT NULL DEFAULT 0, tentativas INTEGER NOT NULL DEFAULT 0,
  pc TEXT, renovada REAL, criado REAL NOT NULL);
"""


class Banco:
    def __init__(self, caminho: Path | str):
        self._c = sqlite3.connect(caminho, check_same_thread=False, isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._t = threading.RLock()
        self._fundo = 0
        with self._t:
            self._c.execute("PRAGMA journal_mode=WAL")
            self._c.execute("PRAGMA foreign_keys=ON")
            self._c.executescript(ESQUEMA)

    @contextmanager
    def transacao(self):
        """Tudo ou nada. Pode ser aninhada: só a de fora grava."""
        with self._t:
            if self._fundo == 0:
                self._c.execute("BEGIN IMMEDIATE")
            self._fundo += 1
            try:
                yield self
            except BaseException:
                self._fundo -= 1
                if self._fundo == 0:
                    self._c.execute("ROLLBACK")
                raise
            self._fundo -= 1
            if self._fundo == 0:
                self._c.execute("COMMIT")

    def todos(self, sql: str, *a) -> list[dict]:
        with self._t:
            return [dict(x) for x in self._c.execute(sql, a)]

    def um(self, sql: str, *a) -> dict | None:
        with self._t:
            x = self._c.execute(sql, a).fetchone()
            return dict(x) if x else None

    def valor(self, sql: str, *a):
        x = self.um(sql, *a)
        return next(iter(x.values())) if x else None

    def fazer(self, sql: str, *a) -> sqlite3.Cursor:
        with self._t:
            return self._c.execute(sql, a)

    def inserir(self, tabela: str, **v) -> int:
        v.setdefault("criado", time.time())
        q = f"INSERT INTO {tabela} ({','.join(v)}) VALUES ({','.join('?' * len(v))})"
        return self.fazer(q, *v.values()).lastrowid

    def mudar(self, tabela: str, id: int, **v) -> None:
        if v:
            q = f"UPDATE {tabela} SET {','.join(f'{k}=?' for k in v)} WHERE id=?"
            self.fazer(q, *v.values(), id)

    def ajuste(self, chave: str, padrao=None):
        x = self.valor("SELECT valor FROM ajustes WHERE chave=?", chave)
        return padrao if x is None else json.loads(x)

    def ajustar(self, chave: str, valor) -> None:
        self.fazer(
            "INSERT INTO ajustes VALUES (?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
            chave, json.dumps(valor),
        )
