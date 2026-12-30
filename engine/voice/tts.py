"""
engine/voice/tts.py
Síntese de voz: Kokoro-82M (padrão do narrador, local) + Edge TTS — ordem por `settings.TTS_PRINCIPAL`.

Fluxo:
  texto do Mestre → TTSEngine.sintetizar() → bytes de áudio → reprodução

Edge TTS:
  - Voz neural da Microsoft, gratuita, async nativo
  - Suporte a SSML para pronúncia de termos D&D em inglês
  - Requer conexão com internet
  - Voz PT-BR: pt-BR-FranciscaNeural

Kokoro:
  - Modelo local de 82M parâmetros, offline, roda na GPU
  - Ativado automaticamente quando Edge TTS falha
  - Instalação: uv pip install kokoro (nome correto — não usar kokoro-tts)
"""

import asyncio
import io
import json
import re
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import edge_tts
import structlog

from config import settings
from engine.voice.language import Idioma

# Teto de chamadas Edge TTS simultâneas.
#
# Era 2, com a justificativa "mais que isso causa NoAudioReceived por rate-limit
# do servidor Microsoft". A auditoria do playtest 26/07 mediu contra o Edge TTS
# REAL (5 sentenças de um turno de produção, N=3, mediana): conc=2 → 3644ms,
# conc=5 → 1324ms, conc=8 → 1250ms — ZERO falhas em qualquer nível. A latência
# por sentença fica ~1,2s independente da concorrência (é round-trip puro).
# O teto de 2 era o maior custo de latência do turno: com TTS respondendo por
# 3937ms de um turno de 6540ms, a voz — não o LLM (1003ms) — era o gargalo.
#
# Armadilha: este semáforo é ANINHADO com `_TTS_MAX_CONCORRENTE` em
# api/websocket.py. O MENOR dos dois é que vale — subir só um não faz nada.
_EDGE_MAX_CONCORRENTE = 6
# Por event loop: a suíte de testes cria loops distintos, e um Semaphore global
# ligado a outro loop levanta "bound to a different event loop".
_edge_sems: dict[Any, asyncio.Semaphore] = {}


def _obter_edge_sem() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _edge_sems.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(_EDGE_MAX_CONCORRENTE)
        _edge_sems[loop] = sem
    return sem

log = structlog.get_logger(__name__)

# NOTA: SSML não funciona com edge-tts. O endpoint Microsoft Edge TTS (gratuito)
# REJEITA qualquer SSML no body do texto — testado em 20/05/26 com <prosody> e
# <break> isolados, ambos retornam NoAudioReceived. Apenas os parâmetros globais
# rate/pitch/volume do construtor Communicate funcionam. Para nuances por
# sentença, usar _adicionar_nuances_pontuacao (engineering de pontuação).
# Migrar para Azure Cognitive Services se precisar de SSML real (paga).

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Voz principal PT-BR — Francisca Neural é a melhor voz PT disponível no Edge TTS
EDGE_VOZ_PTBR: str = "pt-BR-FranciscaNeural"

# Voz EN para quando o jogador fala inglês
EDGE_VOZ_EN: str = "en-US-GuyNeural"

# Ajustes de prosódia para soar mais como um narrador de RPG.
# Histórico: -12% antes de 27/05 (soava soporífero em sessão real). +3% =
# bump de 15 pontos perceptível pelo usuário, ainda dentro de "narração
# pausada" pra Edge TTS. Sincronizado com _NARRATOR_RATE em voice_manager.py.
EDGE_RATE: str = "+3%"
EDGE_PITCH: str = "+0Hz"  # tom natural — FranciscaNeural já tem timbre narrativo

# Caminho do dicionário de pronúncia D&D
_DICT_PATH: Path = Path(__file__).parent.parent / "pronunciation" / "dictionary.json"

# Cache do dicionário (carregado uma vez)
_DICIONARIO: dict[str, str] | None = None


# ---------------------------------------------------------------------------
# Dicionário de pronúncia
# ---------------------------------------------------------------------------


def _get_dicionario() -> dict[str, str]:
    """Carrega o dicionário de pronúncia na primeira chamada (lazy load).

    O JSON é organizado em seções (chaves de categoria → dict de termos).
    Chaves que começam com '_' são metadados e são ignoradas.
    """
    global _DICIONARIO
    if _DICIONARIO is None:
        if not _DICT_PATH.exists():
            log.warning("Dicionário de pronúncia não encontrado", path=str(_DICT_PATH))
            _DICIONARIO = {}
        else:
            with open(_DICT_PATH, encoding="utf-8") as f:
                raw: dict = json.load(f)
            # Flatten: itera seções e mescla os termos em um dict plano
            plano: dict[str, str] = {}
            for chave, valor in raw.items():
                if chave.startswith("_"):
                    continue  # metadado — ignorar
                if isinstance(valor, dict):
                    plano.update(valor)
            _DICIONARIO = plano
            log.info("Dicionário de pronúncia carregado", termos=len(_DICIONARIO))
    return _DICIONARIO


def _aplicar_pronuncias(texto: str) -> str:
    """
    Substitui termos D&D pela grafia fonética PT-BR do dicionário.

    Substituição direta no texto — mais simples e mais confiável que tags
    <phoneme alphabet="ipa">, que exigem IPA real e distorcem o áudio quando
    recebem grafia fonética PT-BR (ex: "Fáier Bol" não é IPA válido).

    Args:
        texto: Texto do Mestre.

    Returns:
        Texto com termos substituídos pela pronúncia fonética.
    """
    dicionario = _get_dicionario()
    if not dicionario:
        return texto

    # Uma passada só, do termo mais longo pro mais curto e com limite de palavra.
    # Termo a termo e sem limite, "Rage" entrava em "coragem" e "Shield" comia o
    # começo de "Shield of Faith" antes de o nome inteiro ter chance.
    por_termo = {termo.lower(): fonetica for termo, fonetica in dicionario.items()}
    alternativas = "|".join(
        re.escape(t) for t in sorted(por_termo, key=len, reverse=True)
    )
    padrao = re.compile(rf"(?<!\w)({alternativas})(s?)(?!\w)", re.IGNORECASE)
    return padrao.sub(lambda m: por_termo[m[1].lower()] + m[2], texto)


def _limpar_markdown(texto: str) -> str:
    """Remove tudo que não é narrativa pura antes de chegar ao TTS.

    Cobre: markdown, eco de seções do prompt (=== ... ===), metadados de
    working memory (HP/Local/Hora), JSON, URLs, frases de recusa de IA e
    qualquer conteúdo técnico que soe como 'código' se lido em voz alta.
    """
    # ── Frases de quebra de personagem / recusa de IA ───────────────────────
    # Remove parágrafo inteiro que começa com padrão de meta-comentário do LLM.
    # Captura variações PT e EN mais comuns do llama/GPT safety layer.
    _RECUSA = re.compile(
        r'(?:^|\n)(?:'
        # Meta-identidade de IA
        r'(?:Como|Enquanto)\s+(?:IA|inteligência artificial|assistente|modelo|VoxDM|narrador)[^.!?\n]*[.!?]'
        r'|Minha\s+função\s+é\s+(?:narrar|criar|gerar)[^.!?\n]*[.!?]'
        # Recusas EN
        r'|(?:I\'?m\s+(?:sorry|unable|not able)|I cannot|I won\'?t|I must|I should not)[^.!?\n]*[.!?]'
        # Recusas PT
        r'|(?:Não posso|Não é possível|Lamento|Desculpe|Preciso esclarecer|Devo mencionar)'
        r'[^.!?\n]*[.!?]'
        # Meta-comentário sobre narração
        r'|(?:Como narrador|Enquanto narrador|Como mestre|Enquanto mestre)'
        r'[^.!?\n]*[.!?]'
        # Eco de instruções do prompt — o LLM às vezes repete a abertura do system message
        r'|Você é VoxDM[^.!?\n]*[.!?]'
        r'|Você está abrindo uma sessão[^.!?\n]*[.!?]'
        r'|Máximo \d+ frases[^.!?\n]*[.!?]'
        r'|Abertura de sessão[^.!?\n]*[.!?]'
        r'|Um mestre veterano[^.!?\n]*[.!?]'
        r')',
        re.IGNORECASE | re.MULTILINE,
    )
    texto = _RECUSA.sub('', texto)

    # ── URLs: https://..., http://... ────────────────────────────────────────
    texto = re.sub(r'https?://\S+', '', texto)

    # ── Separadores e cabeçalhos de seção do prompt ──────────────────────────
    # Ex: "=== CENA ATUAL ===" ou "--- seção ---"
    texto = re.sub(r'===.*?===', '', texto, flags=re.DOTALL)
    texto = re.sub(r'^---+\s*$', '', texto, flags=re.MULTILINE)

    # ── Blocos de instrução interna (prompt leak) ────────────────────────────
    # Remove o _LEMBRETE_SAIDA inteiro: o marcador + tudo que vem depois até o fim.
    # O LLM às vezes ecoa o lembrete no final da resposta — removendo o bloco
    # completo preserva a narração que veio antes.
    # LEMBRETE-VAZA-1 (review 24/07): o regex casava `[LEMBRETE DE SAÍDA`, texto
    # que NÃO EXISTE mais — o marcador real é `[LEMBRETE]` (prompt_builder
    # `_lembrete_saida`). Resultado: quando o LLM ecoava o lembrete, o jogador
    # OUVIA "PT-BR falado, sem markdown, listas, asteriscos…". Agora casa
    # qualquer coisa que abra com `[LEMBRETE`, e o `---` que o antecede também.
    texto = re.sub(r'-{2,}\s*\n?\s*\[LEMBRETE[\s\S]*', '', texto, flags=re.IGNORECASE)
    texto = re.sub(r'\[LEMBRETE[\s\S]*', '', texto, flags=re.IGNORECASE)
    texto = re.sub(r'\[INSTRUÇÕES INTERNAS.*?\]', '', texto, flags=re.DOTALL | re.IGNORECASE)

    # ── Eco de linhas do _LEMBRETE_SAIDA sem o marcador de colchete ──────────
    # Caso o LLM ecoe apenas parte do lembrete sem os colchetes
    texto = re.sub(r'^Responda em prosa falada.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^Use apenas vírgulas.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^PROIBIDO:.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    # LEMBRETE-VAZA-1: alinhados ao texto ATUAL do lembrete. O antigo casava
    # "Comece DIRETO com", e hoje a frase é "Comece DIRETO na narração" — o eco
    # passava batido. Genéricos de propósito, pra sobreviver à próxima redação.
    texto = re.sub(r'^Comece DIRETO\b.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^PT-BR falado\b.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^M[áa]ximo \d+ palavras\b.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^Siga o TOM\b.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^Termine com ponto\b.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^Escreva como narrador humano.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^O jogador ouve, não lê.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^Nunca use markdown.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)
    texto = re.sub(r'^Regras absolutas.*$', '', texto, flags=re.MULTILINE | re.IGNORECASE)

    # ── Linhas de cabeçalho de contexto injetado ────────────────────────────
    # Ex: "REGRAS DE JOGO:", "CONTEÚDO DO MÓDULO:", "SESSÕES ANTERIORES:"
    texto = re.sub(
        r'^(?:REGRAS DE JOGO|CONTEÚDO DO MÓDULO|SESSÕES ANTERIORES|CONTEXTO DA CENA'
        r'|INSTRUÇÕES|SYSTEM|ASSISTANT|USER)\s*:.*$',
        '',
        texto,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    # ── Metadados de estado da cena (working memory echo) ───────────────────
    texto = re.sub(
        r'^(?:HP|Local|Hora|Clima|Personagem|Condições|NPCs|Quests|Session|session_id'
        r'|Iteração|Status|Trust|Faction):.+$',
        '',
        texto,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    # ── JSON e colchetes técnicos ────────────────────────────────────────────
    # Limite 500 (era 200): marcadores [CONSEQUÊNCIA: ...] e [FIO: ...] podem
    # exceder 200 chars; [^\]] previne backtracking patológico.
    texto = re.sub(r'\{[^}]{0,500}\}', '', texto)
    texto = re.sub(r'\[[^\]]{0,500}\]', '', texto)

    # ── Markdown ─────────────────────────────────────────────────────────────
    texto = re.sub(r'\*{1,3}(.+?)\*{1,3}', r'\1', texto)       # bold/italic
    texto = re.sub(r'^#{1,6}\s+', '', texto, flags=re.MULTILINE)  # headers
    texto = re.sub(r'^\s*[-*]\s+', '', texto, flags=re.MULTILINE)  # listas
    texto = re.sub(r'`[^`]+`', '', texto)                         # inline code
    texto = re.sub(r'```[\s\S]*?```', '', texto)                  # code blocks

    # ── Notação de dados e números técnicos ─────────────────────────────────
    texto = re.sub(r'\b\d+d\d+\b', '', texto)   # 1d6, 3d8, etc.

    # ── Colapsa espaços e quebras de linha ───────────────────────────────────
    texto = re.sub(r'\n{2,}', ' ', texto)
    texto = re.sub(r'  +', ' ', texto)
    return texto.strip()


def _normalizar_para_tts(texto: str) -> str:
    """Passo 1: normalização de pontuação antes de chegar ao TTS.

    Converte pontuação tipográfica que o Edge TTS lê de forma estranha
    (em-dash lido como pausa abrupta, múltiplos pontos de exclamação como
    staccato, quebras de linha como silêncio total).
    """
    # UNICODE-EXOTICO-1 (A/B de modelo, 24/07): a família `openai/gpt-oss` —
    # agora o FALLBACK da cascata — emite caracteres tipográficos exóticos que
    # o Edge TTS não pronuncia bem. Medido na saída real: "Bem‑vindo" com
    # U+2011 (hífen NÃO-QUEBRÁVEL), que atravessava o strip inteiro e chegava ao
    # sintetizador. Normalizados pro equivalente ASCII antes de qualquer coisa.
    texto = texto.replace("‑", "-")          # hífen não-quebrável
    texto = texto.replace(" ", " ")          # espaço não-quebrável
    texto = texto.replace("​", "")           # zero-width space
    texto = texto.replace("‘", "'").replace("’", "'")   # aspas simples curvas
    texto = texto.replace(" — ", ", ")           # em-dash narrativo → vírgula com pausa
    texto = texto.replace("—", ", ")             # em-dash sem espaço
    texto = texto.replace("–", ", ")             # en-dash
    texto = re.sub(r"([!?])\1+", r"\1", texto)  # "!!!" → "!", "??" → "?"
    texto = re.sub(r"\.{4,}", "...", texto)      # "....." → "..."
    texto = re.sub(r"\s*\n+\s*", " ", texto)    # quebras de linha → espaço
    texto = re.sub(r"  +", " ", texto)           # colapsa espaços duplos
    return texto.strip()


# Gatilhos de drama narrativo — palavras/expressões que ganham vírgula antes
# para criar suspense. Edge TTS interpreta vírgula como pausa natural.
_RE_DRAMA_PRE_PAUSA = re.compile(
    r"(?<=\s)(de repente|subitamente|então|mas|porém|de súbito|num átimo|"
    r"sem aviso|abruptamente|inesperadamente|num instante)\s+",
    re.IGNORECASE,
)

# Revelações e viradas dramáticas — ganham "..." antes para pausa mais longa.
# Distintas dos gatilhos de drama acima: aqui o jogador está prestes a receber
# informação importante — o silêncio antes de "na verdade" é parte do reveal.
_RE_REVELACAO = re.compile(
    r"(?<=[^.!?,])\s+(na verdade|na realidade|mas afinal|mas então|o que não se sabe|"
    r"o segredo é|a verdade é|o que ninguém sabe|revela-se que|descobre-se que)\s+",
    re.IGNORECASE,
)

# Sussurros e segredos — preceder com "..." cria entrada suave/etérea.
_RE_SUSSURRO_CTX = re.compile(
    r"\b(sussurr\w+|murmur\w+|em voz baixa|baixinho|em segredo|discretamente)\b",
    re.IGNORECASE,
)

# Início de sentenças com palavra de impacto curta — adicionar vírgula
# após o verbo dá respiração antes do clímax ("Cuidado, atrás de você!").
_RE_IMPACTO_FRASE_CURTA = re.compile(
    r"\b(cuidado|olhe|veja|atenção|alerta|silêncio|escute|ouça)\b\s+",
    re.IGNORECASE,
)


def _adicionar_nuances_pontuacao(texto: str) -> str:
    """Passo 2 (sem SSML): engineering de pontuação para drama narrativo.

    Edge TTS lê pontuação como pausa e entonação. Inserindo vírgulas e
    reticências em pontos dramáticos, ganhamos prosódia sem precisar de SSML
    (que o edge_tts.Communicate escapa automaticamente).

    Regras:
    - Gatilhos de drama ("de repente", "então", "mas") → vírgula antes
      para criar a respiração que um narrador faz na mesa.
    - Sussurros/segredos → "..." antes do verbo para entrada etérea.
    - Palavras de impacto isoladas ("Cuidado") → vírgula após para
      pausa antes do que vem ("Cuidado, atrás de você!").
    """
    # Revelações: primeiro — antes do drama comma, para que "mas afinal"
    # receba "..." e não apenas vírgula (lookbehind bloqueia pós-vírgula).
    texto = _RE_REVELACAO.sub(
        lambda m: f"... {m.group(1).lower()} ",
        texto,
    )

    # Drama: vírgula antes de palavras de viragem narrativa
    texto = _RE_DRAMA_PRE_PAUSA.sub(
        lambda m: f", {m.group(1).lower()} ",
        texto,
    )

    # Sussurro: "..." antes do verbo se ainda não há (evita acumular)
    def _add_suspense(m: re.Match[str]) -> str:
        antes = texto[max(0, m.start() - 4):m.start()]
        if "..." in antes:
            return m.group(0)  # já tem pausa
        return f"... {m.group(0)}"
    texto = _RE_SUSSURRO_CTX.sub(_add_suspense, texto)

    # Impacto: "Cuidado!" → "Cuidado!" continua, mas "Cuidado atrás" → "Cuidado, atrás"
    texto = _RE_IMPACTO_FRASE_CURTA.sub(
        lambda m: f"{m.group(1)}, ",
        texto,
    )

    # Limpa vírgulas duplas/sequenciais que o pipeline pode gerar.
    # Itera até estabilizar — substituições podem criar novos pares.
    for _ in range(3):
        novo = re.sub(r",(\s*,)+", ",", texto)
        if novo == texto:
            break
        texto = novo
    texto = re.sub(r"\s+,", ",", texto)
    return texto


# ---------------------------------------------------------------------------
# Edge TTS
# ---------------------------------------------------------------------------


class EdgeTTSEngine:
    """
    Motor de síntese via Microsoft Edge TTS.

    Gratuito, async nativo, suporte SSML completo.
    Requer internet — ~200–400ms de latência na primeira requisição.

    Instalação: uv pip install edge-tts
    """

    def __init__(
        self,
        voz_ptbr: str = EDGE_VOZ_PTBR,
        voz_en: str = EDGE_VOZ_EN,
    ) -> None:
        self._voz_ptbr = voz_ptbr
        self._voz_en = voz_en

    def _selecionar_voz(self, idioma: Idioma) -> str:
        """Retorna a voz adequada para o idioma."""
        if idioma == Idioma.EN:
            return self._voz_en
        return self._voz_ptbr  # PT-BR e MISTO usam voz PT

    async def sintetizar(
        self,
        texto: str,
        idioma: Idioma = Idioma.PTBR,
        voice_override: str | None = None,
        rate_override: str | None = None,
        pitch_override: str | None = None,
    ) -> bytes:
        """
        Sintetiza texto completo em áudio MP3.

        Usa semáforo (máx 2 concurrent) + retry tenacity (3 tentativas) para
        lidar com instabilidade do serviço Microsoft Edge TTS.
        """
        voz = voice_override or self._selecionar_voz(idioma)
        rate = rate_override or EDGE_RATE
        pitch = pitch_override or EDGE_PITCH
        texto_limpo = _adicionar_nuances_pontuacao(
            _normalizar_para_tts(_aplicar_pronuncias(_limpar_markdown(texto)))
        )

        if not texto_limpo.strip():
            return b""

        logger = log.bind(voz=voz, chars=len(texto), idioma=idioma)
        logger.info("Sintetizando (Edge TTS)")

        tentativa = 0
        ultimo_erro: Exception | None = None
        while tentativa < 3:
            tentativa += 1
            try:
                async with _obter_edge_sem():
                    communicate = edge_tts.Communicate(texto_limpo, voz, rate=rate, pitch=pitch)
                    buffer = io.BytesIO()
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            buffer.write(chunk["data"])
                    audio = buffer.getvalue()
                    if audio:
                        return audio
                    # Vazio sem exceção → NoAudioReceived em versões antigas
                    raise RuntimeError("Edge TTS retornou áudio vazio")
            except Exception as exc:
                ultimo_erro = exc
                if tentativa < 3:
                    # Sleep FORA do semáforo: enquanto aguarda retry, outras
                    # sínteses paralelas podem usar os 2 slots disponíveis.
                    # Dentro do sem, o slot ficaria bloqueado por 0.4-0.8s à toa.
                    log.debug("edge_tts_retry", tentativa=tentativa, erro=str(exc)[:80])
                    await asyncio.sleep(0.4 * tentativa)

        if ultimo_erro:
            raise ultimo_erro
        raise RuntimeError("Edge TTS falhou sem exceção capturada")

    async def sintetizar_stream(
        self,
        texto: str,
        idioma: Idioma = Idioma.PTBR,
    ) -> AsyncIterator[bytes]:
        """
        Sintetiza texto em chunks de áudio (menor latência de first-byte).

        Ideal para respostas longas do Mestre — o jogador começa a ouvir
        antes de toda a síntese terminar.

        Args:
            texto:  Texto do Mestre a sintetizar.
            idioma: Idioma para seleção de voz.

        Yields:
            Chunks de bytes MP3 prontos para reprodução.
        """
        voz = self._selecionar_voz(idioma)
        texto_limpo = _adicionar_nuances_pontuacao(
            _normalizar_para_tts(_aplicar_pronuncias(_limpar_markdown(texto)))
        )

        log.info("Sintetizando stream (Edge TTS)", voz=voz, chars=len(texto))

        async with _obter_edge_sem():
            communicate = edge_tts.Communicate(texto_limpo, voz, rate=EDGE_RATE, pitch=EDGE_PITCH)
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]


# ---------------------------------------------------------------------------
# Kokoro TTS (fallback offline)
# ---------------------------------------------------------------------------


class KokoroTTSEngine:
    """
    Motor de síntese via Kokoro-82M (local, offline, GPU).

    Modelo TTS local de 82M parâmetros. Qualidade inferior ao Edge TTS,
    mas funciona sem internet na RTX 2060 Super.

    Instalação: uv pip install kokoro  ← nome correto (não kokoro-tts)
    Modelos: automático no primeiro uso (~300MB)
    """

    # Códigos de idioma Kokoro: 'p' = PT-BR, 'a' = EN-US
    _LANG_CODES: dict[Idioma, str] = {
        Idioma.PTBR: "p",
        Idioma.MISTO: "p",
        Idioma.EN: "a",
    }

    # Vozes disponíveis por idioma
    # KOKORO-VOICE-1 (teste 09/06): "bf_emma" é INGLESA britânica — o fallback
    # sintetizava PT-BR com fonética en-GB. "pf_dora" é a voz PT nativa do Kokoro.
    _VOZES: dict[str, str] = {
        "p": "pf_dora",   # PT feminina (nativa)
        "a": "am_adam",   # EN masculina
    }

    def __init__(self) -> None:
        # Pipeline por lang_code — carregado sob demanda
        self._pipelines: dict[str, object] = {}

    def _carregar_pipeline(self, lang_code: str) -> object:
        """Carrega pipeline Kokoro para o idioma (lazy, sync)."""
        if lang_code in self._pipelines:
            return self._pipelines[lang_code]

        try:
            from kokoro import KPipeline  # uv pip install kokoro
        except ImportError as exc:
            raise ImportError(
                "Kokoro não instalado — rodar: uv pip install kokoro"
            ) from exc

        log.info("Carregando pipeline Kokoro", lang_code=lang_code)
        pipeline = KPipeline(lang_code=lang_code)
        self._pipelines[lang_code] = pipeline
        return pipeline

    async def sintetizar(
        self,
        texto: str,
        idioma: Idioma = Idioma.PTBR,
    ) -> bytes:
        """
        Sintetiza texto em áudio WAV via Kokoro (offline).

        Args:
            texto:  Texto a sintetizar.
            idioma: Idioma para seleção de pipeline e voz.

        Returns:
            bytes de áudio WAV (24kHz, mono, 16-bit).
        """
        import numpy as np

        lang_code = self._LANG_CODES.get(idioma, "p")
        voz = self._VOZES[lang_code]

        def _sintetizar_sync() -> bytes:
            pipeline = self._carregar_pipeline(lang_code)
            voz_real = voz

            log.info("Sintetizando (Kokoro)", chars=len(texto), voz=voz_real)

            try:
                amostras: list[np.ndarray] = []
                for _, _, audio in pipeline(texto, voice=voz_real):
                    if audio is not None:
                        amostras.append(audio)
            except Exception as exc_voz:
                msg = str(exc_voz).lower()
                if voz_real != "bf_emma" and any(k in msg for k in ("hub", "cache", "locate", "local disk")):
                    log.warning("kokoro_voz_nao_encontrada", voz=voz_real, fallback="bf_emma")
                    voz_real = "bf_emma"
                    amostras = []
                    for _, _, audio in pipeline(texto, voice=voz_real):
                        if audio is not None:
                            amostras.append(audio)
                else:
                    raise

            if not amostras:
                log.warning("Kokoro não gerou áudio", texto_preview=texto[:40])
                return b""

            audio_total = np.concatenate(amostras)

            # Converte para WAV PCM 16-bit em memória
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)       # 16-bit
                wav_file.setframerate(24_000)  # Kokoro usa 24kHz
                wav_file.writeframes(
                    (audio_total * 32_767).astype(np.int16).tobytes()
                )

            audio_bytes = buffer.getvalue()
            log.info("Kokoro concluído", bytes=len(audio_bytes))
            return audio_bytes

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _sintetizar_sync)


# ---------------------------------------------------------------------------
# Fachada unificada
# ---------------------------------------------------------------------------


class TTSEngine:
    """
    Fachada de TTS com fallback automático Edge TTS → Kokoro.

    Uso:
        tts = TTSEngine()
        audio = await tts.sintetizar("Os orcs avançam pela porta!")
        # reproduzir audio com pygame, sounddevice, etc.

    O fallback para Kokoro é transparente — apenas o log indica a troca.
    """

    def __init__(self) -> None:
        self._edge = EdgeTTSEngine()
        self._kokoro = KokoroTTSEngine()

    @staticmethod
    def kokoro_primeiro(voice: str | None) -> bool:
        """True quando o Kokoro deve tentar ANTES do Edge.

        Só para a voz PADRÃO do narrador (None ou a voz PT padrão). Voz
        escolhida explicitamente — seletor do jogador, voz de NPC — é uma voz
        Edge pelo nome e vai pro Edge, senão a escolha seria ignorada calada.
        """
        if settings.TTS_PRINCIPAL != "kokoro":
            return False
        return voice is None or voice == EDGE_VOZ_PTBR

    async def sintetizar(
        self,
        texto: str,
        idioma: Idioma = Idioma.PTBR,
        voice: str | None = None,
        rate: str | None = None,
        pitch: str | None = None,
    ) -> bytes:
        """
        Sintetiza texto com fallback automático Edge TTS → Kokoro.

        Quando voice_override falha (ex: voz inválida salva em localStorage),
        tenta a voz padrão EDGE_VOZ_PTBR antes de cair pro Kokoro — evita
        que uma única configuração inválida force 7-8s de latência em toda sessão.

        Args:
            texto:  Fala do Mestre a sintetizar.
            idioma: Idioma do texto.
            voice:  Voz Edge TTS (ex: "pt-BR-AntonioNeural"). None = padrão da sessão.
            rate:   Taxa de fala por chamada (ex: "-15%"). None = padrão global.
            pitch:  Tom por chamada (ex: "-3Hz"). None = padrão global.

        Returns:
            bytes de áudio (MP3 via Edge TTS ou WAV via Kokoro).
        """
        if self.kokoro_primeiro(voice):
            try:
                return await self._kokoro.sintetizar(texto, idioma)
            except Exception as e_kokoro:
                # Kokoro local falhou (modelo ausente, GPU ocupada): o Edge é a
                # rede — sem nova volta pro Kokoro no fim.
                log.warning("kokoro_falhou_tentando_edge", erro=str(e_kokoro)[:120])
                return await self._edge.sintetizar(
                    texto, idioma, voice_override=voice,
                    rate_override=rate, pitch_override=pitch,
                )
        try:
            return await self._edge.sintetizar(
                texto, idioma,
                voice_override=voice,
                rate_override=rate,
                pitch_override=pitch,
            )
        except Exception as e_custom:
            # Se a falha veio de voz customizada, tenta a voz padrão antes do Kokoro
            if voice and voice != EDGE_VOZ_PTBR:
                log.warning(
                    "Edge TTS voz customizada falhou — tentando voz padrão",
                    voz_falhou=voice,
                    erro=str(e_custom)[:80],
                )
                try:
                    return await self._edge.sintetizar(
                        texto, idioma,
                        voice_override=EDGE_VOZ_PTBR,
                        rate_override=rate,
                        pitch_override=pitch,
                    )
                except Exception as e_default:
                    log.warning(
                        "Edge TTS voz padrão também falhou — ativando Kokoro",
                        erro=str(e_default)[:80],
                    )
            else:
                log.warning(
                    "Edge TTS falhou — ativando Kokoro fallback",
                    erro=str(e_custom),
                    tipo=type(e_custom).__name__,
                )
            return await self._kokoro.sintetizar(texto, idioma)

    async def sintetizar_stream(
        self,
        texto: str,
        idioma: Idioma = Idioma.PTBR,
    ) -> AsyncIterator[bytes]:
        """
        Sintetiza em streaming (Edge TTS apenas — sem fallback para stream).

        Se Edge TTS falhar durante o stream, o erro é propagado para o caller.
        Usar sintetizar() se fallback for necessário.

        Args:
            texto:  Fala do Mestre a sintetizar.
            idioma: Idioma do texto.

        Yields:
            Chunks de bytes de áudio MP3.
        """
        async for chunk in self._edge.sintetizar_stream(texto, idioma):
            yield chunk
