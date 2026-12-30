"""
CHECK-BONUS-TUPLA-1 (playtest 12/08) — a cobrança de check derrubava o turno.

Por que existe: o jogo PAROU no meio da sessão com
    `ws_erro_inesperado erro="int() argument must be ... not 'tuple'"`. O evento
    anterior no log é `check_pedido_pelo_mestre bonus=(1, 'INT +1')`: a pendência
    guarda a TUPLA que `bonus_de_check` devolve, e a cobrança fazia `int()` nela.
Dependências: nenhuma (lê o fonte + exercita a função pura).
Armadilha: a tupla é o CONTRATO, não o erro — `bonus_de_check` sempre devolveu
    `(bônus, explicação)`, e o teste do websocket já construía a pendência assim
    desde 09/08. Quem estava errado era o único consumidor que fazia `int()`.

    O bug ficou LATENTE três dias porque exige duas coisas juntas: o Mestre pedir
    o teste (e não o jogador) E o jogador não rolar no turno seguinte — que é
    exatamente quando a cobrança dispara. Caminho raro derruba o jogo do mesmo
    jeito; só demora mais a aparecer.

Exemplo:
    uv run pytest tests/test_check_bonus_tupla.py -q
"""

from pathlib import Path

from engine.authority.checks import bonus_de_check, valor_do_bonus
from engine.memory.working_memory import WorkingMemory

_WS = (Path(__file__).resolve().parents[1] / "api/websocket.py").read_text(encoding="utf-8")


def test_bonus_de_check_devolve_TUPLA():
    """A origem do mal-entendido: a função sempre devolveu (número, texto)."""
    wm = WorkingMemory.nova_sessao(
        session_id="t", location_id="x", location_nome="X",
        player_class="Mago", player_level=3,
    )
    r = bonus_de_check(wm, "Arcanismo")
    assert isinstance(r, tuple) and len(r) == 2
    assert isinstance(r[0], int) and isinstance(r[1], str)


def test_a_cobranca_usa_a_conversao_segura():
    i = _WS.index("CHECK-BONUS-TUPLA-1")
    assert "valor_do_bonus(" in _WS[i:i + 1400]


def test_o_desempacotamento_cobre_as_formas_que_circulam():
    """Até dez/26 isto testava uma CÓPIA da linha, colada aqui dentro. Agora é a
    função que o turno usa de verdade. Formato inesperado = bônus 0, nunca exceção."""
    assert valor_do_bonus((1, "INT +1")) == 1      # o caso REAL do playtest
    assert valor_do_bonus([5, "DES +5"]) == 5
    assert valor_do_bonus(3) == 3                  # se algum dia guardarem só o número
    assert valor_do_bonus(None) == 0
    assert valor_do_bonus(()) == 0
    assert valor_do_bonus("abacaxi") == 0          # nunca levanta
