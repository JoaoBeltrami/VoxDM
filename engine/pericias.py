"""
Nome canônico das perícias: a identidade é o INGLÊS, o português é apelido.

Por que existe: decisão do Beltrami em 30/12/2026 — perícia sai em inglês na ficha,
    no prompt e na narração, e o jogador pode falar nos dois idiomas. Antes o nome
    PT era a chave do bônus, copiado em cinco tabelas pelo código.
Dependências: nenhuma (dado estático do SRD 5.1).
Armadilha: save antigo e fala do jogador ainda chegam em português — passe por
    `canonizar_pericia` antes de comparar.

Exemplo:
    canonizar_pericia("Furtividade")   # → "Stealth"
    ATRIBUTO_DA_PERICIA["Stealth"]     # → "dex"
"""

import unicodedata
from collections.abc import Iterable
from typing import Final

#: Perícia (EN) → atributo abreviado. As 18 do SRD 5.1.
ATRIBUTO_DA_PERICIA: Final[dict[str, str]] = {
    "Acrobatics": "dex", "Animal Handling": "wis", "Arcana": "int",
    "Athletics": "str", "Deception": "cha", "History": "int",
    "Insight": "wis", "Intimidation": "cha", "Investigation": "int",
    "Medicine": "wis", "Nature": "int", "Perception": "wis",
    "Performance": "cha", "Persuasion": "cha", "Religion": "int",
    "Sleight of Hand": "dex", "Stealth": "dex", "Survival": "wis",
}

#: O que a mesa brasileira fala. O primeiro é o nome que a UI usava até 30/12/2026.
APELIDOS_PT: Final[dict[str, tuple[str, ...]]] = {
    "Acrobatics": ("Acrobacia",),
    "Animal Handling": ("Adestrar Animais", "Lidar com Animais"),
    "Arcana": ("Arcanismo",),
    "Athletics": ("Atletismo",),
    "Deception": ("Enganação", "Engano"),
    "History": ("História",),
    "Insight": ("Intuição", "Discernimento"),
    "Intimidation": ("Intimidação",),
    "Investigation": ("Investigação",),
    "Medicine": ("Medicina",),
    "Nature": ("Natureza",),
    "Perception": ("Percepção",),
    "Performance": ("Atuação",),
    "Persuasion": ("Persuasão",),
    "Religion": ("Religião",),
    "Sleight of Hand": ("Prestidigitação",),
    "Stealth": ("Furtividade",),
    "Survival": ("Sobrevivência",),
}


def _normalizar(texto: str) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").strip()


#: Toda forma aceita, normalizada → nome canônico. O inglês vem primeiro.
FORMAS: Final[dict[str, str]] = {
    **{_normalizar(en): en for en in ATRIBUTO_DA_PERICIA},
    **{_normalizar(pt): en for en, pts in APELIDOS_PT.items() for pt in pts},
}


def canonizar_pericia(nome: str) -> str:
    """Nome em inglês da perícia. O que não é perícia volta como veio."""
    limpo = str(nome or "").strip()
    return FORMAS.get(_normalizar(limpo), limpo)


def canonizar_pericias(nomes: Iterable[str] | None) -> list[str]:
    """Lista de perícias em inglês, sem repetição e na ordem original."""
    return list(dict.fromkeys(canonizar_pericia(n) for n in (nomes or []) if n))
