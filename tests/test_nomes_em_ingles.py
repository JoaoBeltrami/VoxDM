"""
Magia e perícia têm nome em inglês em todo lugar; o português só entende a fala.

Por que existe: a tela de criação e a engine tinham cada uma sua lista de nomes PT.
    Das 124 magias da tela, 35 não resolviam e 2 viravam outra magia, sem erro
    nenhum no log. Decisão do Beltrami em 30/12/2026: 100% em inglês.
Armadilha: a paridade com o frontend é lida do .ts por regex; mudar o formato
    daquelas tabelas quebra o teste, e é pra quebrar mesmo.
"""

import ast
import re
from pathlib import Path

import pytest

from engine.alinhamento import alinhamentos, rotulo_para_eixos
from engine.authority.checks import bonus_de_check
from engine.chargen import PRIORIDADE_POR_CLASSE, hit_die, normalizar_classe
from engine.combat.intent import eh_teste_pericia, menciona_magia_ofensiva
from engine.combat.stats import parse_ficha
from engine.llm.extractor import _espelhos_do_jogador
from engine.llm.prompt_builder import montar_mensagens
from engine.magic.casting import detectar_conjuracao
from engine.magic.nomes_magia import (
    APELIDOS_LEGADOS,
    NOME_PT,
    _normalizar,
    canonizar_magia,
    canonizar_magias,
    magia_citada,
)
from engine.magic.resolucao import mecanica_da_magia, resolver_ataque_de_magia
from engine.magic.slot_tracker import detectar_descanso
from engine.magic.spell_list import SPELLS_POR_CLASSE
from engine.memory.working_memory import WorkingMemory
from engine.pericias import APELIDOS_PT, ATRIBUTO_DA_PERICIA, canonizar_pericia
from engine.persistence.save_envelope import _codificar, _decodificar
from engine.state.feature_uso import _NOME_EN, detectar_features, nomear_em_ingles
from engine.termos import (
    _TABELAS,
    ATRIBUTOS,
    BACKGROUNDS,
    CLASSES,
    CONDICOES,
    RACAS,
    SIGLAS,
    SUBCLASSES,
    em_ingles,
)
from engine.voice.tts import _aplicar_pronuncias, _get_dicionario

_RAIZ = Path(__file__).resolve().parent.parent
_SPELLS_TS = (_RAIZ / "frontend/lib/spells.ts").read_text(encoding="utf-8")
_PERICIAS_TS = (_RAIZ / "frontend/lib/pericias.ts").read_text(encoding="utf-8")
_DA_TELA = sorted(set(re.findall(
    r'nome_pt:\s*"([^"]+)",\s*nome_en:\s*"([^"]+)",\s*nivel:\s*(\d+)', _SPELLS_TS
)))
_DA_ENGINE = {e.nome_en: e for lista in SPELLS_POR_CLASSE.values() for e in lista}


def _tabela_ts(fonte: str, nome: str) -> dict[str, tuple[str, ...]]:
    corpo = fonte.split(f"export const {nome}", 1)[1].split("= {", 1)[1].split("\n};", 1)[0]
    return {
        k: tuple(re.findall(r'"([^"]+)"', v))
        for k, v in re.findall(r'^\s*"([^"]+)":\s*\[(.*)\],$', corpo, re.MULTILINE)
    }


# ── Frontend e engine falam da mesma magia ───────────────────────────────────


def test_a_tela_foi_lida():
    assert len(_DA_TELA) > 100


@pytest.mark.parametrize(("pt", "en", "nivel"), _DA_TELA)
def test_toda_magia_da_tela_resolve_na_engine(pt: str, en: str, nivel: str):
    """O bug original: nome que a tela oferecia e a engine não conhecia."""
    assert NOME_PT[en] == pt
    assert _DA_ENGINE[en].nivel == int(nivel)
    assert mecanica_da_magia(en) is not None
    assert mecanica_da_magia(pt) == mecanica_da_magia(en)


def test_apelidos_do_frontend_espelham_a_engine():
    assert _tabela_ts(_SPELLS_TS, "APELIDOS_LEGADOS") == APELIDOS_LEGADOS


def test_lista_da_engine_usa_o_nome_canonico():
    assert {en: e.nome_pt for en, e in _DA_ENGINE.items()} == NOME_PT


def test_nome_pt_aponta_pra_uma_magia_so():
    todos = [_normalizar(n) for n in NOME_PT.values()]
    todos += [_normalizar(n) for ns in APELIDOS_LEGADOS.values() for n in ns]
    assert len(todos) == len(set(todos))


# ── Ficha antiga continua abrindo ────────────────────────────────────────────


@pytest.mark.parametrize(("antigo", "en"), [
    ("Zombaria Viciosa", "Vicious Mockery"),
    ("Maldição Hex", "Hex"),
    ("Palavra de Cura", "Healing Word"),
    ("Crescimento de Espinhos", "Spike Growth"),
    ("explosao eldritch", "Eldritch Blast"),
])
def test_nome_salvo_em_portugues_vira_ingles(antigo: str, en: str):
    assert canonizar_magia(antigo) == en


def test_ficha_da_session_zero_antiga_nao_perde_magia():
    """A lista antiga da engine ligava 'Palavra de Cura' a Spare the Dying."""
    ficha = ["Palavra de Cura", "Guia", "Cura Menor"]
    assert canonizar_magias(ficha, "Clérigo") == [
        "Spare the Dying", "Guiding Bolt", "Healing Word",
    ]


def test_magia_de_homebrew_nao_some_da_ficha():
    assert canonizar_magias(["Bola de Fogo", "Sopro de Tharnvik"]) == [
        "Fireball", "Sopro de Tharnvik",
    ]


# ── O jogador fala como quiser ───────────────────────────────────────────────


@pytest.mark.parametrize("fala", [
    "conjuro Fireball no grupo", "lanço bola de fogo", "solto uma Bola de Fogo neles",
])
def test_fala_nos_dois_idiomas_da_o_mesmo_nome(fala: str):
    assert detectar_conjuracao(fala, ["Fireball"]) == "Fireball"
    assert menciona_magia_ofensiva(fala, ["Fireball"]) == "Fireball"


def test_apostrofo_perdido_na_transcricao():
    assert detectar_conjuracao("uso hunters mark nele", ["Hunter's Mark"]) == "Hunter's Mark"


@pytest.mark.parametrize(("fala", "ficha"), [
    ("arrombo a porta com o ombro", ["Knock"]),
    ("desperto assustado e olho em volta", ["Awaken"]),
    ("despedaço a cadeira", ["Shatter"]),
])
def test_verbo_comum_nao_vira_conjuracao(fala: str, ficha: list[str]):
    assert detectar_conjuracao(fala, ficha) is None


def test_slot_e_cobrado_se_o_mestre_escorregar_pro_portugues():
    assert magia_citada("Fireball", "A Fireball engole a sala.")
    assert magia_citada("Fireball", "A bola de fogo engole a sala.")
    assert not magia_citada("Fireball", "O velho balança a cabeça e nega.")
    assert not magia_citada("Cure Wounds", "Procure outro caminho.")


# ── O que o Mestre recebe sai em inglês ──────────────────────────────────────


def test_fato_da_engine_sai_em_ingles_mesmo_com_nome_pt():
    wm = WorkingMemory.nova_sessao("drevamor", "Drevamor", session_id="t", player_class="Bruxo")
    wm.entrar_combate()
    wm.registrar_inimigo("goblin", "Goblin", "intacto")
    wm.aplicar_stats_inimigo("goblin", ca=5, hp_max=20)
    r = resolver_ataque_de_magia(wm, "Explosão Eldritch", "goblin", d20=18)
    assert r is not None
    assert r["magia"] == "Eldritch Blast"
    assert "Eldritch Blast" in r["contexto"]


def test_prompt_nao_tem_nome_pt_de_magia():
    from engine.llm.types import ContextoMontado

    antigos = ["Bola de Fogo", "Riso Hilariante", "Mão Mágica"]
    wm = WorkingMemory.nova_sessao(
        "drevamor", "Drevamor", session_id="t", player_class="Mago",
        player_spells=antigos, skill_profs=["Arcanismo", "Percepção"],
    )
    ctx = ContextoMontado(
        working_memory=wm, chunks_semanticos=[], chunks_episodicos=[], chunks_regras=[],
        relacoes_grafo=[], secrets_visiveis=[], transcricao_atual="olho em volta",
        spells_conhecidas=antigos,
    )
    texto = str(montar_mensagens(ctx))
    for nome in ("Fireball", "Hideous Laughter", "Mage Hand", "Arcana", "Perception"):
        assert nome in texto
    for nome in (*antigos, "Arcanismo", "Percepção"):
        assert nome not in texto


# ── Perícias ─────────────────────────────────────────────────────────────────


def test_as_18_pericias_entendem_os_dois_idiomas():
    assert len(ATRIBUTO_DA_PERICIA) == 18
    for en, pts in APELIDOS_PT.items():
        for nome in (en, *pts):
            assert eh_teste_pericia(f"Role um teste ({nome}).") == en
            assert canonizar_pericia(nome) == en


def test_pericias_do_frontend_espelham_a_engine():
    assert _tabela_ts(_PERICIAS_TS, "APELIDOS_PT") == APELIDOS_PT
    for en, attr in ATRIBUTO_DA_PERICIA.items():
        assert f'"{en}": "{attr}_score"' in _PERICIAS_TS


def test_nenhuma_tela_guarda_lista_propria_em_portugues():
    """A FichaViva v2 nasceu com uma, e a proficiência sumiria sem erro nenhum."""
    antigos = {n for ns in APELIDOS_PT.values() for n in ns}
    antigos |= {n for ns in APELIDOS_LEGADOS.values() for n in ns if " " in n}
    achados = []
    for arquivo in (_RAIZ / "frontend").glob("[ach]*/**/*.ts*"):
        codigo = re.sub(r"//.*|/\*[\s\S]*?\*/", "", arquivo.read_text(encoding="utf-8"))
        achados += [(arquivo.name, n) for n in re.findall(r"""["']([^"'\n]+)["']""", codigo)
                    if n in antigos]
    assert achados == []


def test_parenteses_ganham_da_palavra_solta():
    fala = "Há uma velha história gravada em runas arcanas na pedra (Perception)."
    assert eh_teste_pericia(fala) == "Perception"


def test_arcana_adjetivo_nao_e_pedido():
    assert eh_teste_pericia("A energia arcana pulsa na parede.") is None
    assert eh_teste_pericia("Quero rolar arcana") == "Arcana"


def test_proficiencia_salva_em_portugues_ainda_soma():
    wm = WorkingMemory.nova_sessao("drevamor", "Drevamor", session_id="t")
    base = bonus_de_check(wm, "Stealth")
    wm.skill_profs = ["Furtividade"]
    com_prof = bonus_de_check(wm, "Stealth")
    assert base and com_prof
    assert com_prof[0] == base[0] + wm.prof_bonus


# ── Features e termos de mesa ────────────────────────────────────────────────

_CLASSES = ("Guerreiro", "Bárbaro", "Ladino", "Paladino", "Monge", "Mago")


def _features(classe: str) -> dict:
    wm = WorkingMemory.nova_sessao("drevamor", "Drevamor", session_id="t", player_class=classe,
                                   player_subclass="Mestre de Batalha")
    return wm.class_features


@pytest.mark.parametrize("classe", _CLASSES)
def test_feature_sai_em_ingles_e_tem_pronuncia(classe: str):
    falados = {t.lower() for t in _get_dicionario()}
    for fid, dados in _features(classe).items():
        assert dados["nome"] == _NOME_EN[fid]
        assert dados["nome"].lower() in falados


@pytest.mark.parametrize(("fala", "classe", "fid"), [
    ("vou usar Fúria", "Bárbaro", "rage"),
    ("uso Rage", "Bárbaro", "rage"),
    ("uso ataque furtivo", "Ladino", "sneak-attack"),
    ("uso a investida divina", "Paladino", "divine-smite"),
    ("uso imposição de mãos", "Paladino", "lay-on-hands"),
    ("vou usar recuperação arcana", "Mago", "arcane-recovery"),
])
def test_feature_dita_em_portugues_ainda_vale(fala: str, classe: str, fid: str):
    assert fid in detectar_features(fala, _features(classe))


def test_save_de_campanha_antigo_troca_o_nome_e_preserva_o_uso():
    antigo = {"rage": {"nome": "Fúria", "usos_atual": 1}, "bencao-da-vila": {"nome": "Bênção da Vila"}}
    assert nomear_em_ingles(antigo) == {
        "rage": {"nome": "Rage", "usos_atual": 1}, "bencao-da-vila": {"nome": "Bênção da Vila"},
    }


@pytest.mark.parametrize(("fala", "tipo"), [
    ("Vamos fazer um short rest.", "curto"), ("Quero um long rest", "longo"),
    ("[Short Rest — recupero um dado de vida]", "curto"),
    ("Faço um descanso curto.", "curto"), ("[Long Rest — descanso por 8 horas]", "longo"),
])
def test_descanso_vale_nos_dois_idiomas(fala: str, tipo: str):
    """"short rest" não restaurava nada: a engine só conhecia o português."""
    assert detectar_descanso(fala) == tipo


@pytest.mark.parametrize(("fala", "atributo"), [
    ("Faz um save de Destreza.", "Dexterity"), ("Role um DEX save!", "Dexterity"),
    ("Saving throw de Constituição.", "Constitution"), ("Save de FOR, agora.", "Strength"),
    ("Role uma salvaguarda de Sabedoria.", "Wisdom"),
    ("Um teste de resistência de Carisma.", "Charisma"),
])
def test_pedido_de_save_e_reconhecido(fala: str, atributo: str):
    assert eh_teste_pericia(fala) == atributo


def test_save_nao_confunde_verbo_nem_death_save():
    assert eh_teste_pericia("Se o save for bom, você escapa.") is None
    assert eh_teste_pericia("Role o death save. A força te abandona.") is None


# ── Voz ──────────────────────────────────────────────────────────────────────


def test_todo_nome_em_ingles_tem_pronuncia():
    falados = {t.lower() for t in _get_dicionario()}
    faltam = [n for n in (*NOME_PT, *ATRIBUTO_DA_PERICIA) if n.lower() not in falados]
    assert faltam == []


def test_pronuncia_nao_mexe_dentro_de_palavra():
    for frase in ("Coragem.", "Ele tropeça no porco.", "O bardo canta.", "A miragem some."):
        assert _aplicar_pronuncias(frase) == frase


def test_pronuncia_usa_o_nome_inteiro():
    assert _aplicar_pronuncias("Shield of Faith") == _get_dicionario()["Shield of Faith"]


# ── A engine trabalha em inglês; o português fica na borda ───────────────────

_FORM = (_RAIZ / "frontend/components/CharacterForm.tsx").read_text(encoding="utf-8")
# Só quem LÊ fala, texto do LLM ou dado antigo pode conhecer a palavra em PT.
_BORDA = {"termos.py", "chargen.py", "stats.py", "intent.py", "extractor.py", "retratos.py",
          "npc_statblocks.py", "alinhamento.py"}


def _ficha(**campos: object) -> WorkingMemory:
    return WorkingMemory.nova_sessao(
        session_id="t", location_id="x", location_nome="X", **campos)


def test_nenhuma_chave_de_regra_em_portugues_na_engine():
    proibidas = {pt for tabela in _TABELAS for pt, en in tabela.items() if pt != en}
    proibidas |= {pt.lower() for pt, en in CLASSES.items() if pt != en}
    # "Neutro" é o default de um save sem alinhamento, lido já com `em_ingles`.
    proibidas -= {"Neutro"}
    achados = []
    for pasta in ("engine", "api"):
        for arquivo in (_RAIZ / pasta).rglob("*.py"):
            if arquivo.name in _BORDA:
                continue
            achados += [
                (arquivo.name, no.lineno, no.value)
                for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8")))
                if isinstance(no, ast.Constant) and no.value in proibidas
            ]
    assert achados == []


def test_ficha_em_portugues_e_guardada_em_ingles():
    wm = _ficha(player_class="Bárbaro", player_race="Anão", player_background="Herói do Povo",
                player_subclass="Caminho do Berserker", save_profs=["FOR", "CON"])
    wm.player_conditions = ["Envenenado", "Prone", "Bênção da Vila"]
    assert (wm.player_class, wm.player_race) == ("Barbarian", "Dwarf")
    assert wm.player_background == "Folk Hero"
    assert wm.player_subclass == "Path of the Berserker"
    assert wm.save_profs == ["STR", "CON"]
    assert wm.player_conditions == ["Poisoned", "Prone", "Bênção da Vila"]
    assert "rage" in wm.class_features


def test_save_antigo_em_portugues_se_converte_ao_carregar():
    dados = _codificar(_ficha(player_class="Wizard", save_profs=["INT", "WIS"]).character)
    texto = repr(dados).replace("'Wizard'", "'Mago'").replace("'WIS'", "'SAB'")
    antigo = ast.literal_eval(texto)
    assert "'Mago'" in repr(antigo) and "'SAB'" in repr(antigo)
    personagem = _decodificar(antigo)
    assert personagem.player_class == "Wizard"
    assert personagem.save_profs == ["INT", "WIS"]


@pytest.mark.parametrize("pt", sorted(CLASSES))
def test_classe_vale_igual_nos_dois_idiomas(pt: str):
    en = CLASSES[pt]
    assert normalizar_classe(pt) == normalizar_classe(en.lower()) == en
    a, b = _ficha(player_class=pt, player_level=5), _ficha(player_class=en, player_level=5)
    assert hit_die(pt) == hit_die(en)
    for campo in ("spell_slots", "class_features", "player_inventory", "ca"):
        assert getattr(a, campo) == getattr(b, campo), campo


def test_ficha_de_monstro_le_os_dois_idiomas():
    """O bestiário já ingerido no Qdrant está em português e continua lá."""
    pt = parse_ficha("Guard. CA 16 | PV 11 (2d8). FOR 16 (+3) SAB 8 (-1). Ataques: Spear +3 (1d6+1)")
    en = parse_ficha("Guard. AC 16 | HP 11 (2d8). STR 16 (+3) WIS 8 (-1). Ataques: Spear +3 (1d6+1)")
    assert pt == en
    assert en.mod("wis") == en.mod("sab") == -1


def test_alinhamento_nos_dois_idiomas():
    for rotulo in alinhamentos():
        assert em_ingles(rotulo) == rotulo
        assert rotulo_para_eixos(rotulo) is not None
    assert rotulo_para_eixos("Leal e Mau") == rotulo_para_eixos("Lawful Evil")


def test_eco_da_classe_em_portugues_nao_vira_npc():
    """A ficha diz "Monk" e o Mestre narra "o monge": continua sendo o jogador."""
    assert {"monk", "monge", "monja", "anao"} <= _espelhos_do_jogador(
        _ficha(player_class="Monk", player_race="Dwarf"))


def test_tela_de_criacao_so_oferece_o_que_a_engine_conhece():
    def bloco(nome: str) -> set[str]:
        corpo = re.search(rf"const {nome}[^=]*= [\[{{](.*?)\n[\]}}];", _FORM, re.S)
        assert corpo, nome
        return set(re.findall(r'"([^"]+)"', corpo[1]))

    assert bloco("HIT_DICE") == set(PRIORIDADE_POR_CLASSE) == set(CLASSES.values())
    assert bloco("RACAS_DND") == set(RACAS.values())
    assert bloco("BACKGROUNDS_DND") == set(BACKGROUNDS.values())
    assert bloco("SUBCLASSES") == set(SUBCLASSES.values()) | {
        c for c in CLASSES.values() if f'"{c}":' in _FORM}
    assert bloco("CLASS_SAVES") == set(SIGLAS.values()) | set(CLASSES.values())


def test_condicao_detectada_na_tela_e_a_que_a_ficha_guarda():
    hook = (_RAIZ / "frontend/hooks/useGameSession.ts").read_text(encoding="utf-8")
    trecho = hook[hook.index("const CONDICOES_DETECTAR"):hook.index("function detectarCondicoes")]
    detectadas = set(re.findall(r'\["([^"]+)"', trecho))
    assert detectadas and detectadas <= set(CONDICOES.values())


def test_atributo_e_condicao_tem_pronuncia():
    falados = {t.lower() for t in _get_dicionario()}
    termos = (*ATRIBUTOS.values(), *CONDICOES.values(), *CLASSES.values())
    assert [t for t in termos if t.lower() not in falados] == []
