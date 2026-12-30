"""
Nome canônico das magias: a identidade é o INGLÊS, o português é apelido.

Por que existe: o nome PT-BR era a chave da regra, e havia duas listas PT mantidas
    à mão (engine e frontend). Elas divergiram: das 124 magias da tela de criação,
    35 a engine não reconhecia e 2 caíam em outra magia. Decisão do Beltrami em
    30/12/2026: magias 100% em inglês. O português segue valendo SÓ pra entender
    a fala do jogador e pra ler save antigo.
Dependências: nenhuma (dado estático).
Armadilha: nunca comparar nome de magia com `==` sem passar por `canonizar_magia`;
    save antigo, localStorage e fala do jogador ainda chegam em português.

Exemplo:
    canonizar_magia("Bola de Fogo")      # → "Fireball"
    canonizar_magia("zombaria viciosa")  # → "Vicious Mockery"
    canonizar_magia("Magia Inventada")   # → "Magia Inventada" (devolve como veio)
"""

import re
import unicodedata
from collections.abc import Iterable
from typing import Final

from engine.termos import em_ingles

#: Inglês → português. Um pra um: dois nomes PT iguais quebrariam a volta.
NOME_PT: Final[dict[str, str]] = {
    "Absorb Elements": "Absorver Elementos",
    "Acid Splash": "Respingo Ácido",
    "Alarm": "Alarme",
    "Animate Dead": "Animar Mortos",
    "Arcane Eye": "Olho Arcano",
    "Arms of Hadar": "Braços de Hadar",
    "Augury": "Augúrio",
    "Awaken": "Despertar",
    "Banishment": "Banimento",
    "Barkskin": "Pele de Árvore",
    "Beacon of Hope": "Farol de Esperança",
    "Bigby's Hand": "Mão de Bigby",
    "Bless": "Bênção",
    "Blinding Smite": "Destruição Cegante",
    "Burning Hands": "Mãos Ardentes",
    "Call Lightning": "Chamar Raios",
    "Charm Person": "Enfeitiçar Pessoa",
    "Chill Touch": "Toque Arrepiante",
    "Clairvoyance": "Clarividência",
    "Cloud of Daggers": "Nuvem de Adagas",
    "Color Spray": "Leque Cromático",
    "Command": "Comando",
    "Commune": "Comunhão",
    "Comprehend Languages": "Compreender Idiomas",
    "Cone of Cold": "Cone de Frio",
    "Confusion": "Confusão",
    "Conjure Animals": "Conjurar Animais",
    "Conjure Barrage": "Conjurar Rajada",
    "Conjure Elemental": "Conjurar Elemental",
    "Consecrate": "Consagrar",
    "Contact Other Plane": "Contato Extraplanar",
    "Contagion": "Contágio",
    "Counterspell": "Contramagia",
    "Create Food and Water": "Criar Alimento e Água",
    "Create or Destroy Water": "Criar ou Destruir Água",
    "Cure Wounds": "Curar Ferimentos",
    "Dancing Lights": "Globos de Luz",
    "Darkness": "Escuridão",
    "Darkvision": "Visão no Escuro",
    "Daylight": "Luz do Dia",
    "Detect Magic": "Detectar Magia",
    "Detect Thoughts": "Detectar Pensamentos",
    "Dimension Door": "Porta Dimensional",
    "Dispel Magic": "Dissipar Magia",
    "Dissonant Whispers": "Sussurros Dissonantes",
    "Dominate Person": "Dominar Pessoa",
    "Eldritch Blast": "Rajada Mística",
    "Entangle": "Constrição",
    "Erupting Earth": "Erupção de Terra",
    "Faerie Fire": "Fogo das Fadas",
    "Find Steed": "Encontrar Corcel",
    "Fire Bolt": "Raio de Fogo",
    "Fireball": "Bola de Fogo",
    "Flame Strike": "Coluna de Chamas",
    "Flaming Sphere": "Esfera Flamejante",
    "Fly": "Voo",
    "Fog Cloud": "Névoa Obscurecente",
    "Freedom of Movement": "Liberdade de Movimento",
    "Frostbite": "Congelamento",
    "Gaseous Form": "Forma Gasosa",
    "Greater Invisibility": "Invisibilidade Maior",
    "Guardian of Faith": "Guardião da Fé",
    "Guidance": "Orientação",
    "Guiding Bolt": "Raio Guiador",
    "Haste": "Velocidade",
    "Healing Spirit": "Espírito Curador",
    "Healing Word": "Palavra de Cura",
    "Heroism": "Heroísmo",
    "Hex": "Maldição",
    "Hideous Laughter": "Riso Histérico",
    "Hold Person": "Imobilizar Pessoa",
    "Hunter's Mark": "Marca do Caçador",
    "Hypnotic Pattern": "Padrão Hipnótico",
    "Ice Storm": "Tempestade de Gelo",
    "Identify": "Identificar",
    "Inflict Wounds": "Infligir Ferimentos",
    "Invisibility": "Invisibilidade",
    "Jump": "Salto",
    "Knock": "Arrombar",
    "Lesser Restoration": "Restauração Menor",
    "Light": "Luz",
    "Lightning Bolt": "Relâmpago",
    "Locate Animals or Plants": "Localizar Animais ou Plantas",
    "Locate Creature": "Localizar Criatura",
    "Longstrider": "Passos Longos",
    "Mage Armor": "Armadura Arcana",
    "Mage Hand": "Mão Mágica",
    "Magic Missile": "Míssil Mágico",
    "Magic Weapon": "Arma Mágica",
    "Major Image": "Imagem Maior",
    "Mass Cure Wounds": "Curar Ferimentos em Massa",
    "Mass Healing Word": "Palavra de Cura em Massa",
    "Mass Suggestion": "Sugestão em Massa",
    "Meld into Stone": "Mesclar-se às Rochas",
    "Melf's Acid Arrow": "Flecha Ácida de Melf",
    "Message": "Mensagem",
    "Minor Illusion": "Ilusão Menor",
    "Mislead": "Despistar",
    "Pass without Trace": "Passos sem Pegadas",
    "Phantasmal Force": "Força Fantasmagórica",
    "Poison Spray": "Rajada de Veneno",
    "Polymorph": "Metamorfose",
    "Prayer of Healing": "Oração de Cura",
    "Prestidigitation": "Prestidigitação",
    "Produce Flame": "Criar Chamas",
    "Protection from Energy": "Proteção contra Energia",
    "Protection from Evil and Good": "Proteção contra o Bem e o Mal",
    "Protection from Poison": "Proteção contra Veneno",
    "Ray of Frost": "Raio de Gelo",
    "Ray of Sickness": "Raio do Enjoo",
    "Remove Curse": "Remover Maldição",
    "Resistance": "Resistência",
    "Revivify": "Revivificar",
    "Sacred Flame": "Chama Sagrada",
    "Sanctuary": "Santuário",
    "Shadow of Moil": "Sombra de Moil",
    "Shatter": "Despedaçar",
    "Shield": "Escudo Arcano",
    "Shield of Faith": "Escudo da Fé",
    "Shocking Grasp": "Toque Chocante",
    "Silence": "Silêncio",
    "Sleep": "Sono",
    "Sleet Storm": "Tempestade de Granizo",
    "Snare": "Laço",
    "Spare the Dying": "Estabilizar",
    "Speak with Animals": "Falar com Animais",
    "Speak with Plants": "Falar com Plantas",
    "Spike Growth": "Crescimento de Espinhos",
    "Spiritual Weapon": "Arma Espiritual",
    "Stinking Cloud": "Nuvem Fétida",
    "Suggestion": "Sugestão",
    "Summon Beast": "Invocar Fera",
    "Telekinesis": "Telecinesia",
    "Teleport": "Teleporte",
    "Thaumaturgy": "Taumaturgia",
    "Thorn Whip": "Chicote de Espinhos",
    "Thunderwave": "Onda de Trovão",
    "Tongues": "Idiomas",
    "True Strike": "Golpe Certeiro",
    "Vicious Mockery": "Zombaria Viciosa",
    "Wall of Water": "Muralha de Água",
    "Wind Wall": "Muralha de Vento",
    "Wrathful Smite": "Destruição Colérica",
    "Zone of Truth": "Zona da Verdade",
}

#: Nomes PT que já saíram pela UI ou pela engine e podem estar em save antigo.
#: Onde as duas listas discordavam vale o frontend, que é de onde a ficha vinha.
APELIDOS_LEGADOS: Final[dict[str, tuple[str, ...]]] = {
    "Acid Splash": ("Explosão de Ácido",),
    "Arms of Hadar": ("Maldição de Praga",),
    "Augury": ("Visão Espiritual",),
    "Barkskin": ("Pele de Casca", "Pele de Casca de Carvalho",),
    "Beacon of Hope": ("Aura de Coragem",),
    "Bless": ("Abençoar",),
    "Blinding Smite": ("Golpe Cegante", "Ouro Cegante",),
    "Charm Person": ("Charme de Pessoa",),
    "Chill Touch": ("Toque Gelado",),
    "Clairvoyance": ("Visão Clairvoyante",),
    "Cloud of Daggers": ("Nuvem de Adormecimento",),
    "Color Spray": ("Explosão Colorida",),
    "Command": ("Palavra Divina",),
    "Conjure Animals": ("Criar Alimento", "Invocar Animais", "Ressuscitar Animais",),
    "Conjure Barrage": ("Barreira de Projéteis", "Voo de Besta",),
    "Conjure Elemental": ("Invocar Elemental",),
    "Contact Other Plane": ("Contato de Plano Superior",),
    "Contagion": ("Contagiar",),
    "Cure Wounds": ("Cura de Ferimentos",),
    "Dancing Lights": ("Dança das Luzes",),
    "Dimension Door": ("Dimensão Porta",),
    "Eldritch Blast": ("Explosão Eldritch",),
    "Entangle": ("Entrelaçar",),
    "Erupting Earth": ("Trovão Esmagador",),
    "Faerie Fire": ("Armadilha de Fadas",),
    "Flame Strike": ("Chama Divina", "Flamestrike",),
    "Flaming Sphere": ("Esfera de Fogo", "Florescimento",),
    "Fog Cloud": ("Névoa", "Névoa de Adormecimento", "Nuvem de Névoa",),
    "Frostbite": ("Formação de Gelo", "Mordida de Gelo",),
    "Greater Invisibility": ("Mistura Maior",),
    "Guardian of Faith": ("Guardiões da Fé", "Guardiões Espirituais",),
    "Guidance": ("Conselho",),
    "Guiding Bolt": ("Guia", "Guia Brilhante",),
    "Healing Spirit": ("Palavra de Cura Maior",),
    "Healing Word": ("Cura Menor", "Curar Ferimentos por Cura Rápida",),
    "Heroism": ("Inspiração Bélica",),
    "Hex": ("Armadura de Hex", "Maldição Hex",),
    "Hideous Laughter": ("Dormir Mágico", "Riso Hilariante",),
    "Hypnotic Pattern": ("Hipnose Hipnótica",),
    "Ice Storm": ("Explosão de Congelamento",),
    "Knock": ("Destrancar", "Presença Mágica",),
    "Longstrider": ("Passo Longo", "Saltar",),
    "Mage Armor": ("Armadura de Mago",),
    "Magic Weapon": ("Arma Divina",),
    "Mass Cure Wounds": ("Curar em Massa",),
    "Mass Healing Word": ("Cura de Ferimentos em Massa", "Cura em Massa",),
    "Meld into Stone": ("Remodelar a Terra",),
    "Minor Illusion": ("Sussurros Sombrios",),
    "Mislead": ("Projete Imagem",),
    "Pass without Trace": ("Passagem entre Árvores", "Passagem Silenciosa", "Passo de Silêncio",),
    "Phantasmal Force": ("Força Fantasmal",),
    "Poison Spray": ("Bafejo Venenoso", "Veneno Irritante",),
    "Polymorph": ("Polimorfar",),
    "Prayer of Healing": ("Orar pelos Feridos", "Orar pelos Mortos",),
    "Produce Flame": ("Chama Produzida",),
    "Protection from Evil and Good": ("Proteção do Mal e do Bem",),
    "Ray of Sickness": ("Raio de Doença",),
    "Shadow of Moil": ("Rajada de Sombras",),
    "Shatter": ("Estilhaçar", "Rajada de Trovão", "Shatter",),
    "Shocking Grasp": ("Choque de Trovão",),
    "Sleep": ("Dormir",),
    "Sleet Storm": ("Bola de Fogo Gélida",),
    "Snare": ("Desestruturar Terreno",),
    "Spike Growth": ("Enxame de Espinhos",),
    "Stinking Cloud": ("Fantasma Stinking Cloud",),
    "Summon Beast": ("Forma Enxame",),
    "Tongues": ("Linguagem Perfeita", "Línguas",),
    "True Strike": ("Chama Verdadeira",),
    "Vicious Mockery": ("Raio Venenoso",),
    "Wall of Water": ("Muro de Água",),
    "Wind Wall": ("Muro de Vento", "Vento de Muro", "Vento Tempestuoso",),
    "Wrathful Smite": ("Feridas da Luz", "Fúria Irada",),
    "Zone of Truth": ("Aura de Invulnerabilidade",),
}

#: Nomes que só a lista antiga da ENGINE tinha. Presentes numa ficha, provam que
#: ela nasceu na Session Zero, e não na tela de criação.
_SO_DA_ENGINE: Final[frozenset[str]] = frozenset({
    "alarme",
    "arma divina",
    "armadilha de fadas",
    "armadura de hex",
    "aura de coragem",
    "aura de invulnerabilidade",
    "bola de fogo gelida",
    "chama verdadeira",
    "conjurar elemental",
    "consagrar",
    "contato de plano superior",
    "criar alimento",
    "criar alimento e agua",
    "criar ou destruir agua",
    "cura de ferimentos",
    "cura de ferimentos em massa",
    "curar ferimentos em massa",
    "curar ferimentos por cura rapida",
    "desestruturar terreno",
    "despertar",
    "dormir",
    "dormir magico",
    "enxame de espinhos",
    "explosao de congelamento",
    "fantasma stinking cloud",
    "feridas da luz",
    "flamestrike",
    "florescimento",
    "forma enxame",
    "formacao de gelo",
    "guardioes espirituais",
    "guia",
    "inspiracao belica",
    "linguagem perfeita",
    "localizar animais ou plantas",
    "localizar criatura",
    "maldicao de praga",
    "mistura maior",
    "muro de agua",
    "nuvem de adormecimento",
    "orar pelos mortos",
    "ouro cegante",
    "palavra de cura maior",
    "palavra divina",
    "passagem entre arvores",
    "passo de silencio",
    "pele de casca de carvalho",
    "presenca magica",
    "projete imagem",
    "protecao do mal e do bem",
    "raio de doenca",
    "raio venenoso",
    "rajada de sombras",
    "rajada de trovao",
    "remodelar a terra",
    "ressuscitar animais",
    "saltar",
    "sussurros sombrios",
    "veneno irritante",
    "vento de muro",
    "vento tempestuoso",
    "visao clairvoyante",
    "visao espiritual",
    "voo de besta",
})

#: (classe, nome PT) que a lista antiga da engine ligava a OUTRA magia.
_AMBIGUOS_DA_ENGINE: Final[dict[tuple[str, str], str]] = {
    ("bard", "sugestao em massa"): "Greater Invisibility",
    ("cleric", "contato de plano superior"): "Commune",
    ("cleric", "palavra de cura"): "Spare the Dying",
    ("druid", "crescimento de espinhos"): "Thorn Whip",
}


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acento nem apóstrofo: a transcrição de voz perde os dois."""
    bruto = str(texto or "").lower().replace("'", "").replace("’", "")
    nfd = unicodedata.normalize("NFD", bruto)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").strip()


def _montar_indice() -> dict[str, str]:
    indice: dict[str, str] = {}
    for en, legados in APELIDOS_LEGADOS.items():
        for nome in legados:
            indice[_normalizar(nome)] = en
    for en, pt in NOME_PT.items():
        indice[_normalizar(pt)] = en
    # O inglês entra por último: é a identidade, ninguém passa na frente dela.
    for en in NOME_PT:
        indice[_normalizar(en)] = en
    return indice


_INDICE: Final[dict[str, str]] = _montar_indice()


def canonizar_magia(nome: str) -> str:
    """Nome em inglês da magia, venha ela em PT, EN ou apelido antigo.

    Desconhecida volta como veio: magia de homebrew não pode sumir da ficha.
    """
    limpo = str(nome or "").strip()
    return _INDICE.get(_normalizar(limpo), limpo)


def canonizar_magias(nomes: Iterable[str] | None, classe: str = "") -> list[str]:
    """Lista de magias em inglês, sem repetição e na ordem original.

    `classe` só importa pra ficha criada na Session Zero antes de 30/12/2026, em
    que o mesmo nome PT apontava pra magias diferentes conforme a classe.
    """
    lista = [str(n).strip() for n in (nomes or []) if str(n or "").strip()]
    da_engine = any(_normalizar(n) in _SO_DA_ENGINE for n in lista)
    chave_classe = em_ingles(classe).lower()
    saida: list[str] = []
    for nome in lista:
        en = canonizar_magia(nome)
        if da_engine:
            en = _AMBIGUOS_DA_ENGINE.get((chave_classe, _normalizar(nome)), en)
        if en not in saida:
            saida.append(en)
    return saida


def formas_de_magia(nome: str) -> tuple[str, ...]:
    """Tudo que o jogador pode dizer pra citar esta magia, já normalizado."""
    en = canonizar_magia(nome)
    formas = (en, NOME_PT.get(en, ""), *APELIDOS_LEGADOS.get(en, ()), str(nome or ""))
    return tuple(dict.fromkeys(f for f in map(_normalizar, formas) if f))


def magia_citada(nome: str, texto: str) -> bool:
    """True se a prosa do Mestre cita a magia, em qualquer dos idiomas.

    Aceita também só a primeira palavra do nome PT ("cura" pra Curar Ferimentos
    não passa; "curar" passa): o Mestre raramente repete o nome inteiro. No nome
    inglês a palavra precisa vir inteira, senão "cure" casa dentro de "procure".
    """
    prosa = _normalizar(texto)
    if any(re.search(rf"\b{re.escape(f)}\b", prosa) for f in formas_de_magia(nome)):
        return True
    en = canonizar_magia(nome)
    primeira_en = _normalizar(en).split(" ")[0]
    primeira_pt = _normalizar(NOME_PT.get(en, "")).split(" ")[0]
    if len(primeira_en) > 3 and re.search(rf"\b{re.escape(primeira_en)}\b", prosa):
        return True
    return len(primeira_pt) > 3 and primeira_pt in prosa
