const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface SessaoListaItem {
  session_id: string;
  timestamp: number;
  location_final: string;
  npcs_mencionados: string[];
  resumo_curto: string;
}

export interface PersonagemSalvoItem {
  session_id: string;
  player_name: string;
  player_class: string;
  player_level: number;
  hp_atual: number;
  hp_max: number;
  ultima_sessao: number;
}

export interface SessaoInfo {
  session_id: string;
  location_id: string;
  location_nome: string;
  npcs_presentes: string[];
  iteracoes: number;
  criada_em: number;
  // Preenchido quando session_anterior_id foi fornecido e personagem_config existe.
  // Frontend usa para pular o CharacterForm ao carregar uma sessão anterior.
  personagem_restaurado?: PersonagemConfig | null;
}

export interface SpellSlot {
  current: number;
  max: number;
}

/** Incremento de Atributo devido ao jogador (SRD 5.1). Vem da engine e persiste
 *  no SQLite — sobrevive a fechar o browser antes de escolher. */
export interface AsiPendente {
  tipo: string;
  titulo: string;
  descricao: string;
  pontos: number;
  teto: number;
  nivel: number;
}

/** A conta de um teste resolvido pela engine. O jogador via só o `[Rolagem:
 *  d20 = 14]` que ele mesmo mandou — a soma ia direto pro LLM. */
export interface CheckResolvido {
  pericia: string;
  d20: number;
  bonus: number;
  detalhe: string;
  total: number;
  critico: boolean;
  falha_critica: boolean;
  /** CHECK-SEM-DC-1: o alvo contra o qual o total é comparado. Opcional porque
   *  sessão antiga (payload gravado antes de 01/08) não tem o campo. */
  cd?: number;
  sucesso?: boolean;
  margem?: number;
}

export interface EventoVital {
  tipo: "dano" | "cura";
  valor: number;
  motivo: string;
  hp: number;
  hp_max: number;
}

/** DANO-INIMIGO-INVISIVEL-1: o golpe do jogador do OUTRO lado do combate.
 *  A engine já calculava o dano; o número morria no log do servidor porque o
 *  Mestre é PROIBIDO de citar número. Espelho do EventoVital. */
export interface GolpeInimigo {
  alvo: string;
  nome: string;
  dano: number;
  estado: string;
  hp: number;
  hp_max: number;
  morreu: boolean;
}

/** ROLAGEM-INIMIGO-INVISIVEL-1 (playtest 10/08): *"eu preciso só confiar no que
 * o mestre diz, ele não tá rolando visível"*. A conta INTEIRA viaja — só o
 * resultado continuaria sendo palavra do Mestre. */
/** Item do inventário como a engine o conhece — a ficha usa isto pra mostrar
 * quantidade e oferecer o botão de equipar. `inventory` (só nomes) continua
 * sendo o contrato de checagem de posse. */
export interface ItemInventario {
  id: string;
  nome: string;
  tipo: "arma" | "armadura" | "consumivel" | "misc";
  quantidade: number;
  equipado: boolean;
}

export interface AtaqueInimigo {
  id: string;
  nome: string;
  d20: number;
  atk_bonus: number;
  total: number;
  ca_alvo: number;
  acertou: boolean;
  critico: boolean;
  dano: number;
}

export interface MensagemWS {
  tipo: "token" | "fim" | "erro" | "audio_chunk" | "recap" | "lampejo" | "dado_rolado" | "scene_image" | "level_up" | "cascade" | "ficha_criada" | "npc_retrato" | "relacao";
  conteudo?: string;
  // Autoridade social (02/07): toast de mudança de relação decidida pela engine.
  relacao?: { npc_id: string; nome: string; direcao: "down" | "up"; motivo: string };
  conteudo_b64?: string;
  sequencia?: number;
  narrativo?: boolean;  // CRIT-2: false em chunks de thinking audio (não calibra karaokê)
  /** `fim` que só reenvia estado (reconexão, save restaurado) — não é turno, não gera diff. */
  sincronizacao?: boolean;
  latencia_ms?: number;
  chunks_lore?: string[];
  chunks_regras?: string[];
  relacoes_grafo?: Record<string, unknown>[];
  iteracao?: number;
  quest_stages?: Record<string, string>;
  active_quest_hooks?: string[];
  inventory?: string[];
  conditions?: string[];
  location_nome?: string;
  time_of_day?: string;
  npcs_trust?: Record<string, number>;
  // CANON-MORTOS (12/07): presentes marcados como mortos — retrato em grayscale
  npcs_mortos?: string[];
  // Mecânicas RPG
  spell_slots?: Record<string, SpellSlot>;
  hit_dice_current?: number;
  // HP do jogador — enviado no "fim" para manter CharacterSheet em sync com backend
  player_hp?: number;
  player_hp_max?: number;
  gold?: number;
  xp?: number;
  inspiration?: boolean;
  death_saves_successes?: number;
  death_saves_failures?: number;
  death_saves_stable?: boolean;
  // Estado de combate
  em_combate?: boolean;
  /** CHECK-JOGADOR-ZERO: perícia que o JOGADOR pediu; a engine detectou no texto dele.
   *  Preferir a este campo em vez do regex sobre a prosa do Mestre. */
  check_pedido?: string;
  /** DANO-SEM-CAUSA-1: por que o HP mudou. O motivo do `[DANO]` era descartado
   *  junto com o marcador e o jogador só via o número cair. */
  eventos_vitais?: EventoVital[];
  /** DANO-INIMIGO-INVISIVEL-1: "dano no inimigo nunca é mostrado ou contado"
   *  (playtest 07/08). Só vem no payload `fim` de turno — nunca no snapshot,
   *  que alimenta também abertura e reconexão. */
  golpes_inimigos?: GolpeInimigo[];
  ataques_inimigos?: AtaqueInimigo[];
  inventario_detalhado?: ItemInventario[];
  asi_pendente?: AsiPendente[];
  check_resolvido?: CheckResolvido | Record<string, never>;
  inimigos_combate?: Record<string, { nome: string; estado: string; hp_rel?: string }>;
  rodada_combate?: number;
  // Campo de consistência de rodada — permite detectar initiative drift no frontend.
  rodada_esperada?: number;
  // Consequências narrativas recentes — para "você lembra que..."
  log_consequencias?: string[];
  // Barra de iniciativa — vazia fora de combate
  iniciativa_ordem?: TokenIniciativa[];
  // Quests que avançaram neste turno — notificação ao jogador
  quest_avancos?: { quest_id: string; stage_id: string; recompensas?: string[] }[];
  // DM Feat 1: Fios Soltos — threads narrativas abertas (máx 5)
  fios_soltos?: string[];
  // Session Zero (P3): ficha criada por conversa — tipo="ficha_criada"
  ficha?: Partial<PersonagemConfig> & { player_hp?: number; player_hp_max?: number };
  // Pilar Perigo (10/06): cicatrizes permanentes do personagem
  cicatrizes?: string[];
  // Mundo Vivo (10/06): relógios de ameaça — id → {nome, atual, max}
  relogios?: Record<string, { nome: string; atual: number; max: number }>;
  // Imersão P4: crônica da sessão (timeline) + retrato de NPC (tipo="npc_retrato")
  cronica?: string[];
  /** Diretor de Arco (20/07): fase da campanha + final disparado + progresso da espinha. */
  arco?: {
    fase: "normal" | "climax" | "epilogo" | "concluida";
    ending_id: string;
    ending_nome: string;
    espinha: { id: string; nome: string; filled: number; segmentos: number } | null;
  };
  npc_id?: string;
  // PLAY5-QUEST: missões improvisadas pelo Mestre (fora do catálogo do módulo)
  quests_improvisadas?: { id: string; titulo: string; objetivo: string; status: string }[];
  // Feature 3: Consequências visíveis — efeitos duradouros no mundo (máx 5)
  consequencias?: string[];
  // Class features — sincronizadas no "fim" para atualizar chips na ficha
  class_features?: Record<string, {
    nome: string;
    disponivel: boolean;
    usos_max: number;
    usos_atual: number;
    restaura?: string;
  }>;
  // Dado rolado pelo mestre (Fase 5.7) — enviado em tipo="dado_rolado"
  dado_tipo?: string;      // "d4", "d6", "d8", "d10", "d12", "d20", "d100"
  dado_resultado?: number; // valor do dado (1-max)
  // Nível de tensão narrativa (0–10) — usado pelo frontend para ajustar trilha ambiente
  pacing_nivel?: number;
  // Feature combate tático — posições de inimigos em pés (chips de distância).
  posicoes_combate?: Record<string, { distancia_ft: number; cobertura: boolean }>;
  movimento_restante_ft?: number;
  movimento_total_ft?: number;
  // Feature economia — true quando jogador em mercado/loja.
  em_mercado?: boolean;
  // Feature companions/party — aliados ativos.
  companions?: Record<string, {
    nome: string;
    tipo: string;
    hp: number;
    hp_max: number;
    ca: number;
    atq: string;
    dano: string;
  }>;
  // Feature progressão — enviado em tipo="level_up" com o resumo do level up.
  level_up?: {
    nivel_antigo: number;
    nivel_novo: number;
    hp_ganho: number;
    hp_max_novo: number;
    slots_novos: string[];
    features_novas: string[];
  };
}

/** Token na barra de iniciativa — espelha api/models/schemas.TokenIniciativaPayload. */
export interface TokenIniciativa {
  id: string;
  nome: string;
  tipo: "jogador" | "inimigo";
  iniciativa: number;
  turno_atual: boolean;
  morto: boolean;
  hp_atual: number;
  hp_max: number;
}

export interface PersonagemConfig {
  player_name?: string;
  player_race?: string;
  player_class?: string;
  player_background?: string;
  // Descrição livre do personagem (até 600 chars) — molda a abertura narrativa.
  // Opcional: quando vazio, mestre improvisa só com nome/raça/classe.
  player_description?: string;
  /** Retrato (20/12): gênero e idade declarados na ficha. */
  player_gender?: "" | "masculino" | "feminino" | "outro";
  player_age?: number;
  /** Aparência FÍSICA em inglês, extraída da descrição (POST /retratos/aparencia). */
  player_appearance_en?: string;
  player_level?: number;
  player_hp?: number;
  player_hp_max?: number;
  location_id?: string;
  location_nome?: string;
  session_anterior_id?: string;
  tts_voice?: string;
  // Perfil de personalidade do Mestre — overlay aplicado sobre master_system.md
  dm_profile?: "rigoroso" | "equilibrado" | "tranquilo" | "rule_of_cool" | "sombrio";
  // D&D 5e ability scores
  str_score?: number;
  dex_score?: number;
  con_score?: number;
  int_score?: number;
  wis_score?: number;
  cha_score?: number;
  skill_profs?: string[];
  save_profs?: string[];
  // Subclasse D&D 5e escolhida no CharacterForm
  player_subclass?: string;
  /** Alinhamento declarado na criação — vira a posição INICIAL dos eixos
   *  morais. O declarado é quem você diz que é; os atos dizem quem você é. */
  player_alignment?: string;
  // Magias selecionadas na criação — lista de nomes PT-BR (truques + magias)
  player_spells?: string[];
  /** P18 frente A: itens escolhidos nas opções do SRD, já resolvidos. */
  player_equipamento?: string[];
  // Visibilidade das rolagens do mestre (Fase 5.7)
  roll_visibility?: "open" | "result_only" | "narrated";
  // Pilar Perigo (10/06): política de morte — narrativo (default) ou mortal
  death_policy?: "narrativo" | "mortal";
  // Ritual de mesa (10/06): mestre propõe fecho de episódio pós-clímax
  modo_episodio?: boolean;
  // Session Zero (P3): abre a sessão como entrevista de criação por voz
  session_zero?: boolean;
}

export async function criarSessao(
  personagem?: PersonagemConfig,
): Promise<SessaoInfo> {
  // session_id é gerado pelo servidor (UUID v4) — o cliente não envia nem recebe input do user.
  const body: Record<string, unknown> = { ...personagem };
  const resp = await fetch(`${API_BASE}/session/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) throw new Error(await resp.text());
  return resp.json();
}

export interface IdentidadeUsuario {
  email: string;
  is_admin: boolean;
}

export async function obterIdentidade(): Promise<IdentidadeUsuario | null> {
  try {
    const resp = await fetch(`${API_BASE}/session/me`);
    if (!resp.ok) return null;
    return resp.json();
  } catch {
    return null;
  }
}

export async function encerrarSessao(session_id: string): Promise<void> {
  await fetch(`${API_BASE}/session/${session_id}`, { method: "DELETE" });
}

/** Salva estado atual sem encerrar a sessão (SQLite apenas, sem Qdrant).
 *  Usado para auto-save periódico e no beforeunload.
 *  keepalive=true permite que o fetch complete mesmo após navegação/fechamento. */
export async function checkpointSessao(
  session_id: string,
  keepalive = false,
): Promise<void> {
  try {
    await fetch(`${API_BASE}/session/${session_id}/checkpoint`, {
      method: "POST",
      keepalive,
    });
  } catch {
    // Falha silenciosa — checkpoint é best-effort; o jogo continua
  }
}

// A6 boot UX (12/07): estado de warmup da API pro menu não deixar o jogador
// clicar num app que ainda não responde. null = API inalcançável.
export interface HealthStatus {
  warmup_pronto: boolean;
}

export async function obterHealth(): Promise<HealthStatus | null> {
  try {
    const resp = await fetch(`${API_BASE}/health`, { cache: "no-store" });
    if (!resp.ok) return null;
    return resp.json();
  } catch {
    return null;
  }
}

export async function listarSessoes(): Promise<SessaoListaItem[]> {
  const resp = await fetch(`${API_BASE}/session/list`);
  if (!resp.ok) return [];
  return resp.json();
}

export async function listarPersonagensSalvos(): Promise<PersonagemSalvoItem[]> {
  try {
    const resp = await fetch(`${API_BASE}/session/saved-characters`);
    if (!resp.ok) return [];
    return resp.json();
  } catch {
    return [];
  }
}

export async function transcrever(session_id: string, audioBlob: Blob): Promise<string> {
  const form = new FormData();
  form.append("audio", audioBlob, "audio.webm");
  const resp = await fetch(`${API_BASE}/session/${session_id}/transcribe`, {
    method: "POST",
    body: form,
  });
  if (!resp.ok) throw new Error(await resp.text());
  const data = await resp.json();
  return data.texto as string;
}

export function wsUrl(session_id: string): string {
  return `${API_BASE.replace("http", "ws")}/ws/game/${session_id}`;
}

// ── LLM backend toggle ─────────────────────────────────────────────────────
// "auto" deixa a cascata default rolar. Os outros valores põem aquele provider
// como primeiro da cascata; se ele falhar com erro recuperável, a cascata
// continua normalmente (não trava em "USE APENAS X").
/** SLOT-MENTE-1 (01/08): `groq-leve` substituiu `groq-8b` — o slot rodava
 *  gpt-oss-20b, não um 8B. Nome de PAPEL não envelhece na próxima troca de
 *  modelo. Os valores legados seguem aceitos pelo backend porque estão
 *  gravados no localStorage de quem já usou o menu Opções.
 *
 *  Segunda parcela (17/08): `groq-principal` substituiu `groq-70b` pelo mesmo
 *  motivo — o Groq desligou o llama-3.3-70b e o slot passou a rodar
 *  gpt-oss-120b. "groq-70b" continua na lista como legado, não é oferecido. */
export type LlmBackend =
  | "auto" | "groq-principal" | "groq-120b" | "groq-leve" | "gemini" | "ollama"
  | "groq" | "groq-8b" | "groq-70b";   // legado — aceito, não oferecido

export async function trocarLlmBackend(session_id: string, backend: LlmBackend): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE}/session/${session_id}/llm-backend`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ backend }),
    });
    return resp.ok;
  } catch {
    return false;
  }
}

/** URL da amostra de voz — o jogador escolhe de ouvido, dentro do jogo (21/07).
 *  Backend só aceita vozes da allowlist (api/routes/health.py). */
export function urlAmostraVoz(voice: string): string {
  return `${API_BASE}/voice/preview?voice=${encodeURIComponent(voice)}`;
}


/** P18 frente A — as escolhas de equipamento do SRD para a classe.
 *
 * `rotulo` é a MESMA frase que a criação por voz vai ler em voz alta: a ficha e
 * o Mestre falam do mesmo dado de propósito. `categoria` preenchida significa
 * que a opção NÃO fecha sozinha ("uma arma marcial") — a ficha abre um campo. */
export interface OpcaoEquipamento {
  rotulo: string;
  itens: { nome: string; quantidade: number }[];
  categoria: string;
}

export interface EscolhaEquipamento {
  escolher: number;
  opcoes: OpcaoEquipamento[];
}

export interface EquipamentoDaClasse {
  classe: string;
  fixos: string[];
  escolhas: EscolhaEquipamento[];
}

/** Uma arma que a ficha pode OFERECER quando a escolha do SRD é aberta
 *  ("uma arma marcial"). `nome` já vem em PT-BR capitalizado — é a mesma forma
 *  que o caminho de VOZ produz, e os dois precisam bater porque o inventário é
 *  comparado por nome. */
export interface ArmaOpcao {
  id: string;
  nome: string;
  categoria: "simples" | "marcial";
  dado: string;
  atributo: string;
  distancia: boolean;
}

export async function listarArmas(): Promise<ArmaOpcao[]> {
  try {
    const r = await fetch(`${API_BASE}/session/armas`);
    if (!r.ok) return [];
    return (await r.json()) as ArmaOpcao[];
  } catch {
    // Mesma postura do equipamento: sem a lista, a ficha cai no campo de texto
    // livre em vez de impedir a criação do personagem.
    return [];
  }
}

export async function obterEquipamentoInicial(
  classe: string,
): Promise<EquipamentoDaClasse | null> {
  if (!classe) return null;
  try {
    const r = await fetch(
      `${API_BASE}/session/equipamento-inicial/${encodeURIComponent(classe)}`,
    );
    if (!r.ok) return null;
    return (await r.json()) as EquipamentoDaClasse;
  } catch {
    // Falha silenciosa: sem equipamento a criação segue igual a antes. Perder a
    // escolha é ruim; impedir o jogador de criar personagem é pior.
    return null;
  }
}


// ── Campanhas e saves (continuidade solo) ─────────────────────────────────
// Espelha api/routes/campanha.py. "Não é seu" volta 404 igual a "não existe":
// a UI trata os dois como "não encontrado" e nunca sugere que o id é real.

export type PapelCampanha = "gm" | "player";

export interface Campanha {
  id: string;
  owner_email: string;
  nome: string;
  criada_em: number;
  atualizada_em: number;
  schema_version: number;
  papel: PapelCampanha | "";
}

export interface SaveInfo {
  id: string;
  campanha_id: string;
  rotulo: string;
  criado_em: number;
  schema_version: number;
  manifest: {
    arquivo: string;
    sha256: string;
    bytes: number;
    personagens: { nome: string; classe: string; nivel: number }[];
  };
}

export interface MembroCampanha {
  email: string;
  papel: PapelCampanha;
}

export interface LinhaAuditoria {
  em: number;
  email: string;
  acao: string;
  save_id: string;
  motivo: string;
}

/** Metadado de campanha alheia — o que o admin da instância enxerga. */
export interface CampanhaMetadado {
  id: string;
  owner_email: string;
  nome: string;
  criada_em: number;
  atualizada_em: number;
  /** 0 = ativa; > 0 = timestamp do arquivamento. */
  arquivada_em: number;
  saves: number;
  bytes: number;
  personagens: string[];
  saves_lista: { id: string; rotulo: string; criado_em: number; bytes: number }[];
}

async function _json<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detalhe = `${resp.status}`;
    try {
      const corpo = await resp.json();
      if (typeof corpo?.detail === "string") detalhe = corpo.detail;
      else if (Array.isArray(corpo?.detail)) detalhe = corpo.detail.map((d: { msg?: string }) => d.msg).join("; ");
    } catch {
      // corpo não-JSON: fica o status
    }
    throw new Error(detalhe);
  }
  return resp.json() as Promise<T>;
}

function _post(url: string, body: unknown): Promise<Response> {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function listarCampanhas(): Promise<Campanha[]> {
  return _json(await fetch(`${API_BASE}/campanhas`, { cache: "no-store" }));
}

export async function criarCampanha(nome: string): Promise<Campanha> {
  return _json(await _post(`${API_BASE}/campanhas`, { nome }));
}

export async function listarSavesCampanha(campanhaId: string): Promise<SaveInfo[]> {
  return _json(await fetch(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/saves`, { cache: "no-store" }));
}

export async function salvarNaCampanha(campanhaId: string, sessionId: string, rotulo: string): Promise<SaveInfo> {
  return _json(await _post(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/saves`, {
    session_id: sessionId,
    rotulo,
  }));
}

export async function restaurarSave(
  campanhaId: string,
  saveId: string,
  sessionId: string,
): Promise<{ ok: boolean; player_name: string; estado_enviado: boolean; personagem: PersonagemConfig }> {
  return _json(await _post(
    `${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/saves/${encodeURIComponent(saveId)}/restaurar`,
    { session_id: sessionId },
  ));
}

/** Só o GM. A campanha some das listas; nada é apagado no servidor. */
export async function arquivarCampanha(campanhaId: string): Promise<void> {
  await _json(await _post(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/arquivar`, {}));
}

/** O "carregar" do menu: sessão NOVA criada direto do save. Devolve o mesmo
 *  SessaoInfo do /session/start, já com `personagem_restaurado`. */
export async function iniciarDeSave(campanhaId: string, saveId: string): Promise<SessaoInfo> {
  return _json(await _post(
    `${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/saves/${encodeURIComponent(saveId)}/iniciar`,
    {},
  ));
}

export async function removerMembro(campanhaId: string, email: string): Promise<void> {
  await _json(await fetch(
    `${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/membros/${encodeURIComponent(email)}`,
    { method: "DELETE" },
  ));
}

export async function listarArquivadas(): Promise<Campanha[]> {
  return _json(await fetch(`${API_BASE}/campanhas/arquivadas/lista`, { cache: "no-store" }));
}

export async function desarquivarCampanha(campanhaId: string): Promise<void> {
  await _json(await _post(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/desarquivar`, {}));
}

export async function listarMembros(campanhaId: string): Promise<MembroCampanha[]> {
  return _json(await fetch(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/membros`, { cache: "no-store" }));
}

export async function adicionarMembro(campanhaId: string, email: string, papel: PapelCampanha): Promise<MembroCampanha> {
  return _json(await _post(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/membros`, { email, papel }));
}

export async function auditoriaCampanha(campanhaId: string): Promise<LinhaAuditoria[]> {
  return _json(await fetch(`${API_BASE}/campanhas/${encodeURIComponent(campanhaId)}/auditoria`, { cache: "no-store" }));
}

export async function adminListarCampanhas(): Promise<CampanhaMetadado[]> {
  return _json(await fetch(`${API_BASE}/admin/campanhas`, { cache: "no-store" }));
}

/** Quebra-vidro: lê o CONTEÚDO de um save alheio. O backend grava a auditoria
 *  com o motivo ANTES de devolver — não existe versão silenciosa disto. */
export async function adminQuebraVidro(saveId: string, motivo: string): Promise<Record<string, unknown>> {
  return _json(await _post(`${API_BASE}/admin/saves/${encodeURIComponent(saveId)}/quebra-vidro`, { motivo }));
}

/** Retratos FIXOS de NPC de módulo — {npc_id: url}. Falha = {} (o jogo segue
 *  com o retrato gerado; não vale derrubar a carga por isso). */
/** Descrição PT da ficha → aparência física em inglês pro retrato. Falha = "". */
export async function extrairAparencia(descricao: string): Promise<string> {
  try {
    const resp = await fetch(`${API_BASE}/retratos/aparencia`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ descricao }),
    });
    if (!resp.ok) return "";
    const dados = (await resp.json()) as { aparencia_en?: string };
    return dados.aparencia_en ?? "";
  } catch {
    return "";
  }
}

/** Retrato do Pollinations passa SEMPRE pelo cache do backend (cota de
 *  1 imagem/45s — ver engine/image/retrato_cache.py). Outras URLs (arquivo
 *  fixo em /retratos/..., src explícito de outro lugar) passam direto.
 *  `tentativa` muda a URL pro navegador não reaproveitar o 503 anterior. */
export function urlRetratoViaCache(url: string, tentativa = 0): string {
  if (!url.startsWith("https://image.pollinations.ai/prompt/")) return url;
  const t = tentativa > 0 ? `&t=${tentativa}` : "";
  return `${API_BASE}/retratos/img?u=${encodeURIComponent(url)}${t}`;
}

export async function buscarRetratosFixos(): Promise<Record<string, string>> {
  try {
    const resp = await fetch(`${API_BASE}/retratos/fixos`);
    if (!resp.ok) return {};
    return (await resp.json()) as Record<string, string>;
  } catch {
    return {};
  }
}
