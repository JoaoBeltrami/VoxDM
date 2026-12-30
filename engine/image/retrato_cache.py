"""
Cache em disco dos retratos do Pollinations, com fila que respeita a cota.

Por que existe: desde dez/2026 o plano anônimo do Pollinations libera 1 imagem
    a cada ~45s por IP. Fora disso ele devolve 402 com uma imagem de "Free limit
    reached" (uma abelha) — e o <img> do navegador MOSTRA essa imagem, porque
    não olha o status. Num turno com 4 NPCs novos, 3 rostos viravam abelha.
    Aqui o backend vira o único cliente do Pollinations: baixa um retrato por
    vez, no ritmo da cota, grava em disco e serve o arquivo pra sempre. Rosto
    pago uma vez, nunca mais.
Dependências: httpx, structlog.
Armadilha: a fila é por PROCESSO (memória). Reiniciar o uvicorn perde os
    pendentes, não os arquivos — o frontend re-pede e a fila remonta.
Armadilha: só aceita URL do Pollinations (`eh_url_permitida`). Sem isso a rota
    vira um proxy aberto pra qualquer host (SSRF).

Exemplo:
    caminho = fila.pedir(url)   # Path se já está em disco; None = entrou na fila
"""

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import structlog

log = structlog.get_logger()

_RAIZ: Path = Path(__file__).resolve().parents[2]
DIR_CACHE: Path = _RAIZ / "cache" / "retratos"
PREFIXO_PERMITIDO: str = "https://image.pollinations.ai/prompt/"

INTERVALO_S: float = 46.0  # cota anônima observada: 1 imagem / 45s
MIN_BYTES: int = 8_000  # menor que isto é página de erro, não retrato
MAX_TENTATIVAS: int = 3
# Teto da fila: a rota é aberta (o <img> não manda credencial). Sem teto,
# quem alcança a API enfileira URL infinita e enche o disco. 60 × 46s ≈ 46 min
# de fila — muito acima de qualquer sessão real.
MAX_FILA: int = 60
# Só os formatos que o próprio jogo pede: retrato 384×512 e fundo de cena 1024×576.
_DIMENSOES_PERMITIDAS: frozenset[tuple[str, str]] = frozenset({("384", "512"), ("1024", "576")})
_TIMEOUT_S: float = 90.0

BaixarFn = Callable[[str], Awaitable[bytes]]


def eh_url_permitida(url: str) -> bool:
    """Só imagem do Pollinations NO FORMATO DO JOGO — nunca outro host/esquema.

    O prefixo barra SSRF (outro host); as dimensões + modelo barram usar a rota
    como cache genérico de qualquer imagem que alguém queira gerar.
    """
    if not url.startswith(PREFIXO_PERMITIDO) or "\n" in url or "\r" in url or len(url) >= 4_000:
        return False
    partes = urlsplit(url)
    if partes.netloc != "image.pollinations.ai":
        return False
    q = parse_qs(partes.query)
    dims = (q.get("width", [""])[0], q.get("height", [""])[0])
    return dims in _DIMENSOES_PERMITIDAS and q.get("model", [""])[0] == "flux"


def nome_em_cache(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:20] + ".jpg"


async def _baixar_pollinations(url: str) -> bytes:
    """GET simples — o RITMO é da fila; aqui não tem retry pra não furar a cota."""
    async with httpx.AsyncClient(timeout=_TIMEOUT_S, follow_redirects=True) as cliente:
        resp = await cliente.get(url)
        resp.raise_for_status()
        if len(resp.content) < MIN_BYTES:
            raise ValueError(f"imagem suspeita ({len(resp.content)} bytes)")
        return resp.content


class FilaRetratos:
    """Um download por vez, `intervalo` segundos entre chamadas remotas."""

    def __init__(
        self,
        diretorio: Path = DIR_CACHE,
        baixar: BaixarFn = _baixar_pollinations,
        intervalo: float = INTERVALO_S,
    ) -> None:
        self.diretorio = diretorio
        self._baixar = baixar
        self.intervalo = intervalo
        self._pendentes: dict[str, int] = {}  # url → tentativas já feitas (ordem = fila)
        self._tarefa: asyncio.Task[None] | None = None

    def caminho(self, url: str) -> Path:
        return self.diretorio / nome_em_cache(url)

    def posicao(self, url: str) -> int:
        """0 = é o próximo. -1 = não está na fila."""
        for i, pendente in enumerate(self._pendentes):
            if pendente == url:
                return i
        return -1

    def pedir(self, url: str) -> Path | None:
        """Path se já está em disco. Senão enfileira (sem duplicar, até MAX_FILA) e devolve None."""
        arquivo = self.caminho(url)
        if arquivo.is_file():
            return arquivo
        if url not in self._pendentes and len(self._pendentes) >= MAX_FILA:
            log.warning("retrato_cache_fila_cheia", na_fila=len(self._pendentes))
            return None
        self._pendentes.setdefault(url, 0)
        if self._tarefa is None or self._tarefa.done():
            self._tarefa = asyncio.create_task(self._trabalhar())
        return None

    async def _trabalhar(self) -> None:
        self.diretorio.mkdir(parents=True, exist_ok=True)
        while self._pendentes:
            url, tentativas = next(iter(self._pendentes.items()))
            del self._pendentes[url]
            try:
                dados = await self._baixar(url)
            except (httpx.HTTPError, ValueError) as e:
                if tentativas + 1 < MAX_TENTATIVAS:
                    self._pendentes[url] = tentativas + 1  # volta pro FIM da fila
                log.warning("retrato_cache_falhou", tentativa=tentativas + 1, erro=str(e)[:100])
            else:
                self.caminho(url).write_bytes(dados)
                log.info("retrato_cache_salvo", kb=len(dados) // 1024, na_fila=len(self._pendentes))
            if self._pendentes:
                await asyncio.sleep(self.intervalo)


fila_retratos: FilaRetratos = FilaRetratos()
