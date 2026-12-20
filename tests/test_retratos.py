"""Retratos por dados + fixos de módulo (engine/image/retratos.py)."""

import re
from pathlib import Path

import pytest

from engine.image import retratos as r

_RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _limpa_cache() -> None:
    r.retratos_fixos.cache_clear()


def test_prompt_usa_dados_em_ingles() -> None:
    p = r.montar_prompt_retrato(
        "Aldric", raca="Humano", genero="male", idade=50, aparencia_en="tired eyes"
    )
    assert "portrait of Aldric, aging human man" in p
    assert "tired eyes" in p
    assert p.endswith(r.ESTILO_RETRATO)


def test_prompt_sem_dados_cai_no_nome() -> None:
    assert r.montar_prompt_retrato("Kael") == f"fantasy RPG portrait of Kael, {r.ESTILO_RETRATO}"


def test_classe_e_raca_traduzidas_com_acento() -> None:
    p = r.montar_prompt_retrato("Vex", raca="Draconato", classe="Feiticeiro")
    assert "dragonborn sorcerer" in p


@pytest.mark.parametrize(("idade", "esperado"), [(12, "child"), (17, "teenage"), (26, "young"), (78, "elderly")])
def test_faixa_idade(idade: int, esperado: str) -> None:
    assert r.faixa_idade(idade) == esperado


def test_seed_paridade_historica() -> None:
    # Mesma conta que o backend sempre fez: rosto não muda de seed.
    import hashlib

    esperado = int(hashlib.sha1(b"aldric-drevasson").hexdigest()[:8], 16) % 100_000
    assert r.seed_retrato("aldric-drevasson") == esperado


def test_manifesto_valdrek_cobre_npcs_e_companions_do_modulo() -> None:
    import json

    modulo = json.loads((_RAIZ / "modulo_teste" / "modulo_teste_v1.2.json").read_text(encoding="utf-8"))
    ids = {n["id"] for n in modulo["npcs"]} | {c["id"] for c in modulo["companions"]}
    fixos = r.retratos_fixos()
    assert ids <= set(fixos), ids - set(fixos)
    for f in fixos.values():
        assert f.prompt.endswith(r.ESTILO_RETRATO)


def test_url_npc_fixo_vence_o_generico() -> None:
    url = r.url_retrato_npc("aldric-drevasson", "Aldric Drevasson")
    fixo = r.retratos_fixos()["aldric-drevasson"]
    assert url == r.url_de_fixo(fixo)
    assert "weary" in fixo.prompt


def test_url_npc_fixo_achado_pelo_seed_id_apos_rename() -> None:
    url = r.url_retrato_npc("o-lider", "O Líder", seed_id="aldric-drevasson")
    assert url == r.url_de_fixo(r.retratos_fixos()["aldric-drevasson"])


def test_url_npc_dinamico_usa_seed_do_id_original() -> None:
    url = r.url_retrato_npc("kael", "Kael", seed_id="monge-da-taverna")
    assert url.endswith(f"&seed={r.seed_retrato('monge-da-taverna')}")
    assert f"width={r.LARGURA_RETRATO}&height={r.ALTURA_RETRATO}" in url


def test_arquivo_local_vira_caminho_publico() -> None:
    fixo = r.RetratoFixo(npc_id="x", prompt="p", seed=1, arquivo="mod/x.jpg")
    assert r.url_de_fixo(fixo) == "/retratos/mod/x.jpg"


def test_manifesto_quebrado_nao_derruba(tmp_path: Path) -> None:
    ruim = tmp_path / "ruim.json"
    ruim.write_text("{nao e json", encoding="utf-8")
    assert r._ler_manifesto(ruim) == {}


def test_raca_nao_humana_ganha_descricao_visual() -> None:
    assert "grey stone-like skin" in r.montar_prompt_retrato("Halvard", raca="goliath")
    assert "pointed ears" not in r.montar_prompt_retrato("Ana", raca="humana")


def test_paridade_raca_visual_com_frontend() -> None:
    ts = (_RAIZ / "frontend" / "lib" / "retrato.ts").read_text(encoding="utf-8")
    for raca, visual in r.RACA_VISUAL.items():
        assert f'"{visual}"' in ts, raca


def test_paridade_com_frontend() -> None:
    """O frontend monta a MESMA URL pro NPC ainda não apresentado — estilo e
    dimensões têm que bater letra por letra, senão o rosto troca."""
    ts = (_RAIZ / "frontend" / "lib" / "retrato.ts").read_text(encoding="utf-8")
    estilo_ts = "".join(re.findall(r'"([^"]*)"', ts.split("const ESTILO_RETRATO =", 1)[1].split(";", 1)[0]))
    assert estilo_ts == r.ESTILO_RETRATO
    assert f"const LARGURA_RETRATO = {r.LARGURA_RETRATO};" in ts
    assert f"const ALTURA_RETRATO = {r.ALTURA_RETRATO};" in ts


@pytest.mark.asyncio
async def test_rota_fixos() -> None:
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from api.routes import retratos as rota

    app = FastAPI()
    app.include_router(rota.router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        resp = await c.get("/retratos/fixos")
    assert resp.status_code == 200
    assert "liiv" in resp.json()


@pytest.mark.asyncio
async def test_aparencia_extrai_e_cacheia() -> None:
    chamadas: list[list[dict[str, str]]] = []

    async def falso(msgs: list[dict[str, str]]) -> str:
        chamadas.append(msgs)
        return '"scar across left eye, white braided hair."\nextra'

    desc = "Cicatriz no olho esquerdo, trança branca. Odeia o pai."
    assert await r.extrair_aparencia_en(desc, falso) == "scar across left eye, white braided hair"
    assert await r.extrair_aparencia_en(desc, falso) == "scar across left eye, white braided hair"
    assert len(chamadas) == 1
    assert "NONE" in chamadas[0][0]["content"]


@pytest.mark.asyncio
async def test_aparencia_none_e_vazio() -> None:
    async def nada(_msgs: list[dict[str, str]]) -> str:
        return "NONE"

    assert await r.extrair_aparencia_en("Só quer vingança, sem descrição física.", nada) == ""
    assert await r.extrair_aparencia_en("   ", nada) == ""


def test_prompt_do_jogador_usa_todos_os_atributos() -> None:
    p = r.montar_prompt_retrato(
        "Vex", raca="Tiefling", classe="Bruxo", genero="feminino", idade=27,
        aparencia_en="scar across left eye, white braided hair",
    )
    assert "portrait of Vex, young tiefling woman warlock, tiefling with curved horns" in p
    assert "solid-colored eyes, scar across left eye, white braided hair" in p


def test_character_tem_campos_de_retrato() -> None:
    from engine.state.character import PlayerCharacter

    pc = PlayerCharacter()
    assert (pc.player_gender, pc.player_age, pc.player_appearance_en) == ("", None, "")
