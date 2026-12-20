"""Fila + cache em disco dos retratos do Pollinations (engine/image/retrato_cache.py)."""

import asyncio
from pathlib import Path

import httpx
import pytest

from engine.image import retrato_cache as rc

URL = rc.PREFIXO_PERMITIDO + "rosto?seed=1"


@pytest.mark.asyncio
async def test_baixa_uma_vez_e_serve_do_disco(tmp_path: Path) -> None:
    chamadas: list[str] = []

    async def falso(url: str) -> bytes:
        chamadas.append(url)
        return b"x" * rc.MIN_BYTES

    fila = rc.FilaRetratos(diretorio=tmp_path, baixar=falso, intervalo=0)
    assert fila.pedir(URL) is None
    assert fila.pedir(URL) is None  # não duplica na fila
    assert fila._tarefa is not None
    await fila._tarefa
    assert fila.pedir(URL) == fila.caminho(URL)
    assert chamadas == [URL]


@pytest.mark.asyncio
async def test_falha_volta_pro_fim_e_desiste(tmp_path: Path) -> None:
    tentativas: list[str] = []

    async def sempre_402(url: str) -> bytes:
        tentativas.append(url)
        raise httpx.HTTPStatusError("402", request=httpx.Request("GET", url), response=httpx.Response(402))

    fila = rc.FilaRetratos(diretorio=tmp_path, baixar=sempre_402, intervalo=0)
    fila.pedir(URL)
    assert fila._tarefa is not None
    await asyncio.wait_for(fila._tarefa, 2)
    assert len(tentativas) == rc.MAX_TENTATIVAS
    assert not fila.caminho(URL).exists()


@pytest.mark.asyncio
async def test_ordem_da_fila(tmp_path: Path) -> None:
    async def lento(_url: str) -> bytes:
        await asyncio.sleep(0.01)
        return b"x" * rc.MIN_BYTES

    fila = rc.FilaRetratos(diretorio=tmp_path, baixar=lento, intervalo=0)
    a, b = URL + "a", URL + "b"
    fila.pedir(a)
    fila.pedir(b)
    assert fila.posicao(a) == 0 and fila.posicao(b) == 1
    assert fila._tarefa is not None
    await fila._tarefa
    assert fila.posicao(a) == -1


@pytest.mark.parametrize(
    "url",
    ["http://image.pollinations.ai/prompt/x", "https://evil.example/prompt/x", "file:///etc/passwd", URL + "\nHost: x"],
)
def test_so_pollinations(url: str) -> None:
    assert not rc.eh_url_permitida(url)


@pytest.mark.asyncio
async def test_rota_img_recusa_outro_host_e_enfileira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from api.routes import retratos as rota

    async def nunca(_url: str) -> bytes:
        await asyncio.sleep(10)
        return b""

    fila = rc.FilaRetratos(diretorio=tmp_path, baixar=nunca, intervalo=0)
    monkeypatch.setattr(rota, "fila_retratos", fila)
    app = FastAPI()
    app.include_router(rota.router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        ruim = await c.get("/retratos/img", params={"u": "https://evil.example/x"})
        pendente = await c.get("/retratos/img", params={"u": URL})
        fila.caminho(URL).parent.mkdir(parents=True, exist_ok=True)
        fila.caminho(URL).write_bytes(b"\xff\xd8" + b"x" * 100)
        pronto = await c.get("/retratos/img", params={"u": URL})
    assert ruim.status_code == 400
    assert pendente.status_code == 503 and int(pendente.headers["retry-after"]) >= 5
    assert pronto.status_code == 200 and pronto.headers["content-type"] == "image/jpeg"
    assert fila._tarefa is not None
    fila._tarefa.cancel()
