"""
Detecta que o jogador DECLAROU lançar uma magia da ficha dele.

Por que existe: até 09/08 o gatilho era uma lista de seis verbos (`lanço`,
    `conjuro`, `uso a magia`, `uso o feitiço`, `casto`, `castando`). Um Clérigo
    nível 3 conjurou uma sessão inteira e a engine registrou ZERO eventos — os
    slots terminaram intactos e o Mestre levou dois turnos pra entender.
Dependências: nenhuma (regex puro, sem I/O, sem LLM). ADR-007, decisão 2.
Armadilha: o gatilho é a DECLARAÇÃO, não o nome. Dizer "Luz" no meio de uma
    frase não é conjurar — 37 dos 154 nomes PT-BR têm uma palavra só e vários são
    prosa comum ("Luz", "Guia", "Conselho", "Mensagem"). Exigir o verbo de
    lançamento é o que impede "a luz da tocha tremeluz" de queimar um slot.

⚠️ ESTA LÓGICA É ESPECÍFICA DE D&D 5e. O Beltrami declarou em 09/08 que o schema
universal futuro pode usar OUTRA lógica por sistema — um sistema sem "conjuração"
(Call of Cthulhu, PbtA) não tem verbo de casting nem lista de magias. Quando o
`RuleSystem` virar consumidor real, este módulo é um dos que passa por trás dele.

Exemplo:
    detectar_conjuracao("eu uso Hex no bandido", ["Hex"])      # → "Hex"
    detectar_conjuracao("vou cantar Bênção", ["Bless"])        # → "Bless"
    detectar_conjuracao("a luz da tocha tremeluz", ["Light"])  # → None
"""

from __future__ import annotations

import re
import unicodedata

from engine.magic.nomes_magia import canonizar_magia, formas_de_magia

# A REGRA: verbo de lançamento + magia da ficha.
#
# Correção de rota (09/08): a primeira versão fazia o NOME ser o gatilho primário
# e o verbo ser reforço. Funcionava, mas exigia uma lista de nomes "ambíguos" pra
# não transformar "a luz da tocha" em conjuração — sintoma de que a regra estava
# no lugar errado. Exigir a declaração resolve a causa, e nenhum nome precisa
# mais ser marcado como perigoso.
_VERBOS_CASTING: tuple[str, ...] = (
    # lançar / conjurar / invocar
    "lanco", "lancar", "lancando", "conjuro", "conjurar", "conjurando",
    "invoco", "invocar", "invocando", "evoco", "evocar",
    # usar — a forma mais natural em português falado.
    # ⚠️ `utilizar` custou o gate inteiro do P16 (playtest 10/08): o jogador disse
    # "vou UTILIZAR a marca do caçador", a magia estava na ficha, a mecânica
    # resolvia — e a detecção devolveu None porque só `usar` estava aqui. Zero
    # conjurações em 26 turnos por causa de uma palavra. Sinônimo que falta neste
    # tupla não falha alto: falha como se a magia não existisse.
    "uso", "usar", "usando",
    "utilizo", "utilizar", "utilizando",
    "emprego", "empregar", "empregando",
    # o jogador também DECLARA a intenção sem verbo de conjuração próprio —
    # "vou de bola de fogo", "solto uma bola de fogo", "disparo chama sagrada"
    "solto", "soltar", "soltando", "disparo", "disparar", "disparando",
    "ativo", "ativar", "ativando",
    # castar — anglicismo comum de mesa
    "casto", "castar", "castando",
    # canalizar / recitar / cantar / entoar / rezar — o vocabulário de clérigo,
    # druida e bardo, que a lista original ignorava inteira
    "canalizo", "canalizar", "canalizando",
    "recito", "recitar", "recitando",
    "canto", "cantar", "cantando", "entoo", "entoar", "entoando",
    "rezo", "rezar", "rezando",
)
_RE_VERBO = re.compile(
    r"\b(?:" + "|".join(re.escape(v) for v in _VERBOS_CASTING) + r")\b",
    re.IGNORECASE,
)

# Stem mínimo pra casar conjugação de nome-verbo ("Abençoar" → "abençoo").
# Curto demais casa qualquer coisa; 5 é o que separa "abenç" de "cur".
_MIN_STEM = 5


def _normalizar(texto: str) -> str:
    """minúsculas sem acento — a transcrição de voz não é confiável com acento."""
    nfd = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


# Magias cujo nome PT é verbo de uso comum. Conjugar "arrombo a porta" ou
# "desperto" não pode lançar Knock nem Awaken: aqui o verbo de conjuração é exigido.
_VERBO_COMUM: frozenset[str] = frozenset({
    "Awaken", "Contagion", "Entangle", "Knock", "Mislead", "Shatter",
    "Sleep", "Spare the Dying",
})


def _stem_verbal(nome_norm: str) -> str | None:
    """Radical de um nome que É um verbo no infinitivo ('abencoar' → 'abenc').

    Magia cujo nome é verbo é conjugada pelo jogador: ele não diz "uso Abençoar",
    diz "abençoo". Conjugar o nome JÁ é declarar o lançamento — por isso este é
    o único caso que dispensa verbo separado.
    """
    if " " in nome_norm:
        return None
    for fim in ("ar", "er", "ir"):
        if nome_norm.endswith(fim):
            stem = nome_norm[: -len(fim)]
            return stem if len(stem) >= _MIN_STEM else None
    return None


def detectar_conjuracao(
    texto_jogador: str, spells_conhecidas: list[str] | None
) -> str | None:
    """Nome (inglês) da magia que o jogador DECLAROU lançar, ou None.

    A regra é uma só: **verbo de lançamento + magia da ficha**. "eu uso Hex",
    "casto Hex", "vou cantar Hex" — todas declaram o ato. O nome sozinho não
    basta.

    Única exceção: magia cujo nome é VERBO ("Abençoar" → "abençoo o grupo"). Aí
    o jogador conjuga o próprio nome, e conjugar já é declarar.

    Só casa magia que está na ficha DO JOGADOR — mitigação do ADR-007 contra NPC
    ou lugar com nome de magia, e o que mantém a decisão 6 (magia fora da ficha
    continua negada). Quando dois nomes casam, ganha o mais específico:
    "Palavra de Cura" não pode cair em "Cura".
    """
    if not spells_conhecidas:
        return None
    texto_norm = _normalizar(texto_jogador)
    if not texto_norm:
        return None
    tem_verbo = bool(_RE_VERBO.search(texto_norm))

    candidatos: list[tuple[int, str]] = []
    for nome in spells_conhecidas:
        # A ficha guarda o inglês, mas a mesa fala nos DOIS idiomas (pedido do
        # Beltrami, 09/08): "uso Hex" e "uso Maldição Hex" são a mesma conjuração.
        en = canonizar_magia(nome)
        formas = formas_de_magia(nome)
        citadas = [f for f in formas if re.search(rf"\b{re.escape(f)}\b", texto_norm)]
        if citadas and tem_verbo:
            candidatos.append((max(map(len, citadas)), en))
            continue
        if citadas or en in _VERBO_COMUM:
            continue
        # Só nome PT se conjuga; o stem do inglês casaria com palavra qualquer.
        stems = {_stem_verbal(f) for f in formas if f != _normalizar(en)} - {None}
        if any(re.search(rf"\b{re.escape(str(s))}\w*", texto_norm) for s in stems):
            candidatos.append((0, en))

    if not candidatos:
        return None
    # A forma mais longa citada é a mais específica.
    return max(candidatos, key=lambda c: c[0])[1]
