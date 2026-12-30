"""Sinais de cautela na fala do jogador (instrumento da Camada 2)."""

import pytest

from engine.quality.comportamento import consultou_estado, gasto_defensivo, recuou


@pytest.mark.parametrize("fala", [
    "recuo devagar até a porta", "vou fugir daqui", "corro pra saída",
    "melhor sair daqui", "me afasto do dragão", "dou meia-volta",
])
def test_recuo(fala: str):
    assert recuou(fala)


@pytest.mark.parametrize("fala", [
    "ele foge e eu vou atrás", "corro pra cima dele", "ataco o capanga", "",
])
def test_nao_e_recuo(fala: str):
    assert not recuou(fala)


@pytest.mark.parametrize("fala", [
    "quanto de vida eu tenho?", "quantos slots me restam", "quantas poções eu tenho",
    "como estou de vida", "tô muito ferido",
])
def test_consulta(fala: str):
    assert consultou_estado(fala)


@pytest.mark.parametrize("fala", ["quanto custa a espada?", "quantos inimigos são?"])
def test_nao_e_consulta(fala: str):
    assert not consultou_estado(fala)


@pytest.mark.parametrize("fala", [
    "bebo a poção de cura", "uso uma pocao", "levanto o escudo", "me escondo atrás da mesa",
    "procuro cobertura",
])
def test_defesa(fala: str):
    assert gasto_defensivo(fala)


@pytest.mark.parametrize("fala", ["vendo a poção pro mercador", "quebro o escudo dele"])
def test_nao_e_defesa(fala: str):
    assert not gasto_defensivo(fala)
