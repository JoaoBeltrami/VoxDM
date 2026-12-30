"""
Ledger de playtest: uma linha JSON por turno, com nomes de campo estáveis.

Por que existe: p50 de latência, taxa de cache, dano da engine × dano do modelo
    eram recalculados à mão a cada relatório, lendo log. Com um arquivo por sessão
    e schema versionado, comparar dois playtests vira diff. E é onde mora o
    `decisao_ms`, o sinal do gate da Camada 2: quem calcula risco demora mais.
Dependências: stdlib + engine/quality/comportamento.
Armadilha: o ledger NÃO guarda texto — nem fala, nem narração. Quem guarda
    conteúdo é o `debug_archive`, que tem dono e regra de acesso.
Armadilha: `decisao_ms` é ESTIMATIVA. O servidor não sabe quando o áudio terminou
    no navegador, então desconta a duração da fala do Mestre pelo tamanho do texto;
    e a fala do jogador (gravar + transcrever) fica dentro da conta. Serve pra
    comparar turnos entre si, não como cronômetro.

Exemplo:
    linha = montar_linha(turno=3, texto_jogador="recuo", hp=9, hp_max=30)
    await registrar_turno("sess-abc", linha)
    resumir(ler_ledger("sess-abc"))["decisao_ms_hp_baixo"]   # → 14700 | None
"""

import asyncio
import json
import re
import statistics
import time
from pathlib import Path
from typing import Any, Final

import structlog

from api.debug_archive import _sanitizar_id
from engine.quality.comportamento import consultou_estado, gasto_defensivo, recuou

log = structlog.get_logger()

#: Subir quando um campo mudar de NOME ou de SIGNIFICADO. Campo novo não precisa.
LEDGER_SCHEMA_VERSION: Final[int] = 1

# .internal/ é gitignored — telemetria de playtest nunca sobe pro GitHub.
_LEDGER_DIR: Path = Path(__file__).parent.parent / ".internal" / "playtest_ledger"

# ~15 chars/s, ritmo de narração em PT-BR. Só precisa ser CONSTANTE pra comparação
# entre turnos valer; errar o valor desloca todos os turnos por igual.
_MS_POR_CHAR: Final[int] = 67

# Abaixo disto o personagem está "em perigo" para o corte da Camada 2.
_FRACAO_HP_BAIXO: Final[float] = 0.5

# Os rótulos de `classificar_contexto` (engine/authority/consequencia.py).
_CONTEXTOS: Final[tuple[str, ...]] = ("combate", "social", "exploracao")

_RE_SO_ROLAGEM: re.Pattern[str] = re.compile(r"^\s*(?:\[Rolagem[^\]]*\]\s*)+$", re.IGNORECASE)


def estimar_decisao_ms(
    *, agora: float, inicio_fala: float, chars_fala: int, idle: bool = False
) -> int | None:
    """Tempo entre o Mestre terminar de falar e o jogador agir, em ms.

    `agora` e `inicio_fala` são `time.perf_counter()`. None quando não há decisão
    a medir: primeiro turno, ou empurrão de silêncio (`[IDLE]`), que quem dispara é
    o frontend. Nunca negativo — interromper o Mestre é decisão instantânea.
    """
    if idle or inicio_fala <= 0:
        return None
    return max(0, int((agora - inicio_fala) * 1000) - chars_fala * _MS_POR_CHAR)


def montar_linha(*, turno: int, texto_jogador: str, idle: bool = False, **campos: Any) -> dict[str, Any]:
    """Linha do ledger. Deriva os sinais de cautela e DESCARTA o texto."""
    return {
        "turno": turno,
        "idle": idle,
        # Rolar o dado não é decidir: a decisão foi no turno anterior.
        "so_rolagem": bool(_RE_SO_ROLAGEM.match(texto_jogador or "")),
        "recuou": not idle and recuou(texto_jogador),
        "consultou_estado": not idle and consultou_estado(texto_jogador),
        "gasto_defensivo": not idle and gasto_defensivo(texto_jogador),
        **campos,
    }


def _acrescentar(caminho: Path, linha: dict[str, Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    # default=str: um valor exótico vira texto em vez de perder a linha inteira.
    with caminho.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")


async def registrar_turno(session_id: str, linha: dict[str, Any]) -> None:
    """Grava uma linha. NUNCA lança — telemetria não derruba turno."""
    sid = _sanitizar_id(session_id)
    if not sid:
        return
    try:
        completa = {"schema_version": LEDGER_SCHEMA_VERSION, "ts": time.time(), **linha}
        await asyncio.to_thread(_acrescentar, _LEDGER_DIR / f"{sid}.jsonl", completa)
    except Exception as e:
        log.warning("ledger_falhou", session_id=session_id, erro=str(e)[:120])


def ler_ledger(session_id: str) -> list[dict[str, Any]]:
    """Linhas da sessão, em ordem. Linha corrompida é pulada com aviso."""
    caminho = _LEDGER_DIR / f"{_sanitizar_id(session_id)}.jsonl"
    if not caminho.exists():
        return []
    linhas: list[dict[str, Any]] = []
    for n, bruto in enumerate(caminho.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            linhas.append(json.loads(bruto))
        except json.JSONDecodeError:
            log.warning("ledger_linha_corrompida", session_id=session_id, linha=n)
    return linhas


def ultima_sessao() -> str | None:
    """Id da sessão com o ledger mexido por último, ou None."""
    arquivos = sorted(_LEDGER_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    return arquivos[-1].stem if arquivos else None


def _mediana(valores: list[int]) -> int | None:
    return int(statistics.median(valores)) if valores else None


def resumir(linhas: list[dict[str, Any]]) -> dict[str, Any]:
    """Agrega a sessão. Métrica sem amostra é None, nunca 0 — zero é um resultado."""
    reais = [li for li in linhas if not li.get("idle")]
    latencias = sorted(int(li["latencia_ms"]) for li in reais if li.get("latencia_ms"))
    prompts = [int(li.get("prompt_chars") or 0) for li in reais]
    com_tokens = [li for li in reais if li.get("prompt_tokens")]
    provedores: dict[str, int] = {}
    for li in reais:
        nome = str(li.get("provider") or "?")
        provedores[nome] = provedores.get(nome, 0) + 1

    def em_perigo(li: dict[str, Any]) -> bool:
        # HP com que o jogador DECIDIU, não o que sobrou depois do turno.
        return int(li.get("hp_inicio") or 0) <= int(li.get("hp_max") or 1) * _FRACAO_HP_BAIXO

    decisoes = [li for li in reais if li.get("decisao_ms") is not None and not li.get("so_rolagem")]
    baixo = [int(li["decisao_ms"]) for li in decisoes if em_perigo(li)]
    alto = [int(li["decisao_ms"]) for li in decisoes if not em_perigo(li)]
    # Hesitar numa conversa não é hesitar com inimigo na frente. Linha sem
    # `contexto` (ledger anterior ao campo) fica fora, em vez de chutar um.
    por_contexto = {
        c: [int(li["decisao_ms"]) for li in decisoes if li.get("contexto") == c] for c in _CONTEXTOS
    }
    return {
        "turnos": len(reais),
        "turnos_em_combate": sum(1 for li in reais if li.get("em_combate")),
        "erros": sum(int(li.get("erros") or 0) for li in reais),
        "latencia_p50": _mediana(latencias),
        "latencia_p90": latencias[min(len(latencias) - 1, int(len(latencias) * 0.9))] if latencias else None,
        "prompt_chars_max": max(prompts, default=None),
        "cache_pct": round(
            100 * sum(int(li.get("cached_tokens") or 0) for li in com_tokens)
            / sum(int(li["prompt_tokens"]) for li in com_tokens), 1,
        ) if com_tokens else None,
        "providers": provedores,
        "dano_engine": sum(int(li.get("dano_engine") or 0) for li in reais),
        "dano_modelo": sum(int(li.get("dano_modelo") or 0) for li in reais),
        "decisao_ms_hp_alto": _mediana(alto),
        "decisao_ms_hp_baixo": _mediana(baixo),
        "amostras_hp_alto": len(alto),
        "amostras_hp_baixo": len(baixo),
        **{f"decisao_ms_{c}": _mediana(v) for c, v in por_contexto.items()},
        **{f"amostras_{c}": len(v) for c, v in por_contexto.items()},
        "recuos": sum(1 for li in reais if li.get("recuou")),
        "consultas_de_estado": sum(1 for li in reais if li.get("consultou_estado")),
        "gastos_defensivos": sum(1 for li in reais if li.get("gasto_defensivo")),
    }
