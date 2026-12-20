"""
Rotas de retrato: mapa dos FIXOS de módulo + extração da aparência do jogador.

Por que existe: (1) o frontend gera retrato localmente (lib/retrato.ts) pra NPC
    presente que o backend ainda não apresentou — sem o mapa de fixos, um NPC
    com retrato fixo apareceria primeiro com o rosto genérico e TROCARIA de
    rosto quando o `npc_retrato` chegasse. (2) A ficha de criação manda a
    descrição livre (PT) e recebe a aparência FÍSICA em inglês, que entra no
    prompt do retrato do jogador junto de raça, classe, gênero e idade.
Dependências: fastapi, engine/image/retratos, engine/llm/router.
Armadilha: `/retratos/fixos` é aberta de propósito (conteúdo público do
    módulo). `/retratos/aparencia` gasta LLM — exige dono, como o resto.

Armadilha: `/retratos/img` é o ÚNICO caminho do navegador até o Pollinations
    (ver engine/image/retrato_cache.py — cota de 1 imagem/45s). 503 + Retry-After
    = "está na fila"; o <Portrait> tenta de novo e mostra a silhueta enquanto isso.

Exemplo:
    GET  /retratos/img?u=https://image.pollinations.ai/prompt/... → image/jpeg | 503
    GET  /retratos/fixos → {"aldric-drevasson": "/retratos/os-filhos-de-valdrek/aldric-drevasson.jpg"}
    POST /retratos/aparencia {"descricao": "Cicatriz no olho, cabelo branco..."}
         → {"aparencia_en": "scar across one eye, white hair"}
"""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from api.auth import get_owner
from engine.auth.identity import Owner
from engine.image.retrato_cache import INTERVALO_S, eh_url_permitida, fila_retratos
from engine.image.retratos import extrair_aparencia_en, mapa_retratos_fixos
from engine.llm.router import LLMRouter
from engine.llm.tasks import TaskType

log = structlog.get_logger()
router = APIRouter(tags=["retratos"])

_router_llm: LLMRouter | None = None


def _llm() -> LLMRouter:
    """Router LLM do processo — criado na 1ª extração, não no import."""
    global _router_llm
    if _router_llm is None:
        _router_llm = LLMRouter()
    return _router_llm


class PedidoAparencia(BaseModel):
    descricao: str = Field(default="", max_length=600)


@router.get("/retratos/fixos")
async def retratos_fixos_mapa() -> dict[str, str]:
    """{npc_id: url} de todo NPC com retrato fixado em `modules/retratos/`."""
    return mapa_retratos_fixos()


@router.post("/retratos/aparencia")
async def retratos_aparencia(
    pedido: PedidoAparencia,
    _owner: Annotated[Owner, Depends(get_owner)],
) -> dict[str, str]:
    """Descrição PT da ficha → aparência física em inglês pro prompt do retrato."""

    async def _completar(mensagens: list[dict[str, str]]) -> str:
        return await _llm().completar(
            mensagens, task=TaskType.ENTITY_EXTRACTION, temperatura=0.2, max_tokens=90
        )

    try:
        return {"aparencia_en": await extrair_aparencia_en(pedido.descricao, _completar)}
    except Exception as e:
        log.warning("aparencia_falhou", erro=str(e)[:120])
        raise HTTPException(status_code=503, detail="extração indisponível") from e


@router.get("/retratos/img", response_model=None)
async def retratos_img(u: str) -> Response:
    """Retrato do Pollinations via cache em disco (1 download por rosto, na cota)."""
    if not eh_url_permitida(u):
        raise HTTPException(status_code=400, detail="só retrato do Pollinations")
    arquivo = fila_retratos.pedir(u)
    if arquivo is not None:
        return FileResponse(
            arquivo,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )
    espera = int((fila_retratos.posicao(u) + 1) * INTERVALO_S)
    return Response(
        status_code=503,
        headers={"Retry-After": str(max(5, espera)), "Cache-Control": "no-store"},
    )
