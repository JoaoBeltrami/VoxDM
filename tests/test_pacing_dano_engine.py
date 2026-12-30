"""PACING-CEGO-1 (30/12) — a tensão precisa enxergar o dano que a engine causa."""

import random
from unittest.mock import patch

import pytest

from api.turn_pipeline import aplicar_pos_turno
from engine.combat import orchestrator
from engine.memory.working_memory import WorkingMemory


def _wm(hp: int = 28) -> WorkingMemory:
    wm = WorkingMemory.nova_sessao("v", "V", "sess-pacing", player_hp=hp, player_hp_max=28)
    wm.entrar_combate()
    wm.registrar_inimigo("capanga", "Capanga", "intacto")
    wm.aplicar_stats_inimigo("capanga", 13, 30)
    return wm


def _golpe(wm: WorkingMemory, dano: int, acertou: bool = True) -> None:
    res = {"dano_total": dano, "ataques": [{"id": "capanga", "acertou": acertou, "critico": False}]}
    with patch.object(orchestrator, "resolver_turno_inimigos", return_value=res):
        orchestrator.executar_turno_inimigos(wm)


def test_golpe_da_engine_sobe_a_tensao_na_hora():
    wm = _wm()
    antes = wm.pacing_nivel
    _golpe(wm, 7)
    assert wm.pacing_nivel > antes
    assert wm.narrative.pico_pacing == wm.pacing_nivel


def test_golpe_forte_pesa_mais_que_arranhao():
    leve, forte = _wm(), _wm()
    _golpe(leve, 2)
    _golpe(forte, 14)
    assert forte.pacing_nivel > leve.pacing_nivel


def test_errar_nao_mexe_na_tensao():
    wm = _wm()
    antes = wm.pacing_nivel
    _golpe(wm, 0, acertou=False)
    assert wm.pacing_nivel == antes


def test_golpe_em_quem_esta_caido_e_tensao_maxima():
    """Não tira HP (já está a 0), mas é o momento mais perigoso da luta."""
    wm = _wm(hp=0)
    antes = wm.pacing_nivel
    _golpe(wm, 5)
    assert wm.pacing_nivel == pytest.approx(antes + 2.2)


def test_eco_do_modelo_nao_conta_duas_vezes():
    com_eco, sem_eco = _wm(), _wm()
    aplicar_pos_turno(com_eco, "ataco o capanga", "O capanga acerta. [DANO: -7 corte]",
                      engine_resolveu_turno=True)
    aplicar_pos_turno(sem_eco, "ataco o capanga", "O capanga acerta.",
                      engine_resolveu_turno=True)
    assert com_eco.pacing_nivel == sem_eco.pacing_nivel


def test_armadilha_narrada_continua_contando():
    """Fora do turno resolvido pela engine o `[DANO:]` vale, tira HP e assusta."""
    com, sem = _wm(), _wm()
    aplicar_pos_turno(com, "abro o baú", "O capanga ri: espinhos! [DANO: -4 armadilha]")
    aplicar_pos_turno(sem, "abro o baú", "O capanga ri: vazio.")
    assert com.player_hp == 24
    assert com.pacing_nivel > sem.pacing_nivel


def test_luta_de_verdade_esquenta_sem_grudar_no_teto():
    """O bug de 26/07 era o meter colado em 10. Dados reais, 100 lutas, 8 rodadas."""
    rng = random.Random(7)
    picos, no_teto, turnos = [], 0, 0
    for _ in range(100):
        wm = _wm()
        for _ in range(8):
            aplicar_pos_turno(wm, "ataco o capanga", "O capanga avança.")
            orchestrator.executar_turno_inimigos(wm, rng)
            turnos += 1
            no_teto += wm.pacing_nivel >= 9.9
            if wm.player_hp <= 0:
                break
        picos.append(wm.narrative.pico_pacing)
    picos.sort()
    assert picos[50] >= 6.0, "apanhar tem que esquentar a cena"
    assert no_teto / turnos < 0.05, "o meter não pode voltar a colar em 10"
