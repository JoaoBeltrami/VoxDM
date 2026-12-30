"""A chave do rate limiter é a identidade validada, nunca um header sem assinatura."""

from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from api.auth import get_owner
from api.rate_limit import _get_chave_por_usuario
from config import settings
from engine.auth.identity import Owner


def _app() -> TestClient:
    limiter = Limiter(key_func=_get_chave_por_usuario)
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]

    @app.get("/x")
    @limiter.limit("2/minute")
    async def x(request: Request, owner: Annotated[Owner, Depends(get_owner)]) -> str:
        return owner.email

    return TestClient(app)


def test_header_forjado_nao_rende_balde_novo(monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", True)
    monkeypatch.setattr(settings, "DEV_USER_EMAIL", "dev@voxdm.test")
    client = _app()
    codigos = [
        client.get("/x", headers={"Cf-Access-Authenticated-User-Email": f"falso{i}@x.com"}).status_code
        for i in range(3)
    ]
    assert codigos == [200, 200, 429]


def test_usuarios_diferentes_tem_baldes_diferentes(monkeypatch):
    """Todos chegam do mesmo IP (o túnel): um não pode gastar a cota do outro."""
    monkeypatch.setattr(settings, "DEBUG", True)
    client = _app()
    codigos = []
    for email in ("a@x.com", "a@x.com", "b@x.com", "a@x.com"):
        monkeypatch.setattr(settings, "DEV_USER_EMAIL", email)
        codigos.append(client.get("/x").status_code)
    assert codigos == [200, 200, 200, 429]
