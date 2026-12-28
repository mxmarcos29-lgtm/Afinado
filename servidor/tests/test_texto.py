import pytest

from cantoria import letras, youtube
from cantoria.titulos import parecidos, separar


@pytest.mark.parametrize(("titulo", "canal", "artista", "musica"), [
    ("Chitãozinho & Xororó - Evidências (Ao Vivo)", "Chitãozinho & Xororó", "Chitãozinho & Xororó", "Evidências"),
    ("Evidências - Chitãozinho e Xororó", "Chitãozinho e Xororó", "Chitãozinho e Xororó", "Evidências"),
    ("Legião Urbana - Tempo Perdido (Clipe Oficial)", "LegiaoUrbanaVEVO", "Legião Urbana", "Tempo Perdido"),
    ("Tempo Perdido", "Legião Urbana - Topic", "Legião Urbana", "Tempo Perdido"),
    ("Tim Maia - Não Quero Dinheiro (Só Quero Amar)", "Tim Maia", "Tim Maia", "Não Quero Dinheiro (Só Quero Amar)"),
    ("Marília Mendonça - Infiel - Vídeo Oficial do DVD", "Marília Mendonça", "Marília Mendonça", "Infiel"),
    ("Anitta - Envolver [Official Music Video]", "Anitta", "Anitta", "Envolver"),
    ("Jorge & Mateus - Pra Sempre Com Você (part. Fulano) [Vídeo Oficial]", "x", "Jorge & Mateus", "Pra Sempre Com Você"),
    ("Mamonas Assassinas - Pelados em Santos | Letra", "Letras", "Mamonas Assassinas", "Pelados em Santos"),
    ("Queen – Bohemian Rhapsody (Official Video Remastered)", "Queen Official", "Queen", "Bohemian Rhapsody"),
    ('"Ainda Bem"  Marisa Monte - Clipe Oficial', "MARISAMONTE", "Marisa Monte", "Ainda Bem"),
    ("Alceu Valença - Anunciação (com legenda)", "Morgana", "Alceu Valença", "Anunciação"),
    ("Leonardo, Eduardo Costa - Boate Azul (Cabaré)", "CabareVEVO", "Leonardo, Eduardo Costa", "Boate Azul (Cabaré)"),
])
def test_titulo_do_youtube(titulo, canal, artista, musica):
    assert separar(titulo, canal) == (artista, musica)


def test_acento_nao_atrapalha():
    assert parecidos("Coração de Estudante", "CORACAO DE ESTUDANTE") == 1


def test_lrc():
    ls = letras.ler("[ar:X]\n[offset:+500]\n[00:10.50][01:00.00]Não vá\n[00:12.00]\n[00:13]<00:13.1>São <00:13.5>João")
    assert [(l["t"], l["texto"]) for l in ls] == [(10.0, "Não vá"), (11.5, ""), (12.5, "São João"), (59.5, "Não vá")]


def test_letra_colada_abre_repeticoes():
    ls = letras.ler("[Refrão]\nVem dançar (2x)\n\nMeu bem, bis\nPonte:\nFim")
    assert [l["texto"] for l in ls] == ["Vem dançar", "Vem dançar", "Meu bem,", "Meu bem,", "Fim"]


def test_escolhe_a_letra_com_duracao_certa():
    def c(d, s=True):
        return {"trackName": "Evidências", "artistName": "Chitãozinho & Xororó", "duration": d, "syncedLyrics": "x" if s else None}
    n = lambda x: letras.nota(x, "Evidências", "Chitãozinho e Xororó", 280)  # noqa: E731
    assert n(c(281)) > n(c(300)) > n(c(400)) and n(c(281)) > n(c(281, False))
    assert letras.nota({"trackName": "Outra", "artistName": "Alguém", "syncedLyrics": "x", "duration": 280}, "Evidências", "Xororó", 280) < letras.ACEITAVEL


@pytest.mark.parametrize(("s", "id"), [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3", "dQw4w9WgXcQ"), ("https://youtu.be/dQw4w9WgXcQ?si=a", "dQw4w9WgXcQ"),
    ("https://music.youtube.com/watch?list=a&v=dQw4w9WgXcQ", "dQw4w9WgXcQ"), ("https://exemplo.com/a.mp3", None),
    ("--exec=rm", None), ("https://www.youtube.com/watch?v=curto", None),
])
def test_link(s, id):
    assert youtube.id_do_link(s) == id


def test_musica_antes_do_artista(monkeypatch):
    certo = [{"id": i, "trackName": "Pais e Filhos", "artistName": "Legião Urbana", "duration": 308 + i, "syncedLyrics": "[00:01.00]É preciso amar"} for i in range(3)]
    errado = [{"id": 9, "trackName": "Legião Urbana", "artistName": "Pais e Filhos", "duration": 309, "syncedLyrics": "[00:01.00]É preciso amar"}]
    monkeypatch.setattr(letras, "_pedir", lambda c, **q: certo if q.get("track_name") == "Pais e Filhos" else errado)
    c = letras.melhor("Legião Urbana", "Pais e Filhos", 309)
    assert (c["titulo"], c["artista"]) == ("Pais e Filhos", "Legião Urbana")
