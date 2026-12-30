"""Ledger de playtest — escrita, leitura, tempo de decisão e resumo."""

import json

import pytest

from api import ledger
from api.ledger import (
    LEDGER_SCHEMA_VERSION,
    estimar_decisao_ms,
    ler_ledger,
    montar_linha,
    registrar_turno,
    resumir,
)


@pytest.mark.asyncio
async def test_uma_linha_por_turno_com_versao():
    await registrar_turno("sess-1", {"turno": 1})
    await registrar_turno("sess-1", {"turno": 2})
    linhas = ler_ledger("sess-1")
    assert [li["turno"] for li in linhas] == [1, 2]
    assert all(li["schema_version"] == LEDGER_SCHEMA_VERSION for li in linhas)


@pytest.mark.asyncio
async def test_falha_de_disco_nao_derruba_o_turno(monkeypatch):
    def _explode(*_a: object) -> None:
        raise OSError("disco cheio")

    monkeypatch.setattr(ledger, "_acrescentar", _explode)
    await registrar_turno("sess-1", {"turno": 1})  # não pode lançar


@pytest.mark.asyncio
async def test_linha_corrompida_e_pulada():
    await registrar_turno("sess-1", {"turno": 1})
    with (ledger._LEDGER_DIR / "sess-1.jsonl").open("a", encoding="utf-8") as f:
        f.write('{"turno": 2, "trunc\n')
    await registrar_turno("sess-1", {"turno": 3})
    assert [li["turno"] for li in ler_ledger("sess-1")] == [1, 3]


@pytest.mark.asyncio
async def test_id_malicioso_nao_sai_da_pasta():
    await registrar_turno("../../fora", {"turno": 1})
    assert [p.name for p in ledger._LEDGER_DIR.iterdir()] == ["fora.jsonl"]


def test_linha_nao_guarda_o_texto_do_jogador():
    linha = montar_linha(turno=1, texto_jogador="recuo e grito SEGREDO", hp=3)
    assert linha["recuou"] is True
    assert "SEGREDO" not in json.dumps(linha)


def test_decisao_desconta_a_fala_do_mestre():
    # 20s desde que o Mestre abriu a boca, 100 chars de fala (6,7s) → 13,3s pensando.
    assert estimar_decisao_ms(agora=120.0, inicio_fala=100.0, chars_fala=100) == 13_300
    # Interrompeu no meio da fala: decisão instantânea, não negativa.
    assert estimar_decisao_ms(agora=101.0, inicio_fala=100.0, chars_fala=900) == 0


def test_sem_decisao_quando_nao_ha_o_que_medir():
    assert estimar_decisao_ms(agora=5.0, inicio_fala=0.0, chars_fala=0) is None
    assert estimar_decisao_ms(agora=99.0, inicio_fala=1.0, chars_fala=0, idle=True) is None


def _l(decisao: int | None, hp: int, **extra: object) -> dict:
    return {"decisao_ms": decisao, "hp_inicio": hp, "hp_max": 30, "latencia_ms": 4000, **extra}


def test_resumo_separa_decisao_por_hp_e_ignora_rolagem_e_idle():
    r = resumir([
        _l(5_000, 30), _l(6_000, 28), _l(14_000, 9), _l(15_000, 15),
        _l(500, 9, so_rolagem=True),   # rolar o dado não é decidir
        _l(None, 9, idle=True),        # empurrão do frontend não é turno
    ])
    assert (r["decisao_ms_hp_alto"], r["decisao_ms_hp_baixo"]) == (5_500, 14_500)
    assert (r["amostras_hp_alto"], r["amostras_hp_baixo"]) == (2, 2)
    assert r["turnos"] == 5


def test_resumo_separa_decisao_por_contexto():
    r = resumir([
        _l(12_000, 30, contexto="combate"), _l(14_000, 9, contexto="combate"),
        _l(3_000, 30, contexto="social"),
        _l(500, 9, contexto="combate", so_rolagem=True),
        _l(None, 9, contexto="combate", idle=True),
        _l(99_000, 30),  # ledger antigo, sem o campo: não entra em nenhum
    ])
    assert (r["decisao_ms_combate"], r["amostras_combate"]) == (13_000, 2)
    assert (r["decisao_ms_social"], r["amostras_social"]) == (3_000, 1)
    assert (r["decisao_ms_exploracao"], r["amostras_exploracao"]) == (None, 0)


def test_contextos_do_resumo_sao_os_do_classificador():
    # Rótulo que o resumo não conhece sumiria da conta sem erro nenhum.
    from engine.authority.consequencia import MATRIZ_CONTEXTO

    assert set(ledger._CONTEXTOS) == set(MATRIZ_CONTEXTO)


def test_metrica_sem_amostra_e_none_e_nao_zero():
    r = resumir([_l(None, 30)])
    assert r["cache_pct"] is None
    assert r["decisao_ms_hp_baixo"] is None


def test_script_nao_conclui_com_amostra_curta():
    from scripts.resumo_playtest import leitura_camada_2

    assert "amostra curta" in leitura_camada_2(resumir([_l(5_000, 30), _l(9_000, 5)]))
    farta = [_l(5_000, 30)] * 5 + [_l(9_000, 5)] * 5
    assert "4.0s a mais" in leitura_camada_2(resumir(farta))
