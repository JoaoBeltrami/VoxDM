"use client";

/**
 * FichaViva — o trilho de personagem SEMPRE à vista (redesign 21/06; v2 20/12).
 *
 * Por que existe: a CharacterSheet virou um popover flutuante com ~18 acordeões
 *   fechados + emoji — escondido e morto. Esta é a "janela viva" do estado
 *   autoritativo da engine: identidade, vida, atributos e slots num olhar.
 *   v2 (20/12, referência do reel do Old Greg's Tavern): o retrato vira o
 *   HERÓI do painel (largura toda, nome sobre o quadro, como a tela de party
 *   do BG), as barras empilham (vida → magia → XP) e as perícias aparecem
 *   agrupadas por atributo, com o modificador já somado e colorido — a
 *   resposta pra "quanto eu tenho em Furtividade?" sem abrir nada.
 *   O gerenciamento pesado (inventário, ouro, descanso, dados) segue na
 *   CharacterSheet — aqui é só o essencial que respira.
 * Dependências: HpBar/Portrait de @/components/ui; tipos de @/lib/api.
 * Armadilha: presentational puro — não guarda estado de jogo. Recebe tudo por
 *   prop pra espelhar a engine sem divergir (engine-first). O modificador de
 *   perícia aqui é EXIBIÇÃO (atributo + prof); quem decide o check é a engine.
 *
 * Exemplo:
 *   <FichaViva personagem={personagem} hpAtual={20} spellSlots={slots} xp={450} />
 */

import type { PersonagemConfig, SpellSlot } from "@/lib/api";
import { Portrait } from "@/components/ui";

interface Props {
  personagem: PersonagemConfig;
  /** HP atual autoritativo (fallback: personagem.player_hp). */
  hpAtual?: number;
  /** Espaços de magia por nível — só exibe se houver. */
  spellSlots?: Record<number, SpellSlot>;
  /** Condições ativas — chips discretos. */
  conditions?: string[];
  /** Cicatrizes permanentes (cicatriz é IDENTIDADE — mora junto do retrato). */
  cicatrizes?: string[];
  /** Flash de HP pra sincronizar com o dano/cura da narração. */
  hpFlash?: "dano" | "cura" | null;
  /** XP total acumulado — barra até o próximo nível. Ausente = sem barra. */
  xp?: number;
}

type ChaveScore = "str_score" | "dex_score" | "con_score" | "int_score" | "wis_score" | "cha_score";

const SCORES: { key: ChaveScore; abrev: string; nome: string }[] = [
  { key: "str_score", abrev: "FOR", nome: "Força" },
  { key: "dex_score", abrev: "DES", nome: "Destreza" },
  { key: "con_score", abrev: "CON", nome: "Constituição" },
  { key: "int_score", abrev: "INT", nome: "Inteligência" },
  { key: "wis_score", abrev: "SAB", nome: "Sabedoria" },
  { key: "cha_score", abrev: "CAR", nome: "Carisma" },
];

// As 18 perícias do SRD em PT-BR, agrupadas pelo atributo que as governa.
// NOMES IGUAIS aos de `_PERICIA_ATRIBUTO` (engine/state/character.py) — é por
// eles que a proficiência casa com `skill_profs`.
const PERICIAS: Record<ChaveScore, string[]> = {
  str_score: ["Atletismo"],
  dex_score: ["Acrobacia", "Furtividade", "Prestidigitação"],
  con_score: [],
  int_score: ["Arcanismo", "História", "Investigação", "Natureza", "Religião"],
  wis_score: ["Intuição", "Medicina", "Percepção", "Sobrevivência", "Adestrar Animais"],
  cha_score: ["Atuação", "Enganação", "Intimidação", "Persuasão"],
};

// Atributo-chave por classe — ganha o realce no trilho.
const CHAVE_POR_CLASSE: Record<string, ChaveScore> = {
  "Bárbaro": "str_score", "Guerreiro": "str_score", "Paladino": "str_score",
  "Monge": "dex_score", "Ladino": "dex_score", "Ranger": "dex_score",
  "Mago": "int_score",
  "Clérigo": "wis_score", "Druida": "wis_score",
  "Bardo": "cha_score", "Feiticeiro": "cha_score", "Bruxo": "cha_score",
};

// Tabela SRD de XP acumulado por nível (índice = nível).
const XP_POR_NIVEL = [0, 0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
  85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000];

function modNum(score: number): number {
  return Math.floor((score - 10) / 2);
}

function fmt(n: number): string {
  return n >= 0 ? `+${n}` : `−${Math.abs(n)}`;
}

function norm(s: string): string {
  return s.trim().toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
}

function corMod(n: number): string {
  return n > 0 ? "text-emerald-400" : n < 0 ? "text-red-400" : "text-vox-text-muted";
}

/** Barra fina no estilo do reel: rótulo à esquerda, valor à direita. */
function Barra({ rotulo, atual, max, cor }: { rotulo: string; atual: number; max: number; cor: string }) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (atual / max) * 100)) : 0;
  return (
    <div className="flex items-center gap-2">
      <span className="w-12 font-display text-[9px] uppercase tracking-[0.18em] text-vox-text-muted">{rotulo}</span>
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-black/50 ring-1 ring-white/5">
        <div className={`h-full rounded-full transition-[width] duration-500 ${cor}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-12 text-right text-[10px] tabular-nums text-vox-text-secondary">
        {atual}/{max}
      </span>
    </div>
  );
}
export function FichaViva({ personagem, hpAtual, spellSlots, conditions = [], cicatrizes = [], hpFlash = null, xp }: Props) {
  const {
    player_name, player_race, player_class, player_subclass, player_level = 3,
    player_hp, player_hp_max, skill_profs = [],
    player_gender, player_age, player_appearance_en,
    str_score = 10, dex_score = 10, con_score = 10,
    int_score = 10, wis_score = 10, cha_score = 10,
  } = personagem;

  const temPersonagem = !!(player_name || player_race || player_class);
  if (!temPersonagem) return null;

  const scoreMap: Record<ChaveScore, number> = {
    str_score, dex_score, con_score, int_score, wis_score, cha_score,
  };
  const hp = hpAtual ?? player_hp ?? player_hp_max ?? 0;
  const hpMax = player_hp_max ?? 0;
  const ca = 10 + modNum(dex_score);
  const profBon = Math.floor((player_level - 1) / 4) + 2;
  const chave = CHAVE_POR_CLASSE[player_class ?? ""];
  const profs = new Set(skill_profs.map(norm));
  const morto = hpMax > 0 && hp <= 0;

  const niveisSlot = spellSlots
    ? Object.keys(spellSlots).map(Number).sort((a, b) => a - b).filter((n) => spellSlots[n]?.max > 0)
    : [];
  const slotsAtuais = niveisSlot.reduce((s, n) => s + (spellSlots![n]?.current ?? 0), 0);
  const slotsMax = niveisSlot.reduce((s, n) => s + (spellSlots![n]?.max ?? 0), 0);

  const xpBase = XP_POR_NIVEL[player_level] ?? 0;
  const xpProx = XP_POR_NIVEL[player_level + 1];

  const classeLinha = [player_class, player_subclass].filter(Boolean).join(" · ");

  return (
    <div className="flex flex-col gap-3 font-sans">
      {/* Retrato herói — nome sobre o quadro, como a tela de party do BG */}
      <div className="relative mx-auto w-full max-w-[260px]">
        <Portrait
          id={player_name || "aventureiro"}
          name={player_name || "?"}
          dados={{
            raca: player_race, classe: player_class, genero: player_gender,
            idade: player_age, aparenciaEn: player_appearance_en,
          }}
          size="hero"
          dead={morto}
          className="max-h-[300px]"
        />
        <div className="pointer-events-none absolute inset-x-[2px] bottom-[2px] rounded-b-[3px] bg-gradient-to-t from-black/95 via-black/70 to-transparent px-3 pb-2.5 pt-10">
          <h2 className="font-display text-lg leading-tight text-vox-gold-bright drop-shadow-[0_1px_4px_rgba(0,0,0,0.9)]">
            {player_name || "Sem nome"}
          </h2>
          <p className="mt-0.5 text-[11px] text-vox-text-secondary">
            {[player_race, classeLinha].filter(Boolean).join(" · ")}
          </p>
        </div>
        <span className="absolute right-2 top-2 rounded border border-vox-gold/50 bg-black/70 px-1.5 py-0.5 font-display text-[10px] tracking-wider text-vox-gold">
          NV {player_level}
        </span>
      </div>

      {/* Barras empilhadas: vida → magia → XP */}
      <div
        className={`flex flex-col gap-1.5 rounded-lg p-2 transition-all duration-300 ${
          hpFlash === "dano" ? "bg-red-900/25 ring-1 ring-red-600/50"
          : hpFlash === "cura" ? "bg-emerald-900/20 ring-1 ring-emerald-600/40"
          : "bg-black/25"
        }`}
      >
        <Barra rotulo="vida" atual={hp} max={hpMax} cor="bg-gradient-to-r from-red-700 to-red-500" />
        {slotsMax > 0 && (
          <Barra rotulo="magia" atual={slotsAtuais} max={slotsMax} cor="bg-gradient-to-r from-violet-700 to-violet-400" />
        )}
        {typeof xp === "number" && xpProx !== undefined && (
          <Barra
            rotulo="xp"
            atual={Math.max(0, xp - xpBase)}
            max={xpProx - xpBase}
            cor="bg-gradient-to-r from-emerald-700 to-emerald-400"
          />
        )}
      </div>

      {/* CA · Prof · Iniciativa */}
      <div className="grid grid-cols-3 gap-1.5 text-center">
        {[
          { r: "CA", v: String(ca) },
          { r: "Prof", v: fmt(profBon) },
          { r: "Inic", v: fmt(modNum(dex_score)) },
        ].map(({ r, v }) => (
          <div key={r} className="rounded-md border border-vox-border-subtle bg-vox-bg-elevated py-1">
            <div className="font-display text-[9px] uppercase tracking-[0.2em] text-vox-text-muted">{r}</div>
            <div className="text-sm tabular-nums text-vox-text-primary">{v}</div>
          </div>
        ))}
      </div>

      <div className="divider-ornate" aria-hidden>
        <span className="text-[8px]">◆</span>
      </div>

      {/* Atributos → perícias, agrupados (o "Adventurer / Brute" do reel) */}
      <div className="flex flex-col gap-2">
        {SCORES.map(({ key, abrev, nome }) => {
          const score = scoreMap[key];
          const m = modNum(score);
          const ehChave = key === chave;
          return (
            <div key={key}>
              <div
                className={`flex items-center justify-between rounded px-1.5 py-0.5 ${
                  ehChave ? "bg-vox-gold/10 ring-1 ring-vox-gold/30" : ""
                }`}
              >
                <span className={`font-display text-[10px] uppercase tracking-[0.22em] ${ehChave ? "text-vox-gold" : "text-vox-text-secondary"}`}>
                  {abrev} <span className="normal-case tracking-normal text-vox-text-muted">· {nome}</span>
                </span>
                <span className="flex items-baseline gap-1.5">
                  <span className="text-[10px] tabular-nums text-vox-text-muted">{score}</span>
                  <span className={`text-xs font-semibold tabular-nums ${corMod(m)}`}>{fmt(m)}</span>
                </span>
              </div>
              {PERICIAS[key].length > 0 && (
                <ul className="mt-0.5 space-y-px pl-2">
                  {PERICIAS[key].map((p) => {
                    const prof = profs.has(norm(p));
                    const total = m + (prof ? profBon : 0);
                    return (
                      <li key={p} className="flex items-center gap-2 text-[11px] leading-5">
                        <span className={`w-7 text-right font-semibold tabular-nums ${corMod(total)}`}>{fmt(total)}</span>
                        <span className={prof ? "text-vox-text-primary" : "text-vox-text-muted"}>{p}</span>
                        {prof && (
                          <span className="ml-auto text-[8px] text-vox-gold" title="proficiente">◆</span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          );
        })}
      </div>

      {/* Espaços de magia por nível — detalhe da barra "magia" */}
      {niveisSlot.length > 0 && (
        <div className="flex flex-col gap-1">
          {niveisSlot.map((nivel) => {
            const slot = spellSlots![nivel];
            return (
              <div key={nivel} className="flex items-center gap-2">
                <span className="w-9 text-[10px] text-vox-text-muted">Nv {nivel}</span>
                <div className="flex gap-1">
                  {Array.from({ length: slot.max }).map((_, i) => (
                    <span
                      key={i}
                      className={`h-2.5 w-2.5 rotate-45 ${
                        i < slot.current ? "bg-vox-accent-glow" : "border border-vox-border-strong bg-transparent"
                      }`}
                    />
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Condições ativas */}
      {conditions.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {conditions.map((c) => (
            <span
              key={c}
              className="rounded-full border border-amber-700/50 bg-amber-900/20 px-2 py-0.5 text-[11px] text-amber-300"
            >
              {c}
            </span>
          ))}
        </div>
      )}

      {/* Cicatrizes — marcas permanentes vivem com a identidade */}
      {cicatrizes.length > 0 && (
        <div>
          <div className="mb-1 flex items-center gap-1.5 text-[10px] uppercase tracking-widest text-vox-text-muted">
            <span className="text-rose-500">🩸</span> cicatrizes
          </div>
          <ul className="space-y-0.5 border-l border-rose-900/40 pl-2.5">
            {cicatrizes.map((cic, i) => (
              <li key={i} className="font-atmospheric text-[11px] italic leading-snug text-vox-text-secondary">
                {cic}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
