"""
Imprime o resumo de uma sessão jogada a partir do ledger.

Por que existe: responde "a Camada 2 passou?" e "o cache parou de oscilar?" com um
    comando, em vez de reler log. Duas sessões na linha de comando = lado a lado.
Dependências: api/ledger. Lê só disco local: não precisa da API de pé nem gasta cota.
Armadilha: com menos de ~5 decisões em HP baixo a comparação é ruído — o script
    avisa em vez de concluir.

Exemplo:
    uv run python scripts/resumo_playtest.py                 # última sessão
    uv run python scripts/resumo_playtest.py sess-a sess-b   # compara
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_RAIZ = Path(__file__).resolve().parent.parent
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from api.ledger import ler_ledger, resumir, ultima_sessao  # noqa: E402

_AMOSTRA_MINIMA: int = 5


def leitura_camada_2(r: dict[str, Any]) -> str:
    """Uma frase sobre o tempo de decisão. Nunca declara o gate: aponta."""
    if r["amostras_hp_baixo"] < _AMOSTRA_MINIMA or r["amostras_hp_alto"] < _AMOSTRA_MINIMA:
        return (
            f"amostra curta ({r['amostras_hp_baixo']} decisões com HP baixo, "
            f"{r['amostras_hp_alto']} com HP alto; mínimo {_AMOSTRA_MINIMA} de cada)"
        )
    dif = r["decisao_ms_hp_baixo"] - r["decisao_ms_hp_alto"]
    if dif <= 0:
        return "com HP baixo você NÃO demorou mais pra decidir"
    return f"com HP baixo você demorou {dif / 1000:.1f}s a mais pra decidir"


def main(argv: list[str]) -> int:
    ids = argv or [s for s in [ultima_sessao()] if s]
    if not ids:
        sys.stdout.write("Nenhum ledger em .internal/playtest_ledger. Jogue uma sessão primeiro.\n")
        return 1
    resumos: list[dict[str, Any]] = []
    for sid in ids:
        linhas = ler_ledger(sid)
        if not linhas:
            sys.stdout.write(f"Sessão '{sid}' sem ledger.\n")
            return 1
        resumos.append(resumir(linhas))
    largura = max(22, *(len(s) + 2 for s in ids))
    sys.stdout.write(f"{'':<22}" + "".join(f"{s:<{largura}}" for s in ids) + "\n")
    for chave in resumos[0]:
        celulas = ("-" if r[chave] is None else str(r[chave]) for r in resumos)
        sys.stdout.write(f"{chave:<22}" + "".join(f"{c:<{largura}}" for c in celulas) + "\n")
    for sid, r in zip(ids, resumos, strict=True):
        sys.stdout.write(f"\n{sid}: {leitura_camada_2(r)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
