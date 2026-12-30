"""
Geração de personagem server-side para a Session Zero por voz.

Por que existe: na criação conversada ([FICHA] emitido pelo mestre), o jogador
    não preenche atributos nem HP — a engine gera com Standard Array priorizado
    por classe (espelho de PRIORIDADE_POR_CLASSE do CharacterForm) e HP de
    nível 3 pela fórmula SRD. Sem isto, a ficha nasceria com 10 em tudo.
Dependências: `engine.termos` (dado estático).
Armadilha: classe vem de fala transcrita — sempre passar por normalizar_classe()
    antes de usar (aceita variações sem acento/caixa; desconhecida → ordem
    genérica e hit die d8, jogo segue).

Exemplo:
    attrs = gerar_atributos("Wizard")
    # → {"int_score": 15, "con_score": 14, "dex_score": 13, ...}
"""

from typing import Final

from engine.termos import CLASSES, RACAS

# Standard Array SRD — distribuído na ordem de prioridade da classe
STANDARD_ARRAY: Final[tuple[int, ...]] = (15, 14, 13, 12, 10, 8)

# Espelho de PRIORIDADE_POR_CLASSE em frontend/components/CharacterForm.tsx —
# mudou lá, mudar aqui (teste de paridade cobre as 12 classes).
PRIORIDADE_POR_CLASSE: Final[dict[str, tuple[str, ...]]] = {
    "Barbarian":    ("str", "con", "dex", "wis", "cha", "int"),
    "Bard":      ("cha", "dex", "con", "wis", "int", "str"),
    "Cleric":    ("wis", "con", "str", "cha", "dex", "int"),
    "Druid":     ("wis", "con", "dex", "int", "cha", "str"),
    "Fighter":  ("str", "con", "dex", "wis", "cha", "int"),
    "Monk":      ("dex", "wis", "con", "str", "int", "cha"),
    "Paladin":   ("str", "cha", "con", "wis", "dex", "int"),
    "Ranger":     ("dex", "wis", "con", "str", "int", "cha"),
    "Rogue":     ("dex", "cha", "con", "int", "wis", "str"),
    "Sorcerer": ("cha", "con", "dex", "wis", "int", "str"),
    "Warlock":      ("cha", "con", "dex", "wis", "int", "str"),
    "Wizard":       ("int", "con", "dex", "wis", "cha", "str"),
}

_ORDEM_GENERICA: Final[tuple[str, ...]] = ("str", "dex", "con", "int", "wis", "cha")

# Hit die por classe (SRD) — mesma tabela de WorkingMemory.nova_sessao
_HIT_DIE: Final[dict[str, int]] = {
    "Barbarian": 12, "Fighter": 10, "Paladin": 10, "Ranger": 10,
    "Bard": 8, "Cleric": 8, "Druid": 8, "Monk": 8, "Rogue": 8,
    "Sorcerer": 6, "Warlock": 6, "Wizard": 6,
}

# Fala transcrita (PT ou EN) → nome canônico da classe, em inglês
_ALIASES_CLASSE: Final[dict[str, str]] = {
    # As formas femininas que faltavam entraram em 10/08: a tabela já tinha
    # "guerreira" e "maga", mas não "clériga" — e quem falasse isso na criação
    # por voz recebia "" (classe desconhecida), sem slot de magia nenhum.
    "barbaro": "Barbarian", "bárbaro": "Barbarian",
    "barbara": "Barbarian", "bárbara": "Barbarian",
    "bardo": "Bard", "barda": "Bard",
    "clerigo": "Cleric", "clérigo": "Cleric",
    "cleriga": "Cleric", "clériga": "Cleric",
    "druida": "Druid", "druidesa": "Druid",
    "guerreiro": "Fighter", "guerreira": "Fighter",
    "monge": "Monk", "monja": "Monk",
    "paladino": "Paladin", "paladina": "Paladin",
    "ranger": "Ranger", "patrulheiro": "Ranger", "patrulheira": "Ranger",
    "ladino": "Rogue", "ladina": "Rogue", "ladrao": "Rogue", "ladrão": "Rogue",
    "feiticeiro": "Sorcerer", "feiticeira": "Sorcerer",
    "bruxo": "Warlock", "bruxa": "Warlock",
    "mago": "Wizard", "maga": "Wizard",
    # Inglês é a identidade; o português acima é a forma de falar.
    "barbarian": "Barbarian",
    "bard": "Bard",
    "warlock": "Warlock",
    "cleric": "Cleric",
    "druid": "Druid",
    "sorcerer": "Sorcerer",
    "fighter": "Fighter",
    "rogue": "Rogue",
    "wizard": "Wizard",
    "monk": "Monk",
    "paladin": "Paladin",
}


def normalizar_classe(texto: str) -> str:
    """Nome canônico da classe a partir de fala transcrita; "" se desconhecida."""
    return _ALIASES_CLASSE.get(texto.strip().lower(), "")


def formas_em_portugues(termo: str) -> tuple[str, ...]:
    """Como a narração chama esta classe ou raça ("Monk" → "monge", "monja").

    Existe pra comparar a ficha, que é inglesa, com o texto do LLM, que não é.
    """
    fala = [pt for pt, en in _ALIASES_CLASSE.items() if en == termo and pt != en.lower()]
    fala += [pt for tabela in (CLASSES, RACAS) for pt, en in tabela.items() if en == termo]
    return tuple(fala)


def gerar_atributos(classe: str) -> dict[str, int]:
    """Standard Array distribuído pela prioridade da classe.

    Retorna dict pronto para os campos *_score do PlayerCharacter.
    Classe desconhecida → ordem genérica (FOR primeiro) — jogo segue.
    """
    ordem = PRIORIDADE_POR_CLASSE.get(normalizar_classe(classe), _ORDEM_GENERICA)
    return {f"{attr}_score": valor for attr, valor in zip(ordem, STANDARD_ARRAY, strict=True)}


def hit_die(classe: str) -> int:
    """Hit die da classe (d8 para classe desconhecida)."""
    return _HIT_DIE.get(normalizar_classe(classe), 8)


def hp_nivel(classe: str, nivel: int, mod_con: int) -> int:
    """HP máximo SRD: nível 1 = die cheio + CON; demais = média(die)+CON cada.

    Mínimo 1 por nível (CON muito negativa não zera o personagem na criação).
    """
    die = _HIT_DIE.get(normalizar_classe(classe), 8)
    media = die // 2 + 1
    hp = max(1, die + mod_con)
    for _ in range(max(0, nivel - 1)):
        hp += max(1, media + mod_con)
    return hp
