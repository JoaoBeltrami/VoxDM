"""
Fixtures base para pytest.

Por que existe: centraliza mocks e dados de teste reutilizados em todos os módulos.
Dependências: pytest
Armadilha: config.py instancia settings no import — as variáveis de ambiente precisam
    estar definidas ANTES da coleta de testes (não apenas por monkeypatch por fixture).
    O bloco os.environ abaixo garante isso para qualquer ambiente sem .env.

Exemplo:
    def test_algo(settings_mock):
        assert settings_mock.LOG_LEVEL == "DEBUG"
"""

import os

import pytest

# Vars obrigatórias para Settings() não explodir durante a coleta de testes.
# setdefault preserva valores reais do .env quando existem.
os.environ.setdefault("GROQ_API_KEY",       "test-groq-key")
os.environ.setdefault("QDRANT_URL",          "https://test.qdrant.io")
os.environ.setdefault("QDRANT_API_KEY",      "test-qdrant-key")
os.environ.setdefault("NEO4J_URI",           "neo4j+s://test.databases.neo4j.io")
os.environ.setdefault("NEO4J_PASSWORD",      "test-neo4j-password")

# Auth em modo debug: get_owner usa DEV_USER_EMAIL quando DEBUG=True e nenhum
# header Cloudflare está presente. Permite testes sem JWT real.
os.environ.setdefault("DEBUG",          "true")
os.environ.setdefault("DEV_USER_EMAIL", "test@voxdm.test")
os.environ.setdefault("ADMIN_EMAILS",   "test@voxdm.test")

# BRIEF_ATIVO virou default ON em produção (ADR-001, 19/07), mas a suite
# roda com o caminho LEGADO (para_texto+RAG+fragmentos) por padrão — centenas
# de asserts de prompt foram escritos sobre ele e ele continua suportado
# (kill-switch). Os testes do caminho brief (test_brief_wiring) LIGAM a flag
# via monkeypatch; o default de produção é guardado por teste de model_fields.
os.environ.setdefault("BRIEF_ATIVO", "false")

# Pula warmups no lifespan da API durante testes: TestClient(app) com context
# manager dispara o lifespan, e os warmups baixam Whisper (~500MB), carregam
# embedder e fazem 20 sínteses Edge TTS pra thinking_cache — transformam
# uma suite de segundos em minutos. Em dev/prod (uvicorn direto) a flag fica
# vazia e os warmups rodam normalmente.
os.environ["VOXDM_SKIP_WARMUP"] = "1"

# Ordem de import no Windows (medido em 13/10): se o pacote `qdrant_client` é
# importado ANTES do driver `neo4j`, o import seguinte do `pyarrow` (puxado por
# sentence-transformers → sklearn → pandas) morre na COLETA com
# `OSError: [WinError 6714]` ao listar o diretório do repo. Nunca apareceu
# porque todo teste antigo chegava no Qdrant via context_builder, que importa o
# neo4j primeiro; o primeiro teste a importar `engine.memory.qdrant_client`
# direto quebrou sozinho e passou acompanhado. Fixar a ordem aqui tira a sorte
# da equação. Precisa vir DEPOIS dos os.environ acima (o import lê settings).
import engine.memory.neo4j_client  # noqa: E402, F401


# Desabilita rate limiter durante testes — TestClient dispara N requests em
# sequência, estouraria o limite mesmo em uso legítimo. O limiter continua
# ativo em produção e dev real (uvicorn).
def pytest_configure(config):
    try:
        from api.rate_limit import limiter
        limiter.enabled = False
    except ImportError:
        pass  # slowapi não instalado — testes de unit fora de api/ ainda rodam


@pytest.fixture(autouse=True)
def _isolar_disco_real(tmp_path, monkeypatch):
    """Todo teste escreve em `tmp_path`, nunca no disco de jogo de verdade.

    Achado em 14/10: a suíte gravava no `voxdm.db` REAL (1054 linhas de
    `test@voxdm.test` desde maio, inflando o "Continuar como…" do menu) e no
    `.internal/playtest_debug/` real (729 arquivos). TestClient → /session/start
    → CharacterStore → DB_PATH de produção. Teste que precisa de banco próprio
    continua podendo apontar para outro lugar por cima deste.
    """
    from api import debug_archive, ledger
    from config import settings
    from engine.persistence import character_store

    monkeypatch.setattr(character_store, "DB_PATH", tmp_path / "voxdm_teste.db")
    monkeypatch.setattr(debug_archive, "_ARQUIVO_DIR", tmp_path / "playtest_debug")
    monkeypatch.setattr(ledger, "_LEDGER_DIR", tmp_path / "playtest_ledger")
    monkeypatch.setattr(settings, "SAVES_DIR", str(tmp_path / "saves"))


@pytest.fixture
def settings_mock(monkeypatch):
    """Sobrescreve variáveis de ambiente para testes sem .env real."""
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("QDRANT_URL", "https://test.qdrant.io")
    monkeypatch.setenv("QDRANT_API_KEY", "test-qdrant-key")
    monkeypatch.setenv("NEO4J_URI", "neo4j+s://test.databases.neo4j.io")
    monkeypatch.setenv("NEO4J_PASSWORD", "test-neo4j-password")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    from config import Settings
    return Settings()


@pytest.fixture
def modulo_teste_path() -> str:
    """Caminho para o módulo de teste padrão."""
    return "./modulo_teste/modulo_teste_v1.2.json"
