"""
Baixa os retratos FIXOS de um módulo pra `frontend/public/retratos/<modulo>/`.

Por que existe: URL do Pollinations com seed é estável só enquanto o serviço
    não troca de modelo. Retrato de NPC da campanha on rails tem que ser o
    MESMO rosto pra sempre — então ele vira arquivo no repo, servido pelo Next.
Dependências: httpx, tenacity, structlog.
Armadilha: o plano anônimo do Pollinations devolve 402/429 se as chamadas
    vierem coladas (visto em 20/12: 15 de 20 falharam com ~16s de intervalo).
    O script espera `--intervalo` segundos entre NPCs e, no 402/429, recua
    bem mais antes de tentar de novo. É lento de propósito: roda 1× só.
Armadilha: o Pollinations às vezes devolve 200 com imagem de erro minúscula.
    Arquivo < 8 KB é tratado como falha e NÃO é gravado. Já existe o .jpg?
    O script pula — pra rolar outro rosto, apague o arquivo e mude a seed.

Exemplo:
    uv run python scripts/baixar_retratos_fixos.py --modulo os-filhos-de-valdrek
    uv run python scripts/baixar_retratos_fixos.py --modulo os-filhos-de-valdrek --npc liiv
"""

import argparse
import asyncio
import sys
from pathlib import Path

import httpx
import structlog
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.image.retratos import (  # noqa: E402
    DIR_MANIFESTOS,
    DIR_PUBLICO,
    _ler_manifesto,
    url_pollinations,
)

log = structlog.get_logger()

_MIN_BYTES: int = 8_000
_TIMEOUT_S: float = 90.0
_LIMITE_TAXA: frozenset[int] = frozenset({402, 429})


def _vale_tentar_de_novo(e: BaseException) -> bool:
    """Taxa estourada, 5xx, rede ou imagem suspeita — sim. Outro 4xx — não."""
    if isinstance(e, httpx.HTTPStatusError):
        codigo = e.response.status_code
        return codigo in _LIMITE_TAXA or codigo >= 500
    return isinstance(e, httpx.HTTPError | ValueError)


@retry(
    retry=retry_if_exception(_vale_tentar_de_novo),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=20, min=45, max=180),
    reraise=True,
)
async def _baixar(cliente: httpx.AsyncClient, url: str) -> bytes:
    """GET com backoff — o Pollinations enfileira e às vezes devolve 429/5xx."""
    resp = await cliente.get(url)
    resp.raise_for_status()
    if len(resp.content) < _MIN_BYTES:
        raise ValueError(f"imagem suspeita ({len(resp.content)} bytes)")
    return resp.content


async def main(modulo: str, so_npc: str | None, intervalo: float) -> int:
    """Baixa em série (o serviço gratuito penaliza paralelismo). Retorna nº de falhas."""
    manifesto = DIR_MANIFESTOS / f"{modulo}.json"
    if not manifesto.is_file():
        log.error("manifesto_inexistente", caminho=str(manifesto))
        return 1
    fixos = _ler_manifesto(manifesto)
    destino = DIR_PUBLICO / modulo
    destino.mkdir(parents=True, exist_ok=True)
    falhas = 0
    async with httpx.AsyncClient(timeout=_TIMEOUT_S, follow_redirects=True) as cliente:
        for npc_id, fixo in fixos.items():
            if so_npc and npc_id != so_npc:
                continue
            arquivo = destino / f"{npc_id}.jpg"
            if arquivo.exists():
                log.info("retrato_ja_existe", npc=npc_id)
                continue
            try:
                dados = await _baixar(cliente, url_pollinations(fixo.prompt, fixo.seed))
            except (httpx.HTTPError, ValueError) as e:
                falhas += 1
                log.warning("retrato_falhou", npc=npc_id, erro=str(e)[:120])
                continue
            arquivo.write_bytes(dados)
            log.info("retrato_salvo", npc=npc_id, kb=len(dados) // 1024)
            await asyncio.sleep(intervalo)
    return falhas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--modulo", default="os-filhos-de-valdrek")
    parser.add_argument("--npc", default=None, help="baixa só este npc_id")
    parser.add_argument("--intervalo", type=float, default=30.0, help="segundos entre NPCs")
    args = parser.parse_args()
    sys.exit(1 if asyncio.run(main(args.modulo, args.npc, args.intervalo)) else 0)
