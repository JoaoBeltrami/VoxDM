"""
Regras de multiclasse do SRD 5.1 — pré-requisitos e o que se ganha.

Por que existe: o level up só oferecia +2 de atributo, e a decisão do Beltrami
    (29/07) foi "um simples pra própria classe e a opção de multiclasse". No
    intervalo de jogo real (nível 3 pra cima) o SRD dá POUCAS escolhas de feature
    — subclasse já foi escolhida na criação, Estilo de Luta é nível 1-2. O que
    existe em TODO level up é a opção de pegar um nível em outra classe. É aí que
    o level up passa a parecer D&D de verdade.
Dependências: apenas stdlib. Módulo PURO — não toca WorkingMemory.
Armadilha: o MODO padrão é "livre" (BG3), não o SRD. A decisão do Beltrami
    (29/07) foi "a regra de bg3 que é mais livre" — lá o pré-requisito de
    atributo não existe. Os dados do SRD continuam aqui e continuam corretos,
    mas viram INFORMAÇÃO ("o SRD pediria Inteligência 13"), não bloqueio. Quem
    quiser o gate original põe MULTICLASSE_MODO="estrito" no .env.
    No modo estrito, o requisito vale DOS DOIS LADOS — sair de Guerreiro e pegar
    Mago exige FOR ou DES 13 (origem) E INT 13 (destino). Cobrar só o destino é
    o erro clássico.

Exemplo:
    pode, nota = pode_multiclassar("Guerreiro", "Mago", {"int_score": 11})
    # modo livre   → (True,  ["o SRD pediria Inteligência 13 (tem 11)"])
    # modo estrito → (False, ["Mago exige Inteligência 13 (tem 11)"])
"""

from typing import Any

from config import settings
from engine.chargen import normalizar_classe

# Pré-requisito de atributo por classe (SRD 5.1, tabela de Multiclasse).
# Lista de listas = OU dentro da lista interna, E entre as externas.
# Guerreiro é ["str_score", "dex_score"] → FOR **ou** DES 13.
# Paladino é [["str_score"], ["cha_score"]] → FOR 13 **e** CAR 13.
_PRE_REQUISITOS: dict[str, list[list[str]]] = {
    "barbarian":    [["str_score"]],
    "bard":      [["cha_score"]],
    "cleric":    [["wis_score"]],
    "druid":     [["wis_score"]],
    "sorcerer": [["cha_score"]],
    "fighter":  [["str_score", "dex_score"]],
    "rogue":     [["dex_score"]],
    "wizard":       [["int_score"]],
    "monk":      [["dex_score"], ["wis_score"]],
    "paladin":   [["str_score"], ["cha_score"]],
    "ranger":     [["dex_score"], ["wis_score"]],
    "warlock":      [["cha_score"]],
}

_MINIMO = 13

_NOME_ATRIBUTO: dict[str, str] = {
    "str_score": "Strength", "dex_score": "Dexterity", "con_score": "Constitution",
    "int_score": "Intelligence", "wis_score": "Wisdom", "cha_score": "Charisma",
}

# Dado de vida por classe — o que o personagem ganha ao pegar o 1º nível nela.
_HIT_DIE: dict[str, int] = {
    "barbarian": 12, "fighter": 10, "paladin": 10, "ranger": 10,
    "bard": 8, "cleric": 8, "druid": 8, "rogue": 8, "monk": 8, "warlock": 8,
    "sorcerer": 6, "wizard": 6,
}

# Nome canônico exibido, a partir da chave normalizada.
_EXIBICAO: dict[str, str] = {chave: chave.capitalize() for chave in _HIT_DIE}


def _normalizar(classe: str) -> str:
    """Chave da classe ("wizard") — o jogador digita/fala de tudo, em PT ou EN."""
    limpo = (classe or "").strip()
    return (normalizar_classe(limpo) or limpo).lower()


def classes_srd() -> list[str]:
    """As 12 classes do SRD, em nome de exibição."""
    return [_EXIBICAO[k] for k in sorted(_EXIBICAO)]


def hit_die_da_classe(classe: str) -> int:
    """Dado de vida (8 se desconhecida — o default mais comum no SRD)."""
    return _HIT_DIE.get(_normalizar(classe), 8)


def _falta(chave: str, scores: dict[str, int], classe_exib: str) -> str | None:
    """Mensagem do requisito não cumprido, ou None se cumpre."""
    grupo = _PRE_REQUISITOS.get(chave)
    if not grupo:
        return None
    pendencias: list[str] = []
    for alternativas in grupo:
        # Dentro do grupo é OU: basta uma alternativa bater.
        if any(int(scores.get(a, 10)) >= _MINIMO for a in alternativas):
            continue
        nomes = " ou ".join(_NOME_ATRIBUTO.get(a, a) for a in alternativas)
        tem = ", ".join(f"{int(scores.get(a, 10))}" for a in alternativas)
        pendencias.append(f"{classe_exib} exige {nomes} {_MINIMO} (tem {tem})")
    return "; ".join(pendencias) if pendencias else None


def modo_livre() -> bool:
    """True quando a regra em vigor é a do BG3 (sem pré-requisito de atributo)."""
    return str(getattr(settings, "MULTICLASSE_MODO", "livre")).lower() != "estrito"


def pode_multiclassar(
    classe_atual: str, classe_nova: str, scores: dict[str, int]
) -> tuple[bool, list[str]]:
    """Pode pegar um nível nessa classe? E o que o SRD diria a respeito.

    MODO LIVRE (default, regra do BG3 — decisão Beltrami 29/07): qualquer classe,
    a qualquer momento. Os requisitos do SRD viram NOTA informativa, não gate:
    "o SRD pediria Inteligência 13 (tem 11)". O jogador vê a regra clássica e
    escolhe assim mesmo — que é exatamente o que o BG3 faz.

    MODO ESTRITO: o gate do SRD 5.1, valendo DOS DOIS LADOS. Sair de Guerreiro e
    pegar Mago exige FOR ou DES 13 (origem) E INT 13 (destino) — cobrar só o
    destino é o erro clássico e deixaria um Guerreiro de FOR 10/DES 10 virar Mago.

    O que NUNCA passa, nos dois modos: classe fora do SRD e a própria classe
    atual. Isso não é dificuldade de regra, é entrada inválida.

    Returns:
        (pode, notas). No modo livre `pode` só é False para entrada inválida, e
        `notas` pode vir preenchida mesmo com pode=True — é informação, não erro.
    """
    origem = _normalizar(classe_atual)
    destino = _normalizar(classe_nova)
    if destino not in _PRE_REQUISITOS:
        return False, [f"'{classe_nova}' não é uma classe do SRD"]
    if origem == destino:
        return False, ["já é a sua classe atual"]

    motivos: list[str] = []
    if origem in _PRE_REQUISITOS:
        # Classe de origem desconhecida (ficha antiga, classe custom) não bloqueia
        # — cobrar requisito de algo que não sabemos modelar puniria o jogador.
        falta_origem = _falta(origem, scores, _EXIBICAO.get(origem, classe_atual))
        if falta_origem:
            motivos.append(falta_origem)
    falta_destino = _falta(destino, scores, _EXIBICAO[destino])
    if falta_destino:
        motivos.append(falta_destino)

    if not motivos:
        return True, []
    if modo_livre():
        # Mesma informação, outro verbo: "pediria" em vez de "exige".
        return True, [m.replace(" exige ", " pediria ") for m in motivos]
    return False, motivos


def opcoes_de_multiclasse(
    classe_atual: str, scores: dict[str, int]
) -> list[dict[str, Any]]:
    """Todas as classes do SRD, com elegibilidade e a nota do SRD em cada uma.

    Devolve TODAS — a UI mostra o que o SRD pediria em vez de esconder a opção.
    No modo livre (BG3, default) `elegivel` vem True em todas e a nota é sabor
    de regra; no estrito, a nota é o motivo do bloqueio.
    """
    saida: list[dict[str, Any]] = []
    for chave in sorted(_EXIBICAO):
        nome = _EXIBICAO[chave]
        if _normalizar(classe_atual) == chave:
            continue
        pode, motivos = pode_multiclassar(classe_atual, nome, scores)
        saida.append({
            "classe": nome,
            "elegivel": pode,
            "motivo": "; ".join(motivos),
            "hit_die": _HIT_DIE[chave],
        })
    return saida
