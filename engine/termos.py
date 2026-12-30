"""
Termos de regra em INGLÊS — o idioma em que a engine trabalha.

Por que existe: decisão do Beltrami em 30/12/2026 — a engine guarda, compara e
    calcula em inglês; o LLM pode narrar em português e a mesa fala os dois. O
    português entra só pela BORDA (fala, texto do LLM, save antigo) e vira
    inglês aqui.
Dependências: nenhuma (dado estático).
Armadilha: chave de regra nova nasce em inglês. Comparar com "Bárbaro" ou "DES"
    dentro da engine volta a quebrar em silêncio, porque o estado nunca mais tem
    esse valor. Espelho em frontend/lib/termos.ts; tests/test_nomes_em_ingles.py
    cobra a paridade.

Exemplo:
    em_ingles("Bárbaro")               # → "Barbarian"
    em_ingles("barbarian")             # → "Barbarian"
    em_ingles("Bênção da Vila")        # → "Bênção da Vila" (homebrew não some)
    dano_em_ingles("1d8+2 cortante")   # → "1d8+2 slashing"
"""

import re
import unicodedata
from typing import Final

ATRIBUTOS: Final[dict[str, str]] = {
    "Força": "Strength",
    "Destreza": "Dexterity",
    "Constituição": "Constitution",
    "Inteligência": "Intelligence",
    "Sabedoria": "Wisdom",
    "Carisma": "Charisma",
}

SIGLAS: Final[dict[str, str]] = {
    "FOR": "STR",
    "DES": "DEX",
    "CON": "CON",
    "INT": "INT",
    "SAB": "WIS",
    "CAR": "CHA",
}

CLASSES: Final[dict[str, str]] = {
    "Bárbaro": "Barbarian",
    "Bardo": "Bard",
    "Bruxo": "Warlock",
    "Clérigo": "Cleric",
    "Druida": "Druid",
    "Feiticeiro": "Sorcerer",
    "Guerreiro": "Fighter",
    "Ladino": "Rogue",
    "Mago": "Wizard",
    "Monge": "Monk",
    "Paladino": "Paladin",
    "Ranger": "Ranger",
}

SUBCLASSES: Final[dict[str, str]] = {
    "Caminho do Berserker": "Path of the Berserker",
    "Caminho do Totem do Guerreiro": "Path of the Totem Warrior",
    "Colégio do Saber": "College of Lore",
    "Colégio da Valentia": "College of Valor",
    "Domínio da Vida": "Life Domain",
    "Domínio da Luz": "Light Domain",
    "Domínio da Guerra": "War Domain",
    "Domínio do Conhecimento": "Knowledge Domain",
    "Domínio do Truque": "Trickery Domain",
    "Círculo da Terra": "Circle of the Land",
    "Círculo da Lua": "Circle of the Moon",
    "Linhagem Dracônica": "Draconic Bloodline",
    "Alma Selvagem": "Wild Magic",
    "Campeão": "Champion",
    "Mestre de Batalha": "Battle Master",
    "Cavaleiro Místico": "Eldritch Knight",
    "Ladrão": "Thief",
    "Assassino": "Assassin",
    "Arquétipo Arcano": "Arcane Trickster",
    "Escola da Abjuração": "School of Abjuration",
    "Escola da Conjuração": "School of Conjuration",
    "Escola da Evocação": "School of Evocation",
    "Escola da Ilusão": "School of Illusion",
    "Escola da Necromancia": "School of Necromancy",
    "Escola da Transmutação": "School of Transmutation",
    "Caminho da Mão Aberta": "Way of the Open Hand",
    "Caminho da Sombra": "Way of Shadow",
    "Juramento da Devoção": "Oath of Devotion",
    "Juramento dos Anciões": "Oath of the Ancients",
    "Juramento da Vingança": "Oath of Vengeance",
    "Caçador": "Hunter",
    "Mestre das Bestas": "Beast Master",
    "O Arquifada": "The Archfey",
    "O Imundo": "The Fiend",
    "O Grande Antigo": "The Great Old One",
}

RACAS: Final[dict[str, str]] = {
    "Humano": "Human",
    "Elfo": "Elf",
    "Anão": "Dwarf",
    "Halfling": "Halfling",
    "Gnomo": "Gnome",
    "Meio-Elfo": "Half-Elf",
    "Meio-Orc": "Half-Orc",
    "Tiefling": "Tiefling",
    "Draconato": "Dragonborn",
}

BACKGROUNDS: Final[dict[str, str]] = {
    "Acólito": "Acolyte",
    "Artesão": "Guild Artisan",
    "Criminoso": "Criminal",
    "Entretenedor": "Entertainer",
    "Herói do Povo": "Folk Hero",
    "Nobre": "Noble",
    "Forasteiro": "Outlander",
    "Sábio": "Sage",
    "Marinheiro": "Sailor",
    "Soldado": "Soldier",
    "Vagabundo": "Urchin",
}

ALINHAMENTOS: Final[dict[str, str]] = {
    "Leal e Bom": "Lawful Good",
    "Neutro e Bom": "Neutral Good",
    "Caótico e Bom": "Chaotic Good",
    "Leal e Neutro": "Lawful Neutral",
    "Neutro": "True Neutral",
    "Caótico e Neutro": "Chaotic Neutral",
    "Leal e Mau": "Lawful Evil",
    "Neutro e Mau": "Neutral Evil",
    "Caótico e Mau": "Chaotic Evil",
}

CONDICOES: Final[dict[str, str]] = {
    "Agarrado": "Grappled",
    "Amedrontado": "Frightened",
    "Atordoado": "Stunned",
    "Caído": "Prone",
    "Cego": "Blinded",
    "Enfeitiçado": "Charmed",
    "Envenenado": "Poisoned",
    "Exausto": "Exhaustion",
    "Impedido": "Restrained",
    "Incapacitado": "Incapacitated",
    "Inconsciente": "Unconscious",
    "Invisível": "Invisible",
    "Paralisado": "Paralyzed",
    "Petrificado": "Petrified",
    "Surdo": "Deafened",
}

#: Só depois de um dado: "frio" e "fogo" soltos são prosa.
TIPOS_DE_DANO: Final[dict[str, str]] = {
    "ácido": "acid",
    "concussão": "bludgeoning",
    "cortante": "slashing",
    "elétrico": "lightning",
    "energia": "force",
    "fogo": "fire",
    "frio": "cold",
    "necrótico": "necrotic",
    "perfurante": "piercing",
    "psíquico": "psychic",
    "radiante": "radiant",
    "trovejante": "thunder",
    "trovão": "thunder",
    "veneno": "poison",
}


def _normalizar(texto: str) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").strip()


_TABELAS: Final = (
    ATRIBUTOS, SIGLAS, CLASSES, SUBCLASSES, RACAS, BACKGROUNDS, ALINHAMENTOS, CONDICOES,
)
_INDICE: Final[dict[str, str]] = {
    # O inglês entra por último: é a identidade, ninguém passa na frente dele.
    **{_normalizar(pt): en for tabela in _TABELAS for pt, en in tabela.items()},
    **{_normalizar(en): en for tabela in _TABELAS for en in tabela.values()},
}
_DANO: Final[dict[str, str]] = {_normalizar(pt): en for pt, en in TIPOS_DE_DANO.items()}
_RE_DANO: Final[re.Pattern[str]] = re.compile(
    r"(\d*d\d+(?:\s*[+-]\s*[\w.]+)?\s+)([a-zà-ÿ]+)", re.IGNORECASE
)


def em_ingles(termo: str) -> str:
    """Termo de regra em inglês. O que não está na tabela volta como veio."""
    limpo = str(termo or "").strip()
    return _INDICE.get(_normalizar(limpo), limpo)


def dano_em_ingles(formula: object) -> str:
    """Traduz o tipo de dano que vem logo depois do dado; o resto fica igual."""
    return _RE_DANO.sub(
        lambda m: m[1] + _DANO.get(_normalizar(m[2]), m[2]), str(formula or "")
    )
