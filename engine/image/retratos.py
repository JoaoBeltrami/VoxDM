"""
Prompt e URL de retrato de personagem/NPC — fonte única do backend.

Por que existe: o retrato era gerado só com o NOME ("portrait of Aldric
    Drevasson"), então o FLUX inventava um rosto genérico que não tinha nada a
    ver com a ficha do módulo (o Aldric magro e cansado virava guerreiro). Aqui
    o prompt nasce dos DADOS (raça, gênero, idade, aparência, classe) num estilo
    travado, e NPCs de módulo podem ter retrato FIXO (manifesto em
    `modules/retratos/<module_id>.json`) — prompt + seed escolhidos à mão e,
    opcionalmente, o arquivo já baixado em `frontend/public/retratos/`.
Dependências: nenhuma externa — funções puras + leitura de JSON local.
Armadilha: o frontend espelha `montar_prompt_retrato` e `url_pollinations` em
    `frontend/lib/retrato.ts` (paridade de seed/prompt = mesmo rosto antes e
    depois do `npc_retrato` chegar). Mudou o estilo ou o sufixo aqui → mude lá,
    e rode `tests/test_retratos.py`, que trava os dois textos.

Exemplo:
    url = url_retrato_npc("aldric-drevasson", "Aldric Drevasson")
    # → "/retratos/os-filhos-de-valdrek/aldric-drevasson.jpg" (se baixado)
    #   ou URL Pollinations com o prompt/seed do manifesto
"""

import hashlib
import json
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import structlog

log = structlog.get_logger()

_RAIZ: Path = Path(__file__).resolve().parents[2]
DIR_MANIFESTOS: Path = _RAIZ / "modules" / "retratos"
DIR_PUBLICO: Path = _RAIZ / "frontend" / "public" / "retratos"

# Estilo travado — TODO retrato do jogo sai da mesma "mão". Retrato de CRPG
# clássico: busto, luz lateral dramática, óleo envelhecido. Mudar isto troca o
# rosto de todo NPC não fixado (mesma seed, prompt diferente = outra imagem).
ESTILO_RETRATO: str = (
    "head and shoulders portrait, classic 1990s CRPG character portrait, "
    "dark fantasy oil painting, painterly brushwork, dramatic side lighting, "
    "muted earthy palette, dark background, detailed face, looking at viewer, "
    "no text, no watermark, no frame"
)

LARGURA_RETRATO: int = 384
ALTURA_RETRATO: int = 512

_BASE_POLLINATIONS: str = "https://image.pollinations.ai/prompt/"

# Raças do SRD + as do módulo, PT → EN. O FLUX entende inglês muito melhor.
RACAS_EN: dict[str, str] = {
    "humano": "human", "humana": "human",
    "anao": "dwarf", "ana": "dwarf",
    "elfo": "elf", "elfa": "elf",
    "meio-elfo": "half-elf", "meio-elfa": "half-elf", "half-elf": "half-elf",
    "meio-orc": "half-orc", "half-orc": "half-orc",
    "halfling": "halfling", "pequenino": "halfling",
    "gnomo": "gnome", "gnoma": "gnome",
    "draconato": "dragonborn", "draconata": "dragonborn",
    "tiferino": "tiefling", "tiferina": "tiefling", "tiefling": "tiefling",
    "goliath": "goliath", "golias": "goliath",
    "orc": "orc",
    "gigante das colinas": "hill giant",
}

# O que torna a raça VISÍVEL. Só o nome ("goliath", "hill giant") o FLUX
# ignora e desenha um humano — visto nos primeiros fixos do Valdrek (20/12).
# Entra logo depois do sujeito, antes da aparência individual.
RACA_VISUAL: dict[str, str] = {
    "dwarf": "short stout dwarf with a broad build",
    "elf": "elf with long pointed ears and fine angular features",
    "half-elf": "half-elf with subtly pointed ears",
    "half-orc": "half-orc with greenish-grey skin and small lower tusks",
    "halfling": "small halfling with a youthful round face",
    "gnome": "tiny gnome with a large nose and bright eyes",
    "dragonborn": "dragonborn, dragon-headed humanoid covered in scales, no hair",
    "tiefling": "tiefling with curved horns and solid-colored eyes",
    "goliath": "goliath, towering giant-kin with grey stone-like skin and dark tribal markings",
    "hill giant": "hill giant, enormous brutish giant with coarse features",
    "orc": "orc with grey-green skin and prominent tusks",
}

CLASSES_EN: dict[str, str] = {
    "barbaro": "barbarian", "bardo": "bard", "bruxo": "warlock",
    "clerigo": "cleric", "druida": "druid", "feiticeiro": "sorcerer",
    "guerreiro": "fighter", "ladino": "rogue", "mago": "wizard",
    "monge": "monk", "paladino": "paladin", "ranger": "ranger",
    "patrulheiro": "ranger",
}


@dataclass(frozen=True)
class RetratoFixo:
    """Retrato escolhido à mão pra um NPC de módulo."""

    npc_id: str
    prompt: str
    seed: int
    arquivo: str | None = None  # relativo a frontend/public/retratos/


def _norm(texto: str) -> str:
    """minúsculas sem acento — chave de lookup das tabelas PT→EN."""
    nfkd = unicodedata.normalize("NFKD", texto.strip().lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def seed_retrato(seed_id: str) -> int:
    """Seed determinística — espelho de `seedRetrato` no frontend."""
    return int(hashlib.sha1(seed_id.encode()).hexdigest()[:8], 16) % 100_000


def faixa_idade(idade: int | None) -> str:
    """Idade em anos → adjetivo que o FLUX respeita."""
    if idade is None:
        return ""
    if idade < 14:
        return "child"
    if idade < 20:
        return "teenage"
    if idade < 32:
        return "young"
    if idade < 50:
        return "middle-aged"
    if idade < 68:
        return "aging"
    return "elderly"


def _genero_en(genero: str | None) -> str:
    g = _norm(genero or "")
    if g in {"male", "masculino", "m", "homem"}:
        return "man"
    if g in {"female", "feminino", "f", "mulher"}:
        return "woman"
    return ""


def montar_prompt_retrato(
    nome: str,
    *,
    raca: str | None = None,
    classe: str | None = None,
    genero: str | None = None,
    idade: int | None = None,
    aparencia_en: str | None = None,
) -> str:
    """Prompt de retrato a partir dos dados — sem dados, cai no nome.

    Ordem importa pro FLUX: QUEM (idade, raça, gênero, classe) antes do COMO
    (aparência), e o estilo travado sempre por último.
    """
    raca_en = RACAS_EN.get(_norm(raca or ""), (raca or "").strip().lower())
    classe_en = CLASSES_EN.get(_norm(classe or ""), (classe or "").strip().lower())
    quem = " ".join(p for p in (faixa_idade(idade), raca_en, _genero_en(genero)) if p)
    if classe_en:
        quem = f"{quem} {classe_en}".strip()
    sujeito = f"fantasy RPG portrait of {nome}"
    if quem:
        sujeito += f", {quem}"
    partes = [sujeito]
    if raca_en in RACA_VISUAL:
        partes.append(RACA_VISUAL[raca_en])
    if aparencia_en:
        partes.append(aparencia_en.strip().rstrip("."))
    partes.append(ESTILO_RETRATO)
    return ", ".join(partes)


def url_pollinations(prompt: str, seed: int) -> str:
    """URL do Pollinations — espelho de `urlPollinations` no frontend."""
    return (
        f"{_BASE_POLLINATIONS}{quote(prompt, safe='')}"
        f"?width={LARGURA_RETRATO}&height={ALTURA_RETRATO}"
        f"&model=flux&nologo=true&seed={seed}"
    )


def _ler_manifesto(caminho: Path) -> dict[str, RetratoFixo]:
    """Um manifesto de módulo → {npc_id: RetratoFixo}. JSON quebrado não derruba o jogo."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        log.warning("retratos_manifesto_invalido", arquivo=caminho.name, erro=str(e))
        return {}
    modulo = str(dados.get("module_id") or caminho.stem)
    saida: dict[str, RetratoFixo] = {}
    for npc_id, entrada in (dados.get("retratos") or {}).items():
        aparencia = str(entrada.get("aparencia_en") or "")
        prompt = montar_prompt_retrato(
            str(entrada.get("nome") or npc_id),
            raca=entrada.get("raca"),
            genero=entrada.get("genero"),
            idade=entrada.get("idade"),
            aparencia_en=aparencia or None,
        )
        seed = int(entrada.get("seed", seed_retrato(npc_id)))
        arquivo_rel = f"{modulo}/{npc_id}.jpg"
        tem_arquivo = (DIR_PUBLICO / arquivo_rel).is_file()
        saida[npc_id] = RetratoFixo(
            npc_id=npc_id,
            prompt=prompt,
            seed=seed,
            arquivo=arquivo_rel if tem_arquivo else None,
        )
    return saida


@lru_cache(maxsize=1)
def retratos_fixos() -> dict[str, RetratoFixo]:
    """Todos os manifestos de `modules/retratos/` num dict só (cache de processo).

    Armadilha: cache — baixou retrato novo com o servidor de pé? Reinicie o
    uvicorn (ou chame `retratos_fixos.cache_clear()`).
    """
    if not DIR_MANIFESTOS.is_dir():
        return {}
    todos: dict[str, RetratoFixo] = {}
    for caminho in sorted(DIR_MANIFESTOS.glob("*.json")):
        todos.update(_ler_manifesto(caminho))
    return todos


def url_de_fixo(fixo: RetratoFixo) -> str:
    """Arquivo local (servido pelo Next em /retratos/...) vence a URL remota."""
    if fixo.arquivo:
        return f"/retratos/{fixo.arquivo}"
    return url_pollinations(fixo.prompt, fixo.seed)


def url_retrato_npc(npc_id: str, nome: str, seed_id: str | None = None) -> str:
    """URL do retrato de um NPC: fixo do módulo quando houver, senão gerado.

    `seed_id` é o id ORIGINAL de criação (NPC renomeado mantém o rosto) — ver
    `engine.npc.identity.retrato_seed`. O fixo é buscado pelo id canônico E
    pelo seed_id, porque o manifesto usa o id do módulo.
    """
    fixos = retratos_fixos()
    fixo = fixos.get(npc_id) or (fixos.get(seed_id) if seed_id else None)
    if fixo is not None:
        return url_de_fixo(fixo)
    return url_pollinations(montar_prompt_retrato(nome), seed_retrato(seed_id or npc_id))


def mapa_retratos_fixos() -> dict[str, str]:
    """{npc_id: url} de todos os fixos — o frontend busca 1× na carga."""
    return {npc_id: url_de_fixo(f) for npc_id, f in retratos_fixos().items()}


# ── Aparência do jogador: PT livre → inglês físico ──────────────────────────
# A descrição da ficha mistura aparência, personalidade e segredo, em PT. O
# FLUX precisa só do CORPO, em inglês — e segredo de personagem não pode virar
# prompt público numa URL. Por isso extração (não tradução literal).
_PROMPT_APARENCIA: str = (
    "You extract ONLY the physical appearance of a fantasy RPG character from a "
    "Portuguese description. Output English, comma-separated visual traits "
    "(hair, eyes, skin, build, scars, clothing, notable items), at most 35 words. "
    "No names, no personality, no backstory, no secrets. "
    "If the text has no physical appearance at all, output exactly: NONE"
)

_cache_aparencia: dict[str, str] = {}

CompletarFn = Callable[[list[dict[str, str]]], Awaitable[str]]


def _limpar_aparencia(bruto: str) -> str:
    """Resposta do LLM → traço visual curto e seguro pra URL."""
    linha = (bruto or "").strip().splitlines()[0] if (bruto or "").strip() else ""
    linha = linha.strip().strip("\"'`").rstrip(".").strip()
    if not linha or linha.upper().startswith("NONE"):
        return ""
    return linha[:300]


async def extrair_aparencia_en(descricao: str, completar: CompletarFn) -> str:
    """Descrição PT da ficha → aparência física em inglês ("" se não houver).

    Cache por hash: a mesma descrição nunca paga o LLM duas vezes no processo.
    """
    texto = (descricao or "").strip()[:600]
    if not texto:
        return ""
    chave = hashlib.sha1(texto.encode()).hexdigest()
    if chave in _cache_aparencia:
        return _cache_aparencia[chave]
    bruto = await completar([
        {"role": "system", "content": _PROMPT_APARENCIA},
        {"role": "user", "content": texto},
    ])
    resultado = _limpar_aparencia(bruto)
    _cache_aparencia[chave] = resultado
    log.info("aparencia_extraida", chars_in=len(texto), chars_out=len(resultado))
    return resultado
