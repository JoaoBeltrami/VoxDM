"""
Monta o contexto de 3 camadas para o LLM a partir do estado atual da sessão.

Por que existe: orquestra working_memory + qdrant + neo4j em um único ContextoMontado,
    respeitando o budget de tokens e avaliando trigger_conditions de secrets.
Dependências: engine/memory/{working_memory,qdrant_client,neo4j_client}, engine/llm/prompt_builder
Armadilha: avaliar trigger_conditions em ordem crescente de custo (RAM → SQLite → Neo4j)
    para curto-circuitar ANDs sem fazer I/O desnecessário.

Exemplo:
    builder = ContextBuilder()
    contexto = await builder.montar("eu quero falar com Fael", working_mem, schema)
    msgs = montar_mensagens(contexto)
    resposta = await groq.completar(msgs)
"""

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

import structlog

from config import settings
from engine.auth.identity import Owner, exigir_dono
from engine.llm.types import RE_COMBATE as _RE_COMBATE
from engine.llm.types import RE_ROLAGEM as _RE_ROLAGEM
from engine.llm.types import ContextoMontado, SecretVisivel, e_turno_de_rolagem
from engine.memory.neo4j_client import Neo4jMemoryClient
from engine.memory.qdrant_client import QdrantMemoryClient
from engine.memory.working_memory import WorkingMemory
from engine.npc.afeto import aplicar_afeto

log = structlog.get_logger()

# Número de resultados por camada de memória
TOP_K_SEMANTICO  = 5
TOP_K_EPISODICO  = 3
TOP_K_REGRAS     = 3

# Re-rank de precisão: gap de score (cosseno) abaixo do melhor resultado a partir
# do qual um chunk é considerado "cauda marginal" e descartado. Calibrado para
# paraphrase-multilingual-MiniLM-L12-v2 (relevantes ~0.5-0.7). Relativo ao topo
# de CADA query: query focada injeta poucos chunks, query ampla injeta até o cap.
_GAP_RELEVANCIA = 0.10

# Trust mínimo padrão quando secret não define min_trust_level
_TRUST_PADRAO = 2

# Tamanho mínimo da transcrição (palavras) para não incluir localização na query.
# Queries curtas ("ajuda", "ok") se beneficiam do contexto de localização;
# queries longas já têm contexto suficiente.
_QUERY_CURTA_LIMITE = 5


# TTL do cache de relações Neo4j. Relações de lore (quem-conhece-quem, facções)
# são IMUTÁVEIS durante a sessão — só [AFETO] muda estado afetivo, que não passa
# por aqui. TTL longo ⇒ na prática "1 fetch bem-sucedido por entidade por sessão".
# Era 300s, curto demais: a MESMA entidade re-buscava e dava timeout a cada ~5min
# numa AuraDB free fria (teste #4: neo4j_timeout em aldric/maren/dalla quase todo
# turno). Como o ContextBuilder é per-sessão, isto basta.
_TTL_RELS_CACHE = 1800.0

# TTL do cache NEGATIVO (playtest 03/07, sess-6a851e0fa7f1): um id que NÃO existe
# no grafo (ex: NPC fantasma "guia-do-jogo" registrado por engano pelo extractor)
# nunca populava `_rels_cache` — só sucesso é cacheado — então pagava os 2s de
# timeout TODO turno, indefinidamente (18 timeouts numa sessão de 33 turnos).
# TTL curto (bem menor que o de sucesso): evita martelar o Neo4j num id inválido
# turno a turno, mas ainda permite um retry eventual — a entidade pode passar a
# existir de verdade (ex: ingest incremental, ou o id era só temporariamente ruim).
_TTL_RELS_CACHE_FALHA = 90.0

# NEO4J-DOWN-1 (playtest 10/07, sess-cc69c30f7c4f): o cache negativo acima é
# POR ENTIDADE — protege a MESMA entidade de martelar o Neo4j, mas quando a
# instância inteira está fora (AuraDB pausada/DNS não resolve), cada entidade
# NOVA na cena ainda paga os 2s inteiros de wait_for() na primeira vez que
# aparece, turno após turno, pela sessão inteira. Log real: ~2,3s de
# `context_ms` pago em TODO turno porque o Neo4j nunca respondia. Circuit
# breaker de SESSÃO: N falhas CONSECUTIVAS (qualquer entidade, qualquer método)
# abrem o circuito por um cooldown — durante ele, nem tenta I/O (retorna cache
# stale se houver, senão vazio). Half-open após o cooldown: a próxima chamada
# tenta de novo; sucesso fecha o circuito, falha reabre com cooldown fresco.
_CIRCUITO_LIMIAR_FALHAS = 3
_CIRCUITO_COOLDOWN = 60.0


class ContextBuilder:
    """
    Orquestra a montagem do contexto de 3 camadas para cada turno de jogo.

    Instanciar uma vez por sessão e reutilizar — os clientes mantêm conexões abertas.
    """

    # Palavras sem semântica para ignorar ao extrair keywords de player_action
    _STOP_PT: frozenset[str] = frozenset({
        "de", "do", "da", "dos", "das", "e", "o", "a", "os", "as",
        "em", "no", "na", "para", "por", "com", "entre", "sobre", "ver",
    })

    def __init__(self, owner: Owner) -> None:
        # Dono da sessão — obrigatório e validado AQUI, na construção. Toda
        # leitura de memória de jogo deste builder (episódico no Qdrant, estado
        # de NPC no Neo4j) usa este dono; lore e regras são acervo e não usam.
        # Falhar na construção é melhor que descobrir no turno 12 que a sessão
        # nasceu sem dono.
        exigir_dono(owner)
        self.owner: Owner = owner
        self._qdrant = QdrantMemoryClient()
        self._neo4j = Neo4jMemoryClient()
        self._schema_cache: dict[str, Any] | None = None
        self._ids_grafo_cache: set[str] | None = None
        # Cache de relações Neo4j (teste #3/#4: as MESMAS 3 entidades eram
        # consultadas TODO turno — ~2s desperdiçados em timeout). TTL longo
        # (_TTL_RELS_CACHE) + stale-while-revalidate no _buscar_rels: uma vez
        # buscado com sucesso, a entidade não re-consulta nem volta a dar timeout.
        self._rels_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        # Cache NEGATIVO — id que deu timeout/erro E não tem valor bom anterior
        # pra servir stale. TTL curto (_TTL_RELS_CACHE_FALHA): não persegue o
        # Neo4j turno a turno num id fantasma, mas ainda tenta de novo eventualmente.
        self._rels_cache_falha: dict[str, float] = {}
        # NEO4J-DOWN-1: circuit breaker de sessão (ver constantes acima).
        self._neo4j_falhas_consecutivas: int = 0
        self._neo4j_circuito_aberto_ate: float = 0.0

    def _circuito_neo4j_aberto(self) -> bool:
        """True se o circuito está aberto (Neo4j fora, pulando I/O por ora)."""
        return time.monotonic() < self._neo4j_circuito_aberto_ate

    def _registrar_falha_neo4j(self) -> None:
        """Conta falha consecutiva; abre o circuito ao bater o limiar."""
        self._neo4j_falhas_consecutivas += 1
        if self._neo4j_falhas_consecutivas >= _CIRCUITO_LIMIAR_FALHAS:
            self._neo4j_circuito_aberto_ate = time.monotonic() + _CIRCUITO_COOLDOWN
            log.warning(
                "neo4j_circuito_aberto",
                falhas=self._neo4j_falhas_consecutivas,
                cooldown_s=_CIRCUITO_COOLDOWN,
            )

    def _registrar_sucesso_neo4j(self) -> None:
        """Sucesso fecha o circuito e zera o contador de falhas."""
        self._neo4j_falhas_consecutivas = 0
        self._neo4j_circuito_aberto_ate = 0.0

    def _carregar_schema(self) -> dict[str, Any]:
        """Carrega e cacheia o schema do módulo em memória."""
        if self._schema_cache is None:
            caminho = Path(settings.DEFAULT_MODULE_PATH)
            # Resolve paths relativos à raiz do projeto (onde config.py está)
            if not caminho.is_absolute():
                _raiz = Path(__file__).parent.parent.parent
                caminho = _raiz / settings.DEFAULT_MODULE_PATH.lstrip("./")
            if not caminho.exists():
                log.error("schema_nao_encontrado", path=str(caminho))
                self._schema_cache = {}
            else:
                with caminho.open(encoding="utf-8") as f:
                    self._schema_cache = json.load(f)
                log.info("schema_carregado", path=str(caminho))
        return self._schema_cache

    def _ids_no_grafo(self) -> set[str]:
        """IDs que EXISTEM no Neo4j — as entidades declaradas pelo módulo.

        NEO4J-FANTASMA-SERIAL-1 (auditoria 22/07): a maior fatia isolada de
        context_ms (até 1886ms num turno do playtest) era gasta consultando no
        grafo NPCs que o próprio Mestre acabou de inventar (ferreiro,
        ladroes-da-estrada, sacerdote-da-terra) — que NUNCA estarão lá. O grafo
        só tem as entidades autorais do módulo. Cacheado (schema é estático).
        """
        if self._ids_grafo_cache is None:
            schema = self._carregar_schema()
            ids: set[str] = set()
            for chave in ("npcs", "entities", "companions", "locations", "factions"):
                for x in schema.get(chave, []):
                    xid = str(x.get("id", "")).strip()
                    if xid:
                        ids.add(xid)
            self._ids_grafo_cache = ids
        return self._ids_grafo_cache

    # ── Avaliação de trigger_conditions ──────────────────────────────────────

    def _avaliar_condicao_simples(
        self,
        cond: dict[str, Any],
        working_mem: WorkingMemory,
    ) -> bool:
        """Avalia uma condição folha (sem filhos) contra o estado atual.

        Schema v1.2 usa "target" como campo genérico em vez de npc_id/location_id.
        """
        tipo: str = cond.get("type", "")
        valor: Any = cond.get("value")
        # "target" é o campo usado pelo schema v1.2
        alvo: str = cond.get("target", "")

        if tipo == "npc_trust":
            trust_min: int = int(valor or 0)
            return working_mem.trust_levels.get(alvo, 0) >= trust_min

        if tipo == "location_visited":
            return alvo == working_mem.location_id

        if tipo == "player_action":
            # alvo é kebab-case descrevendo a ação (ex: "perguntar-sobre-osmund")
            # Extrai palavras-chave (sem stopwords) e verifica no diálogo recente
            if not alvo:
                return False
            palavras = [
                p for p in alvo.replace("-", " ").split()
                if p not in self._STOP_PT and len(p) > 2
            ]
            if not palavras:
                return False
            return any(
                any(p in turno.texto.lower() for p in palavras)
                for turno in working_mem.dialogo_recente
                if turno.falante == "player"
            )

        if tipo == "item_used":
            return alvo in working_mem.player_inventory

        if tipo == "quest_stage":
            stage_id: str = str(valor or "")
            return working_mem.quest_stages.get(alvo, "") == stage_id

        if tipo == "faction_standing":
            minimo: int = int(valor or 0)
            return working_mem.faction_standings.get(alvo, 0) >= minimo

        # Tipo desconhecido → não satisfeita (seguro)
        log.warning("trigger_tipo_desconhecido", tipo=tipo)
        return False

    async def _avaliar_condicao(
        self,
        cond: dict[str, Any],
        working_mem: WorkingMemory,
    ) -> bool:
        """
        Avalia trigger_condition (simples ou composta AND/OR).

        Ordem crescente de custo: RAM → SQLite (futuro) → Neo4j (futuro).
        AND com curto-circuito — para na primeira condição falsa.
        """
        operador: str = cond.get("operator", "")

        if operador == "AND":
            for filho in cond.get("conditions", []):
                if not await self._avaliar_condicao(filho, working_mem):
                    return False  # curto-circuito
            return True

        if operador == "OR":
            for filho in cond.get("conditions", []):
                if await self._avaliar_condicao(filho, working_mem):
                    return True
            return False

        # Condição folha — sem filhos
        return self._avaliar_condicao_simples(cond, working_mem)

    # ── Canon do módulo (Schema v2) ───────────────────────────────────────────

    def _carregar_canon(self) -> list[str]:
        """Fatos de canon imutáveis declarados pelo módulo (Schema v2 `canon`).

        Aceita a forma v2 (lista de {fact, immutable}) e strings soltas. Vazio se
        o módulo não declara canon (v1.2 puro) — a regra genérica (canon.md)
        segue valendo. Cap defensivo de 8 fatos para não inflar o prompt.
        """
        schema = self._carregar_schema()
        bruto = schema.get("canon") or []
        fatos: list[str] = []
        for item in bruto:
            if isinstance(item, dict):
                texto = str(item.get("fact", "")).strip()
            else:
                texto = str(item).strip()
            if texto:
                fatos.append(texto)
        return fatos[:8]

    # ── Relações do grafo (cache + stale-while-revalidate) ────────────────────

    async def _buscar_rels_cached(self, entidade_id: str) -> list[dict[str, Any]]:
        """Relações de uma entidade no Neo4j, com cache per-sessão.

        Relações de lore são imutáveis na sessão → cache de TTL longo
        (_TTL_RELS_CACHE): após 1 fetch bem-sucedido, a entidade não re-consulta.
        Em timeout/erro, serve o último valor bom (stale-while-revalidate) em vez
        de [] — a AuraDB free é fria/lenta e timeouts são transitórios; sem isto,
        as MESMAS entidades davam timeout TODO turno (teste #4) e sumiam do prompt.

        Cache NEGATIVO (playtest 03/07): um id sem valor bom anterior (nunca teve
        sucesso — ex: NPC fantasma que não existe no grafo) também é cacheado por
        _TTL_RELS_CACHE_FALHA, bem mais curto. Sem isto, id inválido pagava 2s de
        timeout TODO turno pelo resto da sessão inteira.
        """
        agora = time.monotonic()
        em_cache = self._rels_cache.get(entidade_id)
        if em_cache is not None and agora - em_cache[0] < _TTL_RELS_CACHE:
            return em_cache[1]
        # NEO4J-DOWN-1: circuito aberto (Neo4j fora da sessão inteira) — nem
        # tenta I/O; serve stale se houver, senão vazio. Sem isto, cada
        # entidade NOVA continuaria pagando 2s de wait_for mesmo já sabendo
        # que o Neo4j está inalcançável.
        if self._circuito_neo4j_aberto():
            return em_cache[1] if em_cache is not None else []
        falha_em = self._rels_cache_falha.get(entidade_id)
        if falha_em is not None and agora - falha_em < _TTL_RELS_CACHE_FALHA:
            return []
        try:
            rels = await asyncio.wait_for(
                self._neo4j.buscar_relacionamentos(entidade_id),
                timeout=2.0,
            )
            self._rels_cache[entidade_id] = (agora, rels)
            self._rels_cache_falha.pop(entidade_id, None)
            self._registrar_sucesso_neo4j()
            return rels
        except TimeoutError:
            self._registrar_falha_neo4j()
            if em_cache is not None:
                return em_cache[1]  # stale-while-revalidate
            self._rels_cache_falha[entidade_id] = agora
            log.warning("neo4j_timeout", entidade=entidade_id)
            return []
        except Exception as e:
            self._registrar_falha_neo4j()
            if em_cache is not None:
                return em_cache[1]
            self._rels_cache_falha[entidade_id] = agora
            log.warning("neo4j_relacoes_falhou", entidade=entidade_id, erro=str(e))
            return []

    # ── Avaliação de secrets ──────────────────────────────────────────────────

    async def _avaliar_secrets(
        self,
        working_mem: WorkingMemory,
    ) -> list[SecretVisivel]:
        """Percorre os secrets do schema e retorna os que devem ser visíveis ao LLM."""
        schema = self._carregar_schema()
        secrets_raw: list[dict[str, Any]] = schema.get("secrets", [])
        visiveis: list[SecretVisivel] = []

        for secret in secrets_raw:
            # Schema v1.2 usa "known_by" (lista de NPCs que conhecem o secret)
            known_by: list[str] = secret.get("known_by") or []
            npc_id_raw: str = secret.get("npc_id") or (known_by[0] if known_by else "")

            trigger: dict[str, Any] | None = secret.get("trigger_condition")
            if not trigger:
                continue

            if not await self._avaliar_condicao(trigger, working_mem):
                continue

            trust_minimo: int = int(secret.get("min_trust_level", _TRUST_PADRAO))
            # Trust OK se qualquer NPC do known_by tem confiança suficiente
            npcs_para_checar: list[str] = known_by or ([npc_id_raw] if npc_id_raw else [])
            if trust_minimo > 0 and npcs_para_checar:
                if not any(
                    working_mem.trust_levels.get(n, 0) >= trust_minimo
                    for n in npcs_para_checar
                ):
                    continue

            # Preferir NPC presente na cena; fallback para o primeiro do known_by
            npc_ativo = npc_id_raw
            for n in npcs_para_checar:
                if n in working_mem.npcs_presentes:
                    npc_ativo = n
                    break

            npc_honesty = _buscar_honesty_npc(schema, npc_ativo)
            revelar = npc_honesty >= 0.5

            # Diretor de Arco (passo 3b, caminho A "NPC conta"): o NPC honesto
            # ENTREGA a verdade → o segredo está revelado pra campanha (alimenta
            # F4). Quem mente (revelar=False) passa o lie_content — o jogador não
            # "sabe" a verdade ainda. O caminho B ("jogador declara") é o marker
            # [SEGREDO_REVELADO] no turn_pipeline.
            if revelar:
                sid = str(secret.get("id", "")).strip()
                if sid:
                    working_mem.secrets_revelados.add(sid)

            visiveis.append(SecretVisivel(
                npc_id=npc_ativo,
                content=secret.get("content", ""),
                lie_content=secret.get("lie_content"),
                revelar=revelar,
            ))

        log.info("secrets_avaliados", total=len(visiveis))
        return visiveis

    # ── Extração de entidades mencionadas ────────────────────────────────────

    def _extrair_entidades_mencionadas(self, transcricao: str) -> list[str]:
        """
        Detecta IDs de entidades do schema citadas na transcrição.

        Compara tokens da transcrição contra nomes do schema (case-insensitive),
        em WORD-BOUNDARY (não substring) — playtest 03/07: "guia" batia dentro
        de "conseguia"/"seguia"/"guiar", reintroduzindo um NPC fantasma no
        contexto todo turno em que o jogador usasse qualquer uma dessas palavras
        comuns. `\\b` evita falso-positivo por substring sem perder o casamento
        de nome/primeiro-nome de verdade.
        Retorna lista de IDs kebab-case das entidades encontradas.

        Usado para enriquecer a query do Neo4j mesmo quando npcs_presentes está vazio.
        """
        schema = self._carregar_schema()
        transcricao_lower = transcricao.lower()
        encontrados: list[str] = []

        for categoria in ("npcs", "companions", "entities", "locations", "factions"):
            for elem in schema.get(categoria, []):
                if not isinstance(elem, dict):
                    continue
                nome: str = str(elem.get("name", "")).lower()
                eid: str = str(elem.get("id", ""))
                if not nome or not eid:
                    continue
                primeiro_nome = nome.split()[0] if nome else ""
                if (re.search(rf"\b{re.escape(nome)}\b", transcricao_lower) or
                        (len(primeiro_nome) >= 3 and
                         re.search(rf"\b{re.escape(primeiro_nome)}\b", transcricao_lower))):
                    encontrados.append(eid)

        return encontrados

    # ── Warmup e inferência ───────────────────────────────────────────────────

    async def inferir_npcs_presentes(self, location_id: str) -> list[str]:
        """Retorna ids dos NPCs/Companions presentes no local via grafo Neo4j.

        Timeout de 2s (mesmo padrão de `_buscar_rels_cached`): sem isto, uma
        conexão AuraDB free-tier stale (`ConnectionResetError` após ficar idle)
        bloqueia o turno inteiro por ~20s até o driver desistir sozinho —
        travando o WebSocket e derrubando a resposta do jogador em silêncio
        (playtest 01/07, sess-7893f3bdbd28).
        """
        if self._circuito_neo4j_aberto():
            log.warning("neo4j_circuito_aberto_pulando", entidade=location_id)
            return []
        try:
            npcs = await asyncio.wait_for(
                self._neo4j.buscar_npcs_no_local(location_id), timeout=2.0
            )
            ids = [n["id"] for n in npcs if n.get("id")]
            log.info("npcs_inferidos", location=location_id, total=len(ids))
            self._registrar_sucesso_neo4j()
            return ids
        except TimeoutError:
            self._registrar_falha_neo4j()
            log.warning("neo4j_timeout", entidade=location_id)
            return []
        except Exception as e:
            self._registrar_falha_neo4j()
            log.warning("npcs_inferir_falhou", location=location_id, erro=str(e))
            return []

    async def warmup(self) -> None:
        """Aquece Qdrant e Neo4j antes do primeiro ciclo real."""
        t0 = time.perf_counter()
        await asyncio.gather(
            self._qdrant.buscar_modulo("warmup", top_k=1),
            self._qdrant.buscar_regras("warmup", top_k=1),
            return_exceptions=True,
        )
        try:
            await self._neo4j.buscar_relacionamentos("__warmup__")
        except Exception:
            pass  # só warmup de conexão — Neo4j offline no boot não deve travar o startup
        log.info("context_builder_warmup", ms=int((time.perf_counter() - t0) * 1000))

    # ── Montagem do contexto completo ─────────────────────────────────────────

    async def montar(
        self,
        transcricao: str,
        working_mem: WorkingMemory,
    ) -> ContextoMontado:
        """
        Monta o contexto completo para um turno de jogo.

        Melhorias vs. v1:
        - Query inteligente: localização só é adicionada em queries curtas
        - Deduplicação por source_id: evita que o mesmo NPC ocupe 3 slots do top-5
        - Lookup de entidades mencionadas: consulta Neo4j para IDs citados na fala
          mesmo quando npcs_presentes está vazio

        Args:
            transcricao: O que o jogador disse (saída do STT).
            working_mem: Estado atual da sessão.

        Returns:
            ContextoMontado pronto para o prompt_builder.
        """
        # ── Query semântica inteligente ───────────────────────────────────────
        # Queries curtas ganham contexto de localização; queries longas não precisam
        palavras = transcricao.split()
        if len(palavras) <= _QUERY_CURTA_LIMITE:
            query_modulo = f"{transcricao} {working_mem.location_nome}"
        else:
            query_modulo = transcricao

        # Regras SRD só são buscadas quando há rolagem ativa — reduz prompt em
        # ~900 chars fora de momentos de resolução mecânica. Humano não relê o
        # manual de regras entre cada turno de diálogo.
        _tem_rolagem = bool(_RE_ROLAGEM.search(transcricao))
        _tem_combate = working_mem.em_combate or bool(_RE_COMBATE.search(transcricao))
        # RAG-INUTIL-1 (playtest 21/07): o turno 23 gastou 1886ms — 31% do turno
        # — pra buscar com a query "[Rolagem: d20 = 5]" e devolver 0 chunks de
        # lore e 2 de regra irrelevantes ("Bless" 0.49, "Crossbow, hand" 0.47,
        # raspando o threshold de 0.45). Um marcador de rolagem não tem conteúdo
        # semântico: a busca não podia dar certo. Em COMBATE a query de regras é
        # montada com classe/nível (tem conteúdo próprio) e continua valendo.
        _so_rolagem = e_turno_de_rolagem(transcricao)
        if _so_rolagem and not _tem_combate:
            _tem_rolagem = False
            log.debug("rag_pulado_turno_so_rolagem", transcricao=transcricao[:40])
        if _tem_rolagem and _tem_combate:
            _top_k_regras = 2  # combate ativo + rolagem — reduzido de 3
            if working_mem.player_class:
                query_regras = (
                    f"{working_mem.player_class} nível {working_mem.player_level} "
                    f"ataque combate {transcricao}"
                )
            else:
                query_regras = transcricao
        elif _tem_rolagem:
            _top_k_regras = 2  # salvaguardas e checks de perícia fora de combate
            query_regras = transcricao
        else:
            _top_k_regras = 0  # diálogo puro ou ação sem rolagem — sem regras
            query_regras = ""

        # ── Buscas em paralelo (Qdrant) ───────────────────────────────────────
        # buscar_regras é pulado quando _top_k_regras == 0 — evita roundtrip
        # desnecessário ao Qdrant nos turnos de diálogo puro.
        async def _talvez_buscar_regras() -> list[dict[str, Any]]:
            if _top_k_regras == 0:
                return []
            return await self._qdrant.buscar_regras(query_regras, top_k=_top_k_regras)

        # Lore e episódico partem da fala do jogador. Num turno que é só rolagem
        # não HÁ fala — buscar por "[Rolagem: d20 = 5]" é pagar latência por
        # ruído (RAG-INUTIL-1). O que importa nesse turno já está no brief.
        async def _talvez_buscar_lore() -> list[dict[str, Any]]:
            if _so_rolagem:
                return []
            return await self._qdrant.buscar_modulo(query_modulo, top_k=TOP_K_SEMANTICO + 2)

        async def _talvez_buscar_episodico() -> list[dict[str, Any]]:
            if _so_rolagem:
                return []
            return await self._qdrant.buscar_memoria(
                self.owner, transcricao, top_k=TOP_K_EPISODICO,
            )

        _brutos: list[Any] = await asyncio.gather(
            _talvez_buscar_lore(),
            _talvez_buscar_episodico(),
            _talvez_buscar_regras(),
            return_exceptions=True,
        )
        _bruto_sem, _bruto_ep, _bruto_reg = _brutos

        # Tratar erros de coleção ausente (episodic pode não existir ainda)
        chunks_sem: list[dict[str, Any]] = []
        chunks_ep: list[dict[str, Any]] = []
        chunks_reg: list[dict[str, Any]] = []
        # BaseException (não Exception): `return_exceptions=True` também devolve
        # CancelledError como VALOR, e ela não herda de Exception.
        if isinstance(_bruto_sem, BaseException):
            log.warning("qdrant_modulo_falhou", erro=str(_bruto_sem))
        else:
            chunks_sem = _bruto_sem
        if isinstance(_bruto_ep, BaseException):
            log.info("qdrant_episodico_ausente", motivo=str(_bruto_ep))
        else:
            chunks_ep = _bruto_ep
        if isinstance(_bruto_reg, BaseException):
            log.warning("qdrant_regras_falhou", erro=str(_bruto_reg))
        else:
            chunks_reg = _bruto_reg

        # ── Dedup por source_id + re-rank de precisão (corta cauda marginal) ──
        # Antes: dedup e pega top-5 cegamente. Agora: dedup, depois descarta
        # chunks cujo score fica abaixo do gap relativo ao melhor — query focada
        # injeta menos chunks (menos tokens/ruído), query ampla mantém até o cap.
        chunks_sem_dedup = _deduplicar_por_source_id(chunks_sem)  # type: ignore[arg-type]
        chunks_sem = _selecionar_por_relevancia(chunks_sem_dedup, TOP_K_SEMANTICO)
        chunks_ep_disp = chunks_ep if isinstance(chunks_ep, list) else []
        chunks_ep = _selecionar_por_relevancia(chunks_ep_disp, TOP_K_EPISODICO)

        # ── Entidades para consulta no Neo4j ─────────────────────────────────
        # Combina npcs_presentes + entidades mencionadas na transcrição.
        # NEO4J-FANTASMA-SERIAL-1: `entidades_mencionadas` JÁ é filtrada contra o
        # schema; o vazamento era `npcs_presentes`, que traz NPCs inventados em
        # runtime direto pro grafo. Filtramos contra os ids que existem lá — um
        # NPC de runtime (ou renomeado) retornaria vazio de qualquer forma, então
        # pular a consulta é ganho puro de latência, sem perda de contexto.
        entidades_mencionadas = self._extrair_entidades_mencionadas(transcricao)
        ids_grafo = self._ids_no_grafo()
        presentes_no_grafo = [n for n in working_mem.npcs_presentes[:3] if n in ids_grafo]
        ids_para_grafo: list[str] = list(
            dict.fromkeys(presentes_no_grafo + entidades_mencionadas[:3])
        )  # dict.fromkeys preserva ordem e deduplica

        # ── Relações do grafo (paralelo) ──────────────────────────────────────
        # Antes: 4 chamadas Neo4j sequenciais com timeout 2s cada (até 8s no pior caso).
        # Agora: gather com timeout 2s — pior caso é 2s independente de N entidades.
        # O cache + stale-while-revalidate vive em _buscar_rels_cached.
        relacoes: list[dict[str, Any]] = []
        if ids_para_grafo:
            resultados_neo4j = await asyncio.gather(
                *(self._buscar_rels_cached(eid) for eid in ids_para_grafo[:4]),
                return_exceptions=False,  # exceções já tratadas no helper
            )
            for rels in resultados_neo4j:
                relacoes.extend(rels)

            # AFETO-NUNCA-LIDO-1 (varredura 11/08): `buscar_afeto_npc` existia
            # desde que o sistema de relações entrou e NUNCA foi chamado — a
            # engine gravava afeto/medo/respeito/rancor no Neo4j e nunca lia de
            # volta. Dava pra atacar um NPC, voltar na sessão seguinte e ser
            # recebido como um estranho simpático. Vai no MESMO gather (não é
            # round-trip novo por turno) e só para os presentes, porque é o
            # dossiê deles que o rótulo alimenta. Falha silenciosa por design:
            # afeto é tempero, e nunca pode custar um turno.
            if presentes_no_grafo and not self._circuito_neo4j_aberto():
                try:
                    afetos = await asyncio.wait_for(
                        asyncio.gather(
                            *(
                                self._neo4j.buscar_afeto_npc(self.owner, n)
                                for n in presentes_no_grafo
                            ),
                            return_exceptions=True,
                        ),
                        timeout=2.0,
                    )
                    for npc_id, afeto in zip(presentes_no_grafo, afetos, strict=False):
                        if isinstance(afeto, dict) and afeto:
                            rotulo = aplicar_afeto(working_mem, npc_id, afeto)
                            if rotulo:
                                log.info("afeto_npc_aplicado", npc=npc_id, rotulo=rotulo)
                except (TimeoutError, Exception) as e:  # noqa: B014
                    log.warning("afeto_npc_falhou", erro=str(e)[:80])

        # ── Avaliação de secrets ──────────────────────────────────────────────
        secrets = await self._avaliar_secrets(working_mem)

        contexto = ContextoMontado(
            working_memory=working_mem,
            chunks_semanticos=chunks_sem,     # type: ignore[arg-type]
            chunks_episodicos=chunks_ep,      # type: ignore[arg-type]
            chunks_regras=chunks_reg,         # type: ignore[arg-type]
            relacoes_grafo=relacoes,
            secrets_visiveis=secrets,
            transcricao_atual=transcricao,
            canon_modulo=self._carregar_canon(),
        )

        log.info(
            "contexto_montado",
            sem=len(chunks_sem),   # type: ignore[arg-type]
            sem_disp=len(chunks_sem_dedup),  # disponíveis antes do re-rank de precisão
            ep=len(chunks_ep),     # type: ignore[arg-type]
            ep_disp=len(chunks_ep_disp),
            reg=len(chunks_reg),   # type: ignore[arg-type]
            rels=len(relacoes),
            secrets=len(secrets),
            entidades_detectadas=entidades_mencionadas,
        )
        return contexto


# ── Helpers ───────────────────────────────────────────────────────────────────

def _buscar_honesty_npc(schema: dict[str, Any], npc_id: str) -> float:
    """Retorna o campo honesty de um NPC/Companion pelo id. Default 0.5."""
    for categoria in ("npcs", "companions"):
        for entidade in schema.get(categoria, []):
            if entidade.get("id") == npc_id:
                return float(entidade.get("honesty", 0.5))
    return 0.5


def _selecionar_por_relevancia(
    chunks: list[dict[str, Any]],
    top_k: int,
    gap: float = _GAP_RELEVANCIA,
    min_keep: int = 1,
) -> list[dict[str, Any]]:
    """Re-rank de precisão: mantém só os chunks densos em relevância.

    Em vez de pegar cegamente os top_k, corta a "cauda marginal" — descarta
    chunks cujo _score fica `gap` abaixo do melhor resultado DESTA query. Efeito:
    - query focada (1 match domina): injeta 1-2 chunks, economiza tokens;
    - query ampla (vários comparáveis): injeta até top_k, preserva recall.

    Garantias: nunca devolve mais que top_k (só reduz vs. comportamento antigo),
    nunca menos que min_keep (sempre mantém o melhor). Reduz tokens E ruído sem
    um cross-encoder/modelo novo — usa o score do bi-encoder que já temos.
    """
    if not chunks:
        return []
    ordenados = sorted(chunks, key=lambda c: float(c.get("_score", 0.0)), reverse=True)
    corte = float(ordenados[0].get("_score", 0.0)) - gap
    selecionados = [
        c for c in ordenados[:top_k]
        if float(c.get("_score", 0.0)) >= corte
    ]
    if len(selecionados) < min_keep:
        selecionados = ordenados[:min_keep]
    return selecionados


def _deduplicar_por_source_id(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Remove chunks duplicados pelo mesmo source_id, mantendo o de maior _score.

    Evita que um NPC com description + backstory + personality apareça 3×
    no top-5, desperdiçando budget de tokens com variações do mesmo conteúdo.

    Chunks sem source_id são preservados (chunks de regras SRD legítimos podem
    não ter source_id). O log de warning marca casos suspeitos para auditoria
    da ingestão — chunks do módulo deveriam SEMPRE ter source_id.
    """
    vistos: dict[str, dict[str, Any]] = {}
    sem_source: list[dict[str, Any]] = []
    for chunk in chunks:
        sid = chunk.get("source_id", "")
        if not sid:
            # Chunks de regras (voxdm_rules) frequentemente não têm source_id —
            # OK. Mas se vier um chunk de módulo sem source_id, é bug de ingestão.
            tipo = chunk.get("source_type", "")
            if tipo and tipo not in ("rule", "spell", "condition", "equipment", "class"):
                log.warning("chunk_sem_source_id", source_type=tipo, preview=str(chunk.get("text", ""))[:60])
            sem_source.append(chunk)
            continue
        score = float(chunk.get("_score", 0.0))
        if sid not in vistos or score > float(vistos[sid].get("_score", 0.0)):
            vistos[sid] = chunk
    # Reordena por score descendente para manter a ordem original de relevância
    deduped = sorted(vistos.values(), key=lambda c: float(c.get("_score", 0.0)), reverse=True)
    # Chunks sem source_id vão ao final por score (não dedup, mas mantidos)
    sem_source_ord = sorted(sem_source, key=lambda c: float(c.get("_score", 0.0)), reverse=True)
    return deduped + sem_source_ord
