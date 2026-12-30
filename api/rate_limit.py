"""
Rate limiter compartilhado entre main e routes.

Por que existe: slowapi precisa da MESMA instância de Limiter no app.state.limiter
    (usado pelo middleware) e nos decoradores @limiter.limit() das rotas. Importar
    de um único módulo evita estados separados que ignoram o limite silenciosamente.
Dependências: slowapi
Armadilha: storage in-memory — limite reseta a cada restart do server. Em produção
    multi-instância, trocar por Redis: `storage_uri="redis://..."`.
    Em dev local (DEBUG=True) o `get_owner` resolve pra DEV_USER_EMAIL, então todos
    os requests compartilham o mesmo bucket.

Exemplo:
    from api.rate_limit import limiter

    @router.post("/foo")
    @limiter.limit("10/minute")
    async def foo(request: Request) -> ...:
        ...
"""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def _get_chave_por_usuario(request: Request) -> str:
    """Chave do rate limiter — a identidade que `get_owner` já validou.

    Atrás do Cloudflare Tunnel todos os requests chegam do mesmo IP, então a
    chave é o email. Mas o email do JWT, nunca o do header
    `Cf-Access-Authenticated-User-Email`: ele não é assinado, e quem alcança a API
    por fora do túnel ganharia um balde novo a cada email inventado.

    Funciona porque o slowapi conta DENTRO do decorador da rota, depois de o
    FastAPI resolver os `Depends`. Rota limitada sem `get_owner` cai no IP.
    """
    email = getattr(request.state, "owner_email", "")
    return email or get_remote_address(request)


# key_func=_get_chave_por_usuario → 1 contador por usuário autenticado
# Sem default_limits → endpoints sem decorador não têm limite (desejado).
limiter = Limiter(key_func=_get_chave_por_usuario)
