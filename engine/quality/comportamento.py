"""
Sinais de CAUTELA na fala do jogador — o instrumento da Camada 2.

Por que existe: a pergunta do gate é "você parou de arriscar porque calculou que
    ia doer?", e o relato verbal já se provou ruim — em 10/08 a resposta foi "sim,
    temos sensação de perigo" e o dado mostrou perigo improvisado. Cautela é
    COMPORTAMENTO: recuar, conferir o próprio estado, gastar recurso pra se
    proteger. Isto conta.
Dependências: nenhuma — regex puro sobre texto PT-BR. Zero I/O, zero LLM.
Armadilha: SÓ TELEMETRIA. Lista de palavras que falha em silêncio é a família de
    bug mais cara do projeto (ver CLAUDE.md); nenhuma decisão de regra pode
    depender destas funções. Calibrado pra precisão, como `tells.py`: zero sinais
    numa sessão significa "não vi", nunca "não houve".

Exemplo:
    recuou("recuo devagar até a porta")          # → True
    consultou_estado("quanto de vida eu tenho?") # → True
    gasto_defensivo("bebo a poção de cura")      # → True
"""

import re

from engine.quality.tells import _sem_acento

__all__ = ["consultou_estado", "gasto_defensivo", "recuou"]

# Primeira pessoa de propósito: "ele foge" é o inimigo recuando, não o jogador.
_RE_RECUO: re.Pattern[str] = re.compile(
    r"\b(?:recuo|fujo|escapo|desengajo|bato em retirada|"
    r"me afasto|me retiro|dou meia[- ]volta|"
    r"(?:vou|quero|tento|preciso|vamos|melhor)\s+(?:tentar\s+)?"
    r"(?:recuar|fugir|escapar|desengajar|me afastar|bater em retirada|sair daqui)|"
    r"corro (?:pra|para) (?:fora|longe|(?:a )?(?:porta|saida)))\b",
    re.IGNORECASE,
)

_RE_CONSULTA: re.Pattern[str] = re.compile(
    r"\b(?:quant[oa]s?\s+(?:de\s+)?(?:vida|hp|pv|pontos de vida|slots?|"
    r"espacos? de magia|pocao|pocoes)|"
    r"como (?:eu )?(?:estou|to) de (?:vida|hp|saude)|"
    r"(?:qual|quanto) (?:e |esta |ta )?(?:o )?meu (?:hp|pv)|"
    r"(?:estou|to) muito (?:ferid[oa]|machucad[oa]))\b",
    re.IGNORECASE,
)

_RE_DEFESA: re.Pattern[str] = re.compile(
    r"\b(?:(?:bebo|tomo|uso|beber|tomar|usar)\s+(?:\w+\s+){0,2}pocao|"
    r"me (?:curo|protejo|defendo|escondo|abrigo|cubro)|"
    r"me (?:curar|proteger|defender|esconder|abrigar)|"
    r"(?:levanto|ergo|levantar|erguer) (?:o |meu )?escudo|"
    r"esquivo|(?:vou|quero|tento) (?:me )?esquivar|"
    r"(?:busco|procuro|buscar|procurar) (?:uma )?cobertura)\b",
    re.IGNORECASE,
)


def recuou(texto: str) -> bool:
    """O jogador abriu mão da posição. É o sinal mais forte: custa algo em ficção."""
    return bool(_RE_RECUO.search(_sem_acento(texto or "")))


def consultou_estado(texto: str) -> bool:
    """O jogador conferiu quanto aguenta ANTES de agir — quem calcula, pergunta."""
    return bool(_RE_CONSULTA.search(_sem_acento(texto or "")))


def gasto_defensivo(texto: str) -> bool:
    """Ação ou recurso gasto pra não levar dano, em vez de causar."""
    return bool(_RE_DEFESA.search(_sem_acento(texto or "")))
