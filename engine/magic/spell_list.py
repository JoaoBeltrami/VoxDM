"""
Lista estática de magias do SRD 5e por classe e nível.

Por que existe: fornece a seleção disponível para cada classe spellcaster
    na criação de personagem sem depender do Qdrant. O nome INGLÊS é a
    identidade e o que aparece em UI, prompt e narração (decisão de 30/12/2026);
    o PT-BR só ajuda a entender a fala do jogador.
Dependências: nenhuma — dados puramente estáticos.
Armadilha: nome PT-BR mora em `nomes_magia.NOME_PT`; `tests/test_nomes_em_ingles`
    falha se esta lista ou a do frontend divergir de lá.

Exemplo:
    entrada = SpellEntry("Bola de Fogo", "Fireball", 3, "Evocation", "8d6 fire, save DEX")
    lista = spells_da_classe("mago")
    limite = limite_progressao("mago", 3)
    # → {"truques": 3, "magias": 10, "nivel_max": 2}
"""

import re
from dataclasses import dataclass

from engine.chargen import normalizar_classe
from engine.magic.nomes_magia import canonizar_magia


@dataclass
class SpellEntry:
    """Representa uma magia do SRD 5e com metadados para UI e prompt."""
    nome_pt: str      # "Bola de Fogo"
    nome_en: str      # "Fireball"
    nivel: int        # 0=truque, 1-9=nível
    escola: str       # "Evocation", "Illusion", etc.
    desc_curta: str   # máx 80 chars para exibição na UI


# ── Catálogo de Magias por Classe (SRD 5e Open Content) ──────────────────────
#
# Apenas spells do System Reference Document (conteúdo livre sob OGL 1.0a).
# Nomes PT-BR seguem terminologia consagrada em comunidades de D&D brasileiras.
# desc_curta: resumo mecânico compacto (alcance, dano, save, duração essencial).

_MAGIAS_MAGO: list[SpellEntry] = [
    # Truques (nível 0)
    SpellEntry("Mão Mágica", "Mage Hand", 0, "Conjuration", "Mão espectral manipula objetos a 9m, sem ação de bônus"),
    SpellEntry("Luz", "Light", 0, "Evocation", "Objeto brilha como tocha por 1 hora"),
    SpellEntry("Prestidigitação", "Prestidigitation", 0, "Transmutation", "Efeitos mágicos triviais, 10m de alcance"),
    SpellEntry("Raio de Gelo", "Ray of Frost", 0, "Evocation", "1d8 cold, velocidade -3m. +1d8 em níveis 5/11/17"),
    SpellEntry("Toque Chocante", "Shocking Grasp", 0, "Evocation", "1d8 lightning, alvo sem reação. +1d8 em 5/11/17"),
    SpellEntry("Respingo Ácido", "Acid Splash", 0, "Conjuration", "1d6 acid, até 2 alvos adjacentes, save DEX"),
    SpellEntry("Criar Chamas", "Produce Flame", 0, "Conjuration", "1d8 fire corpo a corpo ou 9m arremessado"),
    SpellEntry("Globos de Luz", "Dancing Lights", 0, "Evocation", "Até 4 luzes flutuantes, ilumina 3m cada, concentração"),
    # Nível 1
    SpellEntry("Míssil Mágico", "Magic Missile", 1, "Evocation", "3 dardos 1d4+1 força, sempre acertam; +1 dardo por slot extra"),
    SpellEntry("Escudo Arcano", "Shield", 1, "Abjuration", "Reação: +5 AC até próximo turno, bloqueia Magic Missile"),
    SpellEntry("Sono", "Sleep", 1, "Enchantment", "5d8 HP de criaturas adormecidas (mais fracas primeiro), 9m"),
    SpellEntry("Mãos Ardentes", "Burning Hands", 1, "Evocation", "3d6 fire, cone 4,5m, save DEX para metade"),
    SpellEntry("Enfeitiçar Pessoa", "Charm Person", 1, "Enchantment", "Encanta humanoide, save WIS, dura 1 hora"),
    SpellEntry("Armadura Arcana", "Mage Armor", 1, "Abjuration", "AC 13+DEX por 8 horas (sem armadura)"),
    SpellEntry("Compreender Idiomas", "Comprehend Languages", 1, "Divination", "Entende idiomas escritos e falados por 1 hora, ritual"),
    SpellEntry("Identificar", "Identify", 1, "Divination", "Revela propriedades mágicas de item, ritual, 1 min"),
    SpellEntry("Leque Cromático", "Color Spray", 1, "Illusion", "6d10 HP de criaturas cegas por 1 rodada (mais fracas)"),
    SpellEntry("Névoa Obscurecente", "Fog Cloud", 1, "Conjuration", "Esfera 6m de névoa pesada, bloqueia visão, 1 hora"),
    SpellEntry("Riso Histérico", "Hideous Laughter", 1, "Enchantment", "Humanoide ri, fica incapacitado, save WIS a cada turno"),
    SpellEntry("Salto", "Jump", 1, "Transmutation", "Distância de salto ×3 por 1 minuto"),
    # Nível 2
    SpellEntry("Invisibilidade", "Invisibility", 2, "Illusion", "Alvo invisível por 1 hora ou até atacar/lançar magia"),
    SpellEntry("Flecha Ácida de Melf", "Melf's Acid Arrow", 2, "Evocação", "Acerto: 4d4 acid imediato + 2d4 no próximo turno"),
    SpellEntry("Nuvem de Adagas", "Cloud of Daggers", 2, "Conjuration", "Cubo 1,5m de facas: 4d4 slashing por criaturas que entram"),
    SpellEntry("Sugestão", "Suggestion", 2, "Enchantment", "Sugestão razoável compelida, save WIS, dura 8 horas"),
    SpellEntry("Escuridão", "Darkness", 2, "Evocation", "Esfera 4,5m de escuridão mágica, bloqueia visão no escuro"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Detectar Pensamentos", "Detect Thoughts", 2, "Divination", "Lê pensamentos superficiais ou sonda mais fundo, 1 min"),
    SpellEntry("Força Fantasmagórica", "Phantasmal Force", 2, "Illusion", "Ilusão que parece real ao alvo, 1d6 por turno, 1 min"),
    SpellEntry("Visão no Escuro", "Darkvision", 2, "Transmutation", "Alvo ganha visão no escuro 18m por 8 horas"),
    SpellEntry("Arrombar", "Knock", 2, "Transmutation", "Abre fechaduras mágicas/normais com som alto"),
    # Nível 3
    SpellEntry("Bola de Fogo", "Fireball", 3, "Evocation", "8d6 fire, esfera 6m, save DEX para metade, 45m"),
    SpellEntry("Relâmpago", "Lightning Bolt", 3, "Evocation", "8d6 lightning, linha 30m×1,5m, save DEX para metade"),
    SpellEntry("Voo", "Fly", 3, "Transmutation", "Velocidade de voo 18m por 10 minutos, concentração"),
    SpellEntry("Tempestade de Granizo", "Sleet Storm", 3, "Conjuration", "Cilindro 6m de granizo: dif. terreno, queda, concentração"),
    SpellEntry("Contramagia", "Counterspell", 3, "Abjuration", "Reação: interrompe magia sendo lançada (automático ≤3)"),
    SpellEntry("Dissipar Magia", "Dispel Magic", 3, "Abjuration", "Remove magias em criaturas ou objetos (automático ≤3)"),
    SpellEntry("Animar Mortos", "Animate Dead", 3, "Necromancy", "Cria esqueleto ou zumbi de cadáver, controla 24h"),
    SpellEntry("Padrão Hipnótico", "Hypnotic Pattern", 3, "Illusion", "Padrão hipnótico: criaturas em 9m ficam enfeitiçadas 1 min"),
    SpellEntry("Velocidade", "Haste", 3, "Transmutation", "Velocidade ×2, +2 AC, ação bônus extra, concentração 1 min"),
    SpellEntry("Forma Gasosa", "Gaseous Form", 3, "Transmutation", "Alvo vira nuvem: voar 3m, imune a físico, concentração"),
    # Nível 4
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
    SpellEntry("Olho Arcano", "Arcane Eye", 4, "Divination", "Olho invisível voa 9m/turno, ver tudo, 1 hora"),
    SpellEntry("Porta Dimensional", "Dimension Door", 4, "Conjuration", "Teleporta até 500m (com 1 passageiro)"),
    SpellEntry("Tempestade de Gelo", "Ice Storm", 4, "Evocation", "Granizo: 2d8 contundente+4d6 cold, cilindro 6m, save DEX"),
    SpellEntry("Invisibilidade Maior", "Greater Invisibility", 4, "Illusion", "Invisibilidade que persiste ao atacar, concentração 1 min"),
    # Nível 5
    SpellEntry("Cone de Frio", "Cone of Cold", 5, "Evocation", "8d8 cold, cone 18m, save CON para metade"),
    SpellEntry("Telecinesia", "Telekinesis", 5, "Transmutation", "Move objetos/criaturas com força mental, concentração 10 min"),
    SpellEntry("Teleporte", "Teleport", 5, "Conjuration", "Teleporta grupo para local familiar (com risco de desvio)"),
    SpellEntry("Mão de Bigby", "Bigby's Hand", 5, "Evocação", "Mão arcana: soco 5d8, agarrar, empurrar, 1 minuto"),
]

_MAGIAS_CLERIGO: list[SpellEntry] = [
    # Truques (nível 0)
    SpellEntry("Chama Sagrada", "Sacred Flame", 0, "Evocation", "1d8 radiant, save DEX, ignora cobertura. +1d8 em 5/11/17"),
    SpellEntry("Luz", "Light", 0, "Evocation", "Objeto brilha como tocha por 1 hora"),
    SpellEntry("Taumaturgia", "Thaumaturgy", 0, "Transmutation", "Pequenos milagres: voz trovejante, portas, chamas, 1 min"),
    SpellEntry("Orientação", "Guidance", 0, "Divination", "Aliado ganha 1d4 em próxima verificação, concentração"),
    SpellEntry("Resistência", "Resistance", 0, "Abjuration", "Aliado adiciona 1d4 em próxima saving throw, concentração"),
    SpellEntry("Estabilizar", "Spare the Dying", 0, "Necromancy", "Criatura estabilizada em 0 HP a 9m de distância"),
    # Nível 1
    SpellEntry("Curar Ferimentos", "Cure Wounds", 1, "Evocation", "1d8+mod.WIS HP curados por toque"),
    SpellEntry("Bênção", "Bless", 1, "Enchantment", "Até 3 aliados: +1d4 em ataques e saves, 1 min, concentração"),
    SpellEntry("Infligir Ferimentos", "Inflict Wounds", 1, "Necromancy", "Toque: 3d10 necrotic; +1d10 por slot extra"),
    SpellEntry("Proteção contra o Bem e o Mal", "Protection from Evil and Good", 1, "Abjuration", "Proteção contra aberrações, mortos-vivos, fiendish, 10 min"),
    SpellEntry("Detectar Magia", "Detect Magic", 1, "Divination", "Sentir auras mágicas a 9m, concentração 10 min, ritual"),
    SpellEntry("Raio Guiador", "Guiding Bolt", 1, "Evocation", "Ranged: 4d6 radiant + advantage no próximo ataque ao alvo"),
    SpellEntry("Palavra de Cura", "Healing Word", 1, "Evocation", "Bonus action: 1d4+mod.WIS HP a alvo a 18m"),
    SpellEntry("Santuário", "Sanctuary", 1, "Abjuration", "Atacantes fazem save WIS ou escolhem outro alvo, 1 min"),
    SpellEntry("Escudo da Fé", "Shield of Faith", 1, "Abjuration", "+2 AC a aliado por 10 minutos, concentração"),
    # Nível 2
    SpellEntry("Espírito Curador", "Healing Spirit", 2, "Conjuration", "Espírito que cura 1d6 a aliados adjacentes, concentração"),
    SpellEntry("Arma Espiritual", "Spiritual Weapon", 2, "Evocation", "Arma mágica: ação bônus atacar 1d8+WIS força, 1 min"),
    SpellEntry("Silêncio", "Silence", 2, "Illusion", "Zona 6m sem som por 10 min, bloqueia magias verbais"),
    SpellEntry("Oração de Cura", "Prayer of Healing", 2, "Evocation", "Cura até 6 aliados: 2d8+WIS cada (10 min para conjurar)"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Augúrio", "Augury", 2, "Divination", "Ritual: bom/mau/misto/nada sobre ação nos próximos 30 min"),
    SpellEntry("Consagrar", "Consecrate", 2, "Necromancy", "Área de terreno sagrado, mortos-vivos com disadvantage"),
    # Nível 3
    SpellEntry("Palavra de Cura em Massa", "Mass Healing Word", 3, "Evocation", "Bonus action: 1d4+WIS a até 6 aliados a 18m"),
    SpellEntry("Remover Maldição", "Remove Curse", 3, "Abjuration", "Termina todas as maldições sobre toque"),
    SpellEntry("Revivificar", "Revivify", 3, "Necromancy", "Ressuscita morto há ≤1 minuto com 1 HP (100 po)"),
    SpellEntry("Luz do Dia", "Daylight", 3, "Evocation", "Esfera 18m de luz solar brilhante por 1 hora"),
    SpellEntry("Chamar Raios", "Call Lightning", 3, "Conjuration", "Nuvem: raio 3d10 lightning por turno, concentração 10 min"),
    SpellEntry("Animar Mortos", "Animate Dead", 3, "Necromancy", "Cria esqueleto ou zumbi de cadáver, controla 24h"),
    SpellEntry("Clarividência", "Clairvoyance", 3, "Divination", "Câmera espiritual invisível em local conhecido, 10 min"),
    # Nível 4
    SpellEntry("Banimento", "Banishment", 4, "Abjuration", "Criatura deslocada para outro plano, save CHA, concentração"),
    SpellEntry("Guardião da Fé", "Guardian of Faith", 4, "Conjuration", "Guardião 10m: 20 radiante ou sombrio a invasores"),
    SpellEntry("Liberdade de Movimento", "Freedom of Movement", 4, "Abjuration", "Aliado ignora terreno difícil e imobilização, 1 hora"),
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
    # Nível 5
    SpellEntry("Curar Ferimentos em Massa", "Mass Cure Wounds", 5, "Evocation", "Até 6 criaturas a 18m: 3d8+WIS HP curadas cada"),
    SpellEntry("Coluna de Chamas", "Flame Strike", 5, "Evocation", "Coluna de fogo divino: 4d6 fire+4d6 radiant, save CON"),
    SpellEntry("Comunhão", "Commune", 5, "Divination", "Ritual: 3 respostas sim/não da divindade"),
]

_MAGIAS_DRUIDA: list[SpellEntry] = [
    # Truques (nível 0)
    SpellEntry("Criar Chamas", "Produce Flame", 0, "Conjuration", "1d8 fire corpo a corpo ou 9m arremessado. +1d8 em 5/11/17"),
    SpellEntry("Rajada de Veneno", "Poison Spray", 0, "Conjuration", "3m alcance: 1d12 poison, save CON. +1d12 em 5/11/17"),
    SpellEntry("Orientação", "Guidance", 0, "Divination", "Aliado ganha 1d4 em próxima verificação, concentração"),
    SpellEntry("Resistência", "Resistance", 0, "Abjuration", "Aliado adiciona 1d4 em próxima saving throw, concentração"),
    SpellEntry("Congelamento", "Frostbite", 0, "Evocation", "Save CON ou 1d6 cold + disadvantage no próximo ataque"),
    SpellEntry("Chicote de Espinhos", "Thorn Whip", 0, "Transmutation", "Ataque: 1d6 piercing, puxa alvo 3m. +1d6 em 5/11/17"),
    # Nível 1
    SpellEntry("Absorver Elementos", "Absorb Elements", 1, "Abjuration", "Reação: resistência ao elemento; próximo acerto +1d6 dano"),
    SpellEntry("Criar ou Destruir Água", "Create or Destroy Water", 1, "Transmutation", "Cria 40L de água limpa ou destrói névoa/chuva"),
    SpellEntry("Curar Ferimentos", "Cure Wounds", 1, "Evocation", "1d8+mod.WIS HP curados por toque"),
    SpellEntry("Fogo das Fadas", "Faerie Fire", 1, "Evocation", "Luz: alvos visíveis, advantage em ataques contra eles, 1 min"),
    SpellEntry("Névoa Obscurecente", "Fog Cloud", 1, "Conjuration", "Esfera 6m de névoa pesada, bloqueia visão, 1 hora"),
    SpellEntry("Salto", "Jump", 1, "Transmutation", "Distância de salto ×3 por 1 minuto"),
    SpellEntry("Constrição", "Entangle", 1, "Conjuration", "Quadrado 6m de vinhas: save STR ou paralisado, concentração"),
    SpellEntry("Falar com Animais", "Speak with Animals", 1, "Divination", "Comunicar-se com animais por 10 minutos, ritual"),
    SpellEntry("Palavra de Cura", "Healing Word", 1, "Evocation", "Bonus action: 1d4+WIS HP a 18m"),
    # Nível 2
    SpellEntry("Pele de Árvore", "Barkskin", 2, "Transmutation", "AC mínima 16 por 1 hora, concentração"),
    SpellEntry("Esfera Flamejante", "Flaming Sphere", 2, "Conjuration", "Esfera flamejante: 2d6 fire aos adjacentes, 1 min"),
    SpellEntry("Silêncio", "Silence", 2, "Illusion", "Zona 6m sem som por 10 min, bloqueia magias verbais"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Passos sem Pegadas", "Pass without Trace", 2, "Abjuration", "+10 em Stealth, rastreamento impossível, concentração"),
    SpellEntry("Crescimento de Espinhos", "Spike Growth", 2, "Transmutation", "Solo 6m: terreno difícil + 2d4 por 1,5m percorrido"),
    SpellEntry("Invocar Fera", "Summon Beast", 2, "Conjuration", "Convoca espírito besta CR 1 ou menor, concentração 1 hora"),
    # Nível 3
    SpellEntry("Chamar Raios", "Call Lightning", 3, "Conjuration", "Nuvem: raio 3d10 lightning por turno, concentração 10 min"),
    SpellEntry("Mesclar-se às Rochas", "Meld into Stone", 3, "Transmutation", "Funde-se com pedra por 8 horas, ritual"),
    SpellEntry("Falar com Plantas", "Speak with Plants", 3, "Transmutation", "Plantas obedecem e informam por 10 minutos"),
    SpellEntry("Muralha de Água", "Wall of Water", 3, "Evocation", "Muro de água 9m: meia cobertura, retarda projéteis"),
    SpellEntry("Erupção de Terra", "Erupting Earth", 3, "Transmutation", "Cubo 4,5m: 3d12 contundente, save DEX, terreno difícil"),
    SpellEntry("Conjurar Animais", "Conjure Animals", 3, "Conjuration", "Convoca espíritos bestas (CR total ≤2 em 2-8 criaturas)"),
    SpellEntry("Muralha de Vento", "Wind Wall", 3, "Evocation", "Muro 15m: 3d8 contundente, saltos de projéteis, 1 min"),
    # Nível 4
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
    SpellEntry("Tempestade de Gelo", "Ice Storm", 4, "Evocation", "Granizo: 2d8 contundente+4d6 cold, cilindro 6m, save DEX"),
    SpellEntry("Liberdade de Movimento", "Freedom of Movement", 4, "Abjuration", "Aliado ignora terreno difícil e imobilização, 1 hora"),
    SpellEntry("Localizar Criatura", "Locate Creature", 4, "Divination", "Sentir criatura conhecida em 1,5km, concentração 1 hora"),
    # Nível 5
    SpellEntry("Conjurar Elemental", "Conjure Elemental", 5, "Conjuration", "Convoca elemental CR 5 (ar/terra/fogo/água), concentração"),
    SpellEntry("Contágio", "Contagion", 5, "Necromancy", "Toque: doença incapacitante após 3 saves fracassados"),
    SpellEntry("Despertar", "Awaken", 5, "Transmutation", "Besta ou planta ganha INT 10 e linguagem, 8h ritual"),
]

_MAGIAS_BARDO: list[SpellEntry] = [
    # Truques (nível 0)
    SpellEntry("Prestidigitação", "Prestidigitation", 0, "Transmutation", "Efeitos mágicos triviais, 10m de alcance"),
    SpellEntry("Zombaria Viciosa", "Vicious Mockery", 0, "Enchantment", "Save SAB ou 1d4 psychic + disadvantage no próximo ataque"),
    SpellEntry("Luz", "Light", 0, "Evocation", "Objeto brilha como tocha por 1 hora"),
    SpellEntry("Mão Mágica", "Mage Hand", 0, "Conjuration", "Mão espectral manipula objetos a 9m"),
    SpellEntry("Mensagem", "Message", 0, "Transmutation", "Sussurra mensagem a 90m, alvo pode responder uma vez"),
    SpellEntry("Globos de Luz", "Dancing Lights", 0, "Evocation", "Até 4 luzes flutuantes, ilumina 3m cada, concentração"),
    # Nível 1
    SpellEntry("Heroísmo", "Heroism", 1, "Enchantment", "Imune a medo, HP temporários = mod.CHA por turno, 1 min"),
    SpellEntry("Enfeitiçar Pessoa", "Charm Person", 1, "Enchantment", "Encanta humanoide, save WIS, dura 1 hora"),
    SpellEntry("Palavra de Cura", "Healing Word", 1, "Evocation", "Bonus action: 1d4+CHA HP a alvo a 18m"),
    SpellEntry("Sono", "Sleep", 1, "Enchantment", "5d8 HP de criaturas adormecidas (mais fracas primeiro)"),
    SpellEntry("Onda de Trovão", "Thunderwave", 1, "Evocation", "Cubo 4,5m: 2d8 thunder, save CON, empurra 3m"),
    SpellEntry("Falar com Animais", "Speak with Animals", 1, "Divination", "Comunicar-se com animais por 10 minutos, ritual"),
    SpellEntry("Detectar Magia", "Detect Magic", 1, "Divination", "Sentir auras mágicas a 9m, concentração 10 min, ritual"),
    SpellEntry("Sussurros Dissonantes", "Dissonant Whispers", 1, "Enchantment", "1 alvo: 3d6 psychic, save WIS, usa reação pra fugir"),
    # Nível 2
    SpellEntry("Invisibilidade", "Invisibility", 2, "Illusion", "Alvo invisível por 1 hora ou até atacar/lançar magia"),
    SpellEntry("Sugestão", "Suggestion", 2, "Enchantment", "Sugestão razoável compelida, save WIS, dura 8 horas"),
    SpellEntry("Silêncio", "Silence", 2, "Illusion", "Zona 6m sem som por 10 min, bloqueia magias verbais"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Despedaçar", "Shatter", 2, "Evocation", "Esfera 3m: 3d8 thunder, save CON para metade"),
    SpellEntry("Visão no Escuro", "Darkvision", 2, "Transmutation", "Alvo ganha visão no escuro 18m por 8 horas"),
    SpellEntry("Zona da Verdade", "Zone of Truth", 2, "Enchantment", "Esfera 4,5m: criaturas não podem mentir conscientemente"),
    # Nível 3
    SpellEntry("Padrão Hipnótico", "Hypnotic Pattern", 3, "Illusion", "Padrão hipnótico: criaturas em 9m ficam enfeitiçadas 1 min"),
    SpellEntry("Imagem Maior", "Major Image", 3, "Illusion", "Ilusão com som, cheiro, temperatura; concentração 10 min"),
    SpellEntry("Idiomas", "Tongues", 3, "Divination", "Falar e entender qualquer idioma por 1 hora"),
    SpellEntry("Nuvem Fétida", "Stinking Cloud", 3, "Conjuration", "Nuvem amarela 6m: save CON ou gastar ação em náusea"),
    # Nível 4
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
    SpellEntry("Confusão", "Confusion", 4, "Enchantment", "Criaturas em 3m: comportamento aleatório, save WIS 1 min"),
    SpellEntry("Porta Dimensional", "Dimension Door", 4, "Conjuration", "Teleporta até 500m (com 1 passageiro)"),
    SpellEntry("Invisibilidade Maior", "Greater Invisibility", 4, "Illusion", "Invisibilidade que persiste ao atacar, concentração 1 min"),
    # Nível 5
    SpellEntry("Sugestão em Massa", "Mass Suggestion", 5, "Enchantment", "Sugestão para até 12 criaturas, save WIS, 24 horas"),
    SpellEntry("Despistar", "Mislead", 5, "Illusion", "Torna-se invisível e cria ilusão de si, concentração 1 hora"),
]

_MAGIAS_FEITICEIRO: list[SpellEntry] = [
    # Truques (nível 0)
    SpellEntry("Raio de Fogo", "Fire Bolt", 0, "Evocation", "Ataque: 1d10 fire a 36m. +1d10 em níveis 5/11/17"),
    SpellEntry("Toque Chocante", "Shocking Grasp", 0, "Evocation", "1d8 lightning, alvo sem reação. +1d8 em 5/11/17"),
    SpellEntry("Raio de Gelo", "Ray of Frost", 0, "Evocation", "1d8 cold, velocidade -3m. +1d8 em níveis 5/11/17"),
    SpellEntry("Golpe Certeiro", "True Strike", 0, "Divination", "Concentração: advantage no próximo ataque ao alvo"),
    SpellEntry("Mão Mágica", "Mage Hand", 0, "Conjuration", "Mão espectral manipula objetos a 9m"),
    SpellEntry("Prestidigitação", "Prestidigitation", 0, "Transmutation", "Efeitos mágicos triviais, 10m de alcance"),
    # Nível 1
    SpellEntry("Míssil Mágico", "Magic Missile", 1, "Evocation", "3 dardos 1d4+1 força, sempre acertam"),
    SpellEntry("Escudo Arcano", "Shield", 1, "Abjuration", "Reação: +5 AC até próximo turno, bloqueia Magic Missile"),
    SpellEntry("Mãos Ardentes", "Burning Hands", 1, "Evocation", "3d6 fire, cone 4,5m, save DEX para metade"),
    SpellEntry("Enfeitiçar Pessoa", "Charm Person", 1, "Enchantment", "Encanta humanoide, save WIS, dura 1 hora"),
    SpellEntry("Sono", "Sleep", 1, "Enchantment", "5d8 HP de criaturas adormecidas (mais fracas primeiro)"),
    SpellEntry("Armadura Arcana", "Mage Armor", 1, "Abjuration", "AC 13+DEX por 8 horas (sem armadura)"),
    SpellEntry("Raio do Enjoo", "Ray of Sickness", 1, "Necromancy", "Ataque: 2d8 poison, save CON ou envenenado 1 turno"),
    # Nível 2
    SpellEntry("Invisibilidade", "Invisibility", 2, "Illusion", "Alvo invisível por 1 hora ou até atacar/lançar magia"),
    SpellEntry("Flecha Ácida de Melf", "Melf's Acid Arrow", 2, "Evocação", "Acerto: 4d4 acid imediato + 2d4 no próximo turno"),
    SpellEntry("Escuridão", "Darkness", 2, "Evocation", "Esfera 4,5m de escuridão mágica, bloqueia visão no escuro"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Despedaçar", "Shatter", 2, "Evocation", "Esfera 3m: 3d8 thunder, save CON para metade"),
    SpellEntry("Sugestão", "Suggestion", 2, "Enchantment", "Sugestão razoável compelida, save WIS, dura 8 horas"),
    # Nível 3
    SpellEntry("Bola de Fogo", "Fireball", 3, "Evocation", "8d6 fire, esfera 6m, save DEX para metade, 45m"),
    SpellEntry("Relâmpago", "Lightning Bolt", 3, "Evocation", "8d6 lightning, linha 30m×1,5m, save DEX para metade"),
    SpellEntry("Velocidade", "Haste", 3, "Transmutation", "Velocidade ×2, +2 AC, ação bônus extra, concentração 1 min"),
    SpellEntry("Contramagia", "Counterspell", 3, "Abjuration", "Reação: interrompe magia sendo lançada (automático ≤3)"),
    SpellEntry("Padrão Hipnótico", "Hypnotic Pattern", 3, "Illusion", "Padrão hipnótico: criaturas em 9m ficam enfeitiçadas 1 min"),
    # Nível 4
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
    SpellEntry("Porta Dimensional", "Dimension Door", 4, "Conjuration", "Teleporta até 500m (com 1 passageiro)"),
    SpellEntry("Tempestade de Gelo", "Ice Storm", 4, "Evocation", "Granizo: 2d8 contundente+4d6 cold, cilindro 6m, save DEX"),
    # Nível 5
    SpellEntry("Cone de Frio", "Cone of Cold", 5, "Evocation", "8d8 cold, cone 18m, save CON para metade"),
    SpellEntry("Telecinesia", "Telekinesis", 5, "Transmutation", "Move objetos/criaturas com força mental, concentração 10 min"),
]

_MAGIAS_BRUXO: list[SpellEntry] = [
    # Truques (nível 0)
    SpellEntry("Rajada Mística", "Eldritch Blast", 0, "Evocation", "1 raio 1d10 força a 36m. 2 em nível 5, 3 em 11, 4 em 17"),
    SpellEntry("Toque Arrepiante", "Chill Touch", 0, "Necromancy", "1d8 necrotic, alvo não regenera HP até seu próximo turno"),
    SpellEntry("Mão Mágica", "Mage Hand", 0, "Conjuration", "Mão espectral manipula objetos a 9m"),
    SpellEntry("Rajada de Veneno", "Poison Spray", 0, "Conjuration", "3m: 1d12 poison, save CON. +1d12 em 5/11/17"),
    SpellEntry("Ilusão Menor", "Minor Illusion", 0, "Illusion", "Som ou imagem estática em cubo 1,5m por 1 minuto"),
    # Nível 1
    SpellEntry("Maldição", "Hex", 1, "Enchantment", "Amaldiçoa alvo: +1d6 necrotic nos ataques, disadvantage em atrib."),
    SpellEntry("Enfeitiçar Pessoa", "Charm Person", 1, "Enchantment", "Encanta humanoide, save WIS, dura 1 hora"),
    SpellEntry("Braços de Hadar", "Arms of Hadar", 1, "Conjuration", "Tentáculos 3m: 2d6 necrotic, save STR, sem reações 1 turno"),
    SpellEntry("Raio do Enjoo", "Ray of Sickness", 1, "Necromancy", "Ataque: 2d8 poison, save CON ou envenenado 1 turno"),
    SpellEntry("Escudo Arcano", "Shield", 1, "Abjuration", "Reação: +5 AC até próximo turno, bloqueia Magic Missile"),
    # Nível 2
    SpellEntry("Escuridão", "Darkness", 2, "Evocation", "Esfera 4,5m de escuridão mágica, bloqueia visão no escuro"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Invisibilidade", "Invisibility", 2, "Illusion", "Alvo invisível por 1 hora ou até atacar/lançar magia"),
    SpellEntry("Sugestão", "Suggestion", 2, "Enchantment", "Sugestão razoável compelida, save WIS, dura 8 horas"),
    SpellEntry("Sombra de Moil", "Shadow of Moil", 2, "Necromancy", "Ataques contra você têm disadvantage, causar escuridão"),
    SpellEntry("Força Fantasmagórica", "Phantasmal Force", 2, "Illusion", "Ilusão que parece real ao alvo, 1d6 por turno, 1 min"),
    # Nível 3
    SpellEntry("Padrão Hipnótico", "Hypnotic Pattern", 3, "Illusion", "Padrão hipnótico: criaturas em 9m ficam enfeitiçadas 1 min"),
    SpellEntry("Voo", "Fly", 3, "Transmutation", "Velocidade de voo 18m por 10 minutos, concentração"),
    SpellEntry("Contramagia", "Counterspell", 3, "Abjuration", "Reação: interrompe magia sendo lançada (automático ≤3)"),
    SpellEntry("Forma Gasosa", "Gaseous Form", 3, "Transmutation", "Alvo vira nuvem: voar 3m, imune a físico, concentração"),
    SpellEntry("Animar Mortos", "Animate Dead", 3, "Necromancy", "Cria esqueleto ou zumbi de cadáver, controla 24h"),
    # Nível 4
    SpellEntry("Banimento", "Banishment", 4, "Abjuration", "Criatura deslocada para outro plano, save CHA, concentração"),
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
    SpellEntry("Porta Dimensional", "Dimension Door", 4, "Conjuration", "Teleporta até 500m (com 1 passageiro)"),
    # Nível 5
    SpellEntry("Contato Extraplanar", "Contact Other Plane", 5, "Divination", "Ritual: 5 perguntas a entidade extraplanar (save INT ou insanidade)"),
    SpellEntry("Dominar Pessoa", "Dominate Person", 5, "Enchantment", "Controla humanoide: save WIS, 1 minuto, concentração"),
]

_MAGIAS_PALADINO: list[SpellEntry] = [
    # Nível 1
    SpellEntry("Bênção", "Bless", 1, "Enchantment", "Até 3 aliados: +1d4 em ataques e saves, 1 min, concentração"),
    SpellEntry("Curar Ferimentos", "Cure Wounds", 1, "Evocation", "1d8+mod.CHA HP curados por toque"),
    SpellEntry("Proteção contra o Bem e o Mal", "Protection from Evil and Good", 1, "Abjuration", "Proteção contra aberrações, mortos-vivos, fiendish, 10 min"),
    SpellEntry("Comando", "Command", 1, "Enchantment", "1 palavra: humanoide obedece por 1 turno, save WIS"),
    SpellEntry("Identificar", "Identify", 1, "Divination", "Revela propriedades mágicas de item, ritual, 1 min"),
    SpellEntry("Escudo da Fé", "Shield of Faith", 1, "Abjuration", "+2 AC a aliado por 10 minutos, concentração"),
    SpellEntry("Destruição Colérica", "Wrathful Smite", 1, "Evocation", "Próximo acerto: +1d6 psychic, alvo fica amedrontado"),
    # Nível 2
    SpellEntry("Arma Mágica", "Magic Weapon", 2, "Transmutation", "Arma não-mágica vira mágica +1 por 1 hora, concentração"),
    SpellEntry("Zona da Verdade", "Zone of Truth", 2, "Enchantment", "Esfera 4,5m: criaturas não podem mentir conscientemente"),
    SpellEntry("Restauração Menor", "Lesser Restoration", 2, "Abjuration", "Remove uma doença, condição de cegueira, surdez, paralisia"),
    SpellEntry("Encontrar Corcel", "Find Steed", 2, "Conjuration", "Convoca corcel espiritual leal como bonded companion"),
    SpellEntry("Imobilizar Pessoa", "Hold Person", 2, "Enchantment", "Humanoide paralisado, save WIS a cada turno, 1 minuto"),
    SpellEntry("Proteção contra Veneno", "Protection from Poison", 2, "Abjuration", "Anula/suspende veneno, resistência a dano veneno, 1 hora"),
    # Nível 3
    SpellEntry("Revivificar", "Revivify", 3, "Necromancy", "Ressuscita morto há ≤1 minuto com 1 HP (100 po)"),
    SpellEntry("Farol de Esperança", "Beacon of Hope", 3, "Abjuration", "Aliados: advantage em SAB e morte saves, max HP em curas"),
    SpellEntry("Dissipar Magia", "Dispel Magic", 3, "Abjuration", "Remove magias em criaturas ou objetos (automático ≤3)"),
    SpellEntry("Destruição Cegante", "Blinding Smite", 3, "Evocation", "Próximo acerto: +3d8 radiant, alvo fica cego, save CON"),
    SpellEntry("Criar Alimento e Água", "Create Food and Water", 3, "Conjuration", "Cria comida e água para 15 pessoas por 1 dia"),
    # Nível 4
    SpellEntry("Banimento", "Banishment", 4, "Abjuration", "Criatura deslocada para outro plano, save CHA, concentração"),
    SpellEntry("Liberdade de Movimento", "Freedom of Movement", 4, "Abjuration", "Aliado ignora terreno difícil e imobilização, 1 hora"),
    SpellEntry("Metamorfose", "Polymorph", 4, "Transmutation", "Transforma criatura em besta, usa HP da forma, concentração"),
]

_MAGIAS_RANGER: list[SpellEntry] = [
    # Nível 1
    SpellEntry("Absorver Elementos", "Absorb Elements", 1, "Abjuration", "Reação: resistência ao elemento; próximo acerto +1d6 dano"),
    SpellEntry("Alarme", "Alarm", 1, "Abjuration", "Alerta mental/sonoro se criaturas entram na zona, ritual"),
    SpellEntry("Curar Ferimentos", "Cure Wounds", 1, "Evocation", "1d8+mod.WIS HP curados por toque"),
    SpellEntry("Névoa Obscurecente", "Fog Cloud", 1, "Conjuration", "Esfera 6m de névoa pesada, bloqueia visão, 1 hora"),
    SpellEntry("Passos Longos", "Longstrider", 1, "Transmutation", "Velocidade +3m por 1 hora"),
    SpellEntry("Laço", "Snare", 1, "Abjuration", "Armadilha mágica no chão: imobiliza, save DEX, 8 horas"),
    SpellEntry("Falar com Animais", "Speak with Animals", 1, "Divination", "Comunicar-se com animais por 10 minutos, ritual"),
    SpellEntry("Marca do Caçador", "Hunter's Mark", 1, "Adivinhação", "Marca alvo: +1d6 em ataques, advantage em rastrear, 1 hora"),
    # Nível 2
    SpellEntry("Passos sem Pegadas", "Pass without Trace", 2, "Abjuration", "+10 em Stealth, rastreamento impossível, concentração"),
    SpellEntry("Localizar Animais ou Plantas", "Locate Animals or Plants", 2, "Divination", "Ritual: sentir espécie conhecida em 8km, mais próxima"),
    SpellEntry("Restauração Menor", "Lesser Restoration", 2, "Abjuration", "Remove uma doença, condição de cegueira, surdez, paralisia"),
    SpellEntry("Visão no Escuro", "Darkvision", 2, "Transmutation", "Alvo ganha visão no escuro 18m por 8 horas"),
    SpellEntry("Crescimento de Espinhos", "Spike Growth", 2, "Transmutation", "Solo 6m: terreno difícil + 2d4 por 1,5m percorrido"),
    SpellEntry("Silêncio", "Silence", 2, "Illusion", "Zona 6m sem som por 10 min, bloqueia magias verbais"),
    # Nível 3
    SpellEntry("Conjurar Rajada", "Conjure Barrage", 3, "Conjuration", "Cone 18m de projéteis: 3d8 do tipo da arma, save DEX"),
    SpellEntry("Proteção contra Energia", "Protection from Energy", 3, "Abjuration", "Resistência a tipo de dano elemental, concentração 1 hora"),
    SpellEntry("Muralha de Vento", "Wind Wall", 3, "Evocation", "Muro 15m: 3d8 contundente, saltos de projéteis, 1 min"),
    SpellEntry("Conjurar Animais", "Conjure Animals", 3, "Conjuration", "Convoca espíritos bestas (CR total ≤2 em 2-8 criaturas)"),
]


# ── Dicionário principal: classe (lowercase) → lista de SpellEntry ────────────
SPELLS_POR_CLASSE: dict[str, list[SpellEntry]] = {
    "wizard":       _MAGIAS_MAGO,
    "cleric":    _MAGIAS_CLERIGO,
    "druid":     _MAGIAS_DRUIDA,
    "bard":      _MAGIAS_BARDO,
    "sorcerer": _MAGIAS_FEITICEIRO,
    "warlock":      _MAGIAS_BRUXO,
    "paladin":   _MAGIAS_PALADINO,
    "ranger":     _MAGIAS_RANGER,
}


# ── Progressão de Magias por Classe e Nível de Personagem ────────────────────
#
# Baseado nas tabelas do SRD 5e (System Reference Document).
# "magias": número máximo de magias conhecidas/preparadas (usa nível+3 como
#   aproximação para classes que preparam — Clérigo, Druida, Paladino, Ranger).
# "nivel_max": nível máximo de spell slot disponível para o personagem.
# Conjuradores plenos: Mago, Bardo, Clérigo, Druida, Feiticeiro.
# Meio-conjuradores: Paladino, Ranger (começam com magia no nível 2).
# Invocações especiais: Bruxo (slots únicos, número fixo).

def _prog_pleno(truques_por_nivel: list[int], magias_por_nivel: list[int]) -> dict[int, dict]:
    """Gera tabela de progressão para full casters."""
    # nivel_max por nível de personagem (full caster SRD)
    nivel_max_full = [1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,9,9]
    tabela: dict[int, dict] = {}
    for i in range(10):
        nivel_pers = i + 1
        tabela[nivel_pers] = {
            "truques": truques_por_nivel[i],
            "magias": magias_por_nivel[i],
            "nivel_max": nivel_max_full[i],
        }
    return tabela


PROGRESSAO_MAGIAS: dict[str, dict[int, dict]] = {
    "wizard": {
        1: {"truques": 3, "magias": 6,  "nivel_max": 1},
        2: {"truques": 3, "magias": 8,  "nivel_max": 1},
        3: {"truques": 3, "magias": 10, "nivel_max": 2},
        4: {"truques": 4, "magias": 12, "nivel_max": 2},
        5: {"truques": 4, "magias": 14, "nivel_max": 3},
        6: {"truques": 4, "magias": 16, "nivel_max": 3},
        7: {"truques": 4, "magias": 18, "nivel_max": 4},
        8: {"truques": 4, "magias": 20, "nivel_max": 4},
        9: {"truques": 4, "magias": 22, "nivel_max": 5},
        10: {"truques": 5, "magias": 24, "nivel_max": 5},
    },
    # Clérigo e Druida: preparam nível+mod.SAB, aqui usa nível+3 como aproximação
    "cleric": {
        1: {"truques": 3, "magias": 4,  "nivel_max": 1},
        2: {"truques": 3, "magias": 5,  "nivel_max": 1},
        3: {"truques": 3, "magias": 6,  "nivel_max": 2},
        4: {"truques": 4, "magias": 7,  "nivel_max": 2},
        5: {"truques": 4, "magias": 8,  "nivel_max": 3},
        6: {"truques": 4, "magias": 9,  "nivel_max": 3},
        7: {"truques": 4, "magias": 10, "nivel_max": 4},
        8: {"truques": 4, "magias": 11, "nivel_max": 4},
        9: {"truques": 4, "magias": 12, "nivel_max": 5},
        10: {"truques": 5, "magias": 13, "nivel_max": 5},
    },
    "druid": {
        1: {"truques": 2, "magias": 4,  "nivel_max": 1},
        2: {"truques": 2, "magias": 5,  "nivel_max": 1},
        3: {"truques": 2, "magias": 6,  "nivel_max": 2},
        4: {"truques": 3, "magias": 7,  "nivel_max": 2},
        5: {"truques": 3, "magias": 8,  "nivel_max": 3},
        6: {"truques": 3, "magias": 9,  "nivel_max": 3},
        7: {"truques": 3, "magias": 10, "nivel_max": 4},
        8: {"truques": 3, "magias": 11, "nivel_max": 4},
        9: {"truques": 3, "magias": 12, "nivel_max": 5},
        10: {"truques": 4, "magias": 13, "nivel_max": 5},
    },
    "bard": {
        1: {"truques": 2, "magias": 4,  "nivel_max": 1},
        2: {"truques": 2, "magias": 5,  "nivel_max": 1},
        3: {"truques": 2, "magias": 6,  "nivel_max": 2},
        4: {"truques": 3, "magias": 7,  "nivel_max": 2},
        5: {"truques": 3, "magias": 8,  "nivel_max": 3},
        6: {"truques": 3, "magias": 9,  "nivel_max": 3},
        7: {"truques": 3, "magias": 10, "nivel_max": 4},
        8: {"truques": 3, "magias": 11, "nivel_max": 4},
        9: {"truques": 3, "magias": 12, "nivel_max": 5},
        10: {"truques": 4, "magias": 14, "nivel_max": 5},
    },
    "sorcerer": {
        1: {"truques": 4, "magias": 2,  "nivel_max": 1},
        2: {"truques": 4, "magias": 3,  "nivel_max": 1},
        3: {"truques": 4, "magias": 4,  "nivel_max": 2},
        4: {"truques": 5, "magias": 5,  "nivel_max": 2},
        5: {"truques": 5, "magias": 6,  "nivel_max": 3},
        6: {"truques": 5, "magias": 7,  "nivel_max": 3},
        7: {"truques": 5, "magias": 8,  "nivel_max": 4},
        8: {"truques": 5, "magias": 9,  "nivel_max": 4},
        9: {"truques": 5, "magias": 10, "nivel_max": 5},
        10: {"truques": 6, "magias": 11, "nivel_max": 5},
    },
    # Bruxo: número especial de slots "pacto" — usa "magias" como conhecidas
    "warlock": {
        1: {"truques": 2, "magias": 2,  "nivel_max": 1},
        2: {"truques": 2, "magias": 3,  "nivel_max": 1},
        3: {"truques": 2, "magias": 4,  "nivel_max": 2},
        4: {"truques": 3, "magias": 5,  "nivel_max": 2},
        5: {"truques": 3, "magias": 6,  "nivel_max": 3},
        6: {"truques": 3, "magias": 7,  "nivel_max": 3},
        7: {"truques": 3, "magias": 8,  "nivel_max": 4},
        8: {"truques": 3, "magias": 9,  "nivel_max": 4},
        9: {"truques": 3, "magias": 10, "nivel_max": 5},
        10: {"truques": 4, "magias": 10, "nivel_max": 5},
    },
    # Meio-conjuradores: nível 1 sem magia, progresso mais lento
    "paladin": {
        1: {"truques": 0, "magias": 0,  "nivel_max": 0},
        2: {"truques": 0, "magias": 4,  "nivel_max": 1},
        3: {"truques": 0, "magias": 6,  "nivel_max": 1},
        4: {"truques": 0, "magias": 7,  "nivel_max": 2},
        5: {"truques": 0, "magias": 8,  "nivel_max": 2},
        6: {"truques": 0, "magias": 9,  "nivel_max": 3},
        7: {"truques": 0, "magias": 10, "nivel_max": 3},
        8: {"truques": 0, "magias": 11, "nivel_max": 3},
        9: {"truques": 0, "magias": 12, "nivel_max": 4},
        10: {"truques": 0, "magias": 13, "nivel_max": 4},
    },
    "ranger": {
        1: {"truques": 0, "magias": 0,  "nivel_max": 0},
        2: {"truques": 0, "magias": 2,  "nivel_max": 1},
        3: {"truques": 0, "magias": 3,  "nivel_max": 1},
        4: {"truques": 0, "magias": 3,  "nivel_max": 1},
        5: {"truques": 0, "magias": 4,  "nivel_max": 2},
        6: {"truques": 0, "magias": 4,  "nivel_max": 2},
        7: {"truques": 0, "magias": 5,  "nivel_max": 2},
        8: {"truques": 0, "magias": 5,  "nivel_max": 2},
        9: {"truques": 0, "magias": 6,  "nivel_max": 3},
        10: {"truques": 0, "magias": 6, "nivel_max": 3},
    },
}


# ── Funções públicas ──────────────────────────────────────────────────────────

def _chave_de_classe(classe: str) -> str:
    """Chave das tabelas ("wizard"), venha a classe em PT, EN ou no feminino."""
    return normalizar_classe(classe).lower()


def spells_da_classe(classe: str) -> list[SpellEntry]:
    """Retorna todas as spells disponíveis para a classe (lowercase).

    Args:
        classe: Nome da classe em lowercase (ex: "wizard", "cleric", "druid"; PT também entra).

    Returns:
        Lista de SpellEntry, vazia se a classe não for spellcaster ou desconhecida.
    """
    return SPELLS_POR_CLASSE.get(_chave_de_classe(classe), [])


def spells_por_nivel(classe: str, nivel_spell: int) -> list[SpellEntry]:
    """Filtra spells da classe por nível de magia.

    Args:
        classe: Nome da classe em lowercase.
        nivel_spell: Nível da spell (0=truques, 1-9=nível de magia).

    Returns:
        Lista filtrada de SpellEntry com o nível especificado.
    """
    return [s for s in spells_da_classe(classe) if s.nivel == nivel_spell]


def limite_progressao(classe: str, nivel_personagem: int) -> dict:
    """Retorna limites de magias para a classe no nível do personagem.

    Args:
        classe: Nome da classe em lowercase.
        nivel_personagem: Nível do personagem (1-20). Clampado ao range da tabela.

    Returns:
        Dict {"truques": N, "magias": N, "nivel_max": N}.
        Nível fora do range retorna o limite mais próximo (1 ou 10 — máximo da tabela).
        Classe desconhecida retorna {"truques": 0, "magias": 0, "nivel_max": 0}.
    """
    tabela = PROGRESSAO_MAGIAS.get(_chave_de_classe(classe))
    if tabela is None:
        return {"truques": 0, "magias": 0, "nivel_max": 0}
    # Clampa ao range disponível (1–10 na tabela atual)
    nivel_clamped = max(1, min(10, nivel_personagem))
    return tabela[nivel_clamped]


def nivel_da_spell(nome: str, classe: str) -> int | None:
    """Busca o nível de uma spell pelo nome (EN ou PT) dentro da classe.

    Útil para o prompt_builder formatar magias conhecidas por nível.

    Args:
        nome: Nome da magia em qualquer idioma (case-insensitive).
        classe: Classe do personagem em lowercase.

    Returns:
        Nível da spell (0=truque), ou None se não encontrada.
    """
    nome_en = canonizar_magia(nome)
    for spell in spells_da_classe(classe):
        if spell.nome_en == nome_en:
            return spell.nivel
    return None


# Magia OFENSIVA = desc_curta menciona dado de dano com TIPO de dano ("1d10
# força", "8d6 fogo"). "5d8 PV de criaturas" (Sono) não casa — PV não é tipo.
# Usado pela regra ampliada de combate (decisão 01/07): citar uma magia de dano
# conhecida em combate é declaração de ataque.
_RE_DANO_TIPADO = re.compile(
    r"\d+d\d+(?:\s*\+\s*\d+)?\s+"
    r"(?:forca|força|fogo|frio|eletrico|elétrico|acido|ácido|radiante|"
    r"necrotico|necrótico|trovao|trovão|veneno|cortante|perfurante|"
    r"psiquico|psíquico|concussao|concussão|"
    r"acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|"
    r"psychic|radiant|slashing|thunder)\b",
    re.IGNORECASE,
)


def spell_e_ofensiva(nome: str) -> bool:
    """True se a magia (qualquer classe) causa dano direto pela desc_curta.

    Case-insensitive; procura em TODAS as classes (o mesmo nome pode aparecer
    em várias listas — basta uma versão ofensiva). Nome desconhecido → False.
    """
    nome_en = canonizar_magia(nome)
    if not nome_en:
        return False
    for lista in SPELLS_POR_CLASSE.values():
        for spell in lista:
            if spell.nome_en == nome_en and _RE_DANO_TIPADO.search(spell.desc_curta):
                return True
    return False


# ── Tabelas de spell slots SRD 5e (espelha CharacterSheet.tsx) ───────────────

# Full casters (Mago, Clérigo, Druida, Bardo, Feiticeiro): slots por nível de personagem
# Índice 0 = nível 1 do personagem. Lista interna: slots por nível de spell (1-based index).
_SLOTS_CONJURADOR_PLENO: list[list[int]] = [
    [2],                # nível 1
    [3],                # nível 2
    [4, 2],             # nível 3
    [4, 3],             # nível 4
    [4, 3, 2],          # nível 5
    [4, 3, 3],          # nível 6
    [4, 3, 3, 1],       # nível 7
    [4, 3, 3, 2],       # nível 8
    [4, 3, 3, 3, 1],    # nível 9
    [4, 3, 3, 3, 2],    # nível 10
]

# Half casters (Paladino, Ranger): slots começam no nível 2
_SLOTS_MEIO_CONJURADOR: list[list[int]] = [
    [],                 # nível 1 — sem slots
    [2],                # nível 2
    [3],                # nível 3
    [3],                # nível 4
    [4, 2],             # nível 5
    [4, 3],             # nível 6
    [4, 3, 2],          # nível 7
    [4, 3, 3],          # nível 8
    [4, 3, 3, 1],       # nível 9
    [4, 3, 3, 2],       # nível 10
]

# Bruxo: Pact Magic — (nível_do_slot, qtd_slots) por nível de personagem
_SLOTS_BRUXO: list[tuple[int, int]] = [
    (1, 1), (1, 2), (2, 2), (2, 2), (3, 2),
    (3, 2), (4, 2), (4, 2), (5, 2), (5, 2),
]

_FULL_CASTERS = {"wizard", "cleric", "druid", "bard", "sorcerer"}
_HALF_CASTERS = {"paladin", "ranger"}


def slots_padrao(classe: str, nivel_personagem: int) -> dict[int, dict[str, int]]:
    """Retorna spell slots padrão SRD 5e para a classe e nível do personagem.

    Usado para inicializar WorkingMemory quando o frontend não envia spell_slots
    (ex: personagem recém-criado ou restaurado de sessão sem estado salvo).

    Args:
        classe: Nome da classe do personagem (qualquer case).
        nivel_personagem: Nível do personagem (1–10+, clampado a 10).

    Returns:
        dict[nivel_spell, {"current": N, "max": N}]
        Retorna {} para classes sem casting (Guerreiro, Bárbaro, etc.).

    Exemplos:
        slots_padrao("Wizard", 3)
        # → {1: {"current": 4, "max": 4}, 2: {"current": 2, "max": 2}}
        slots_padrao("Warlock", 3)
        # → {2: {"current": 2, "max": 2}}
        slots_padrao("Fighter", 3)
        # → {}
    """
    # SLOT-CLASSE-SEM-ACENTO-1 (10/08): "clerigo" sem acento devolvia {} — clérigo
    # sem NENHUM slot, calado. Por isso a chave sai sempre da fonte única.
    classe_lower = _chave_de_classe(classe)
    # Índice na tabela — clampa em 10 (máx suportado)
    idx = max(0, min(9, nivel_personagem - 1))

    if classe_lower == "warlock":
        nivel_slot, qtd = _SLOTS_BRUXO[idx]
        return {nivel_slot: {"current": qtd, "max": qtd}}

    if classe_lower in _FULL_CASTERS:
        tabela = _SLOTS_CONJURADOR_PLENO
    elif classe_lower in _HALF_CASTERS:
        tabela = _SLOTS_MEIO_CONJURADOR
    else:
        return {}  # Não-conjurador

    linha = tabela[idx]
    resultado: dict[int, dict[str, int]] = {}
    for i, max_slots in enumerate(linha):
        if max_slots > 0:
            nivel_spell = i + 1
            resultado[nivel_spell] = {"current": max_slots, "max": max_slots}
    return resultado
