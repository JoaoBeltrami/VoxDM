/**
 * Retratos — paridade EXATA com o backend (engine/image/retratos.py).
 *
 * Por que existe: o backend manda `npc_retrato` só 1× por NPC APRESENTADO.
 *   NPC presente-mas-não-apresentado ficava de silhueta; replicando prompt e
 *   seed aqui, o frontend monta a MESMA URL — rosto real imediato, idêntico
 *   agora e depois. Desde 20/12 o prompt nasce dos DADOS (raça, classe, idade,
 *   aparência) num estilo travado, e NPC de módulo pode ter retrato FIXO
 *   (`modules/retratos/*.json`), que o app busca 1× em `/retratos/fixos`.
 * Dependências: lib/falante (idParaNome — espelho do _id_para_nome do backend).
 * Armadilha: mudar ESTILO_RETRATO, as dimensões ou a montagem do prompt aqui
 *   SEM mudar lá troca o rosto do NPC quando o npc_retrato oficial chega.
 *   `tests/test_retratos.py::test_paridade_com_frontend` trava o estilo.
 *
 * Exemplo:
 *   urlRetratoNpc("aldric-drevasson")
 *   // → "/retratos/os-filhos-de-valdrek/aldric-drevasson.jpg" (fixo baixado)
 */

import { idParaNome } from "@/lib/falante";

/** SHA-1 síncrono (RFC 3174) — só pra seed de retrato, NUNCA pra segurança. */
export function sha1Hex(msg: string): string {
  const bytes = new TextEncoder().encode(msg);
  const ml = bytes.length;
  const padded = Math.ceil((ml + 1 + 8) / 64) * 64;
  const buf = new Uint8Array(padded);
  buf.set(bytes);
  buf[ml] = 0x80;
  const dv = new DataView(buf.buffer);
  const bitLen = ml * 8;
  dv.setUint32(padded - 8, Math.floor(bitLen / 2 ** 32));
  dv.setUint32(padded - 4, bitLen >>> 0);

  const rotl = (x: number, n: number): number => ((x << n) | (x >>> (32 - n))) >>> 0;
  let h0 = 0x67452301, h1 = 0xefcdab89, h2 = 0x98badcfe, h3 = 0x10325476, h4 = 0xc3d2e1f0;
  const w = new Uint32Array(80);

  for (let i = 0; i < padded; i += 64) {
    for (let j = 0; j < 16; j++) w[j] = dv.getUint32(i + j * 4);
    for (let j = 16; j < 80; j++) w[j] = rotl(w[j - 3] ^ w[j - 8] ^ w[j - 14] ^ w[j - 16], 1);
    let a = h0, b = h1, c = h2, d = h3, e = h4;
    for (let j = 0; j < 80; j++) {
      let f: number, k: number;
      if (j < 20)      { f = (b & c) | (~b & d);           k = 0x5a827999; }
      else if (j < 40) { f = b ^ c ^ d;                    k = 0x6ed9eba1; }
      else if (j < 60) { f = (b & c) | (b & d) | (c & d);  k = 0x8f1bbcdc; }
      else             { f = b ^ c ^ d;                    k = 0xca62c1d6; }
      const t = (rotl(a, 5) + (f >>> 0) + e + k + w[j]) >>> 0;
      e = d; d = c; c = rotl(b, 30); b = a; a = t;
    }
    h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0;
    h3 = (h3 + d) >>> 0; h4 = (h4 + e) >>> 0;
  }
  return [h0, h1, h2, h3, h4].map((h) => h.toString(16).padStart(8, "0")).join("");
}

/** Espelho do backend: int(sha1(id).hexdigest()[:8], 16) % 100_000. */
export function seedRetrato(id: string): number {
  return parseInt(sha1Hex(id).slice(0, 8), 16) % 100_000;
}

const LARGURA_RETRATO = 384;
const ALTURA_RETRATO = 512;

// Espelho literal de ESTILO_RETRATO do backend — o teste de paridade lê as
// strings entre aspas daqui até o ponto-e-vírgula.
const ESTILO_RETRATO =
  "head and shoulders portrait, classic 1990s CRPG character portrait, " +
  "dark fantasy oil painting, painterly brushwork, dramatic side lighting, " +
  "muted earthy palette, dark background, detailed face, looking at viewer, " +
  "no text, no watermark, no frame";

const RACAS_EN: Record<string, string> = {
  humano: "human", humana: "human", anao: "dwarf", ana: "dwarf",
  elfo: "elf", elfa: "elf", "meio-elfo": "half-elf", "meio-elfa": "half-elf",
  "half-elf": "half-elf", "meio-orc": "half-orc", "half-orc": "half-orc",
  halfling: "halfling", pequenino: "halfling", gnomo: "gnome", gnoma: "gnome",
  draconato: "dragonborn", draconata: "dragonborn", tiferino: "tiefling",
  tiferina: "tiefling", tiefling: "tiefling", goliath: "goliath", golias: "goliath", orc: "orc",
  "gigante das colinas": "hill giant",
};

// Espelho de RACA_VISUAL (engine/image/retratos.py) — o que torna a raça visível.
const RACA_VISUAL: Record<string, string> = {
  dwarf: "short stout dwarf with a broad build",
  elf: "elf with long pointed ears and fine angular features",
  "half-elf": "half-elf with subtly pointed ears",
  "half-orc": "half-orc with greenish-grey skin and small lower tusks",
  halfling: "small halfling with a youthful round face",
  gnome: "tiny gnome with a large nose and bright eyes",
  dragonborn: "dragonborn, dragon-headed humanoid covered in scales, no hair",
  tiefling: "tiefling with curved horns and solid-colored eyes",
  goliath: "goliath, towering giant-kin with grey stone-like skin and dark tribal markings",
  "hill giant": "hill giant, enormous brutish giant with coarse features",
  orc: "orc with grey-green skin and prominent tusks",
};

const CLASSES_EN: Record<string, string> = {
  barbaro: "barbarian", bardo: "bard", bruxo: "warlock", clerigo: "cleric",
  druida: "druid", feiticeiro: "sorcerer", guerreiro: "fighter", ladino: "rogue",
  mago: "wizard", monge: "monk", paladino: "paladin", ranger: "ranger",
  patrulheiro: "ranger",
};

function norm(s: string): string {
  return s.trim().toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
}

export interface DadosRetrato {
  raca?: string;
  classe?: string;
  genero?: string;
  idade?: number;
  /** Aparência em INGLÊS — o FLUX ignora metade do português. */
  aparenciaEn?: string;
}

function faixaIdade(idade?: number): string {
  if (idade === undefined) return "";
  if (idade < 14) return "child";
  if (idade < 20) return "teenage";
  if (idade < 32) return "young";
  if (idade < 50) return "middle-aged";
  if (idade < 68) return "aging";
  return "elderly";
}

function generoEn(g?: string): string {
  const n = norm(g ?? "");
  if (["male", "masculino", "m", "homem"].includes(n)) return "man";
  if (["female", "feminino", "f", "mulher"].includes(n)) return "woman";
  return "";
}

/** Espelho de `montar_prompt_retrato` — mesma ordem, mesmas vírgulas. */
export function montarPromptRetrato(nome: string, d: DadosRetrato = {}): string {
  const racaEn = RACAS_EN[norm(d.raca ?? "")] ?? (d.raca ?? "").trim().toLowerCase();
  const classeEn = CLASSES_EN[norm(d.classe ?? "")] ?? (d.classe ?? "").trim().toLowerCase();
  let quem = [faixaIdade(d.idade), racaEn, generoEn(d.genero)].filter(Boolean).join(" ");
  if (classeEn) quem = `${quem} ${classeEn}`.trim();
  let sujeito = `fantasy RPG portrait of ${nome}`;
  if (quem) sujeito += `, ${quem}`;
  const partes = [sujeito];
  if (RACA_VISUAL[racaEn]) partes.push(RACA_VISUAL[racaEn]);
  if (d.aparenciaEn) partes.push(d.aparenciaEn.trim().replace(/\.$/, ""));
  partes.push(ESTILO_RETRATO);
  return partes.join(", ");
}

/** Espelho de `url_pollinations` (quote com safe="" ≡ encodeURIComponent
 *  exceto em `!'()*`, que não aparecem nos prompts gerados). */
export function urlPollinations(prompt: string, seed: number): string {
  return (
    `https://image.pollinations.ai/prompt/${encodeURIComponent(prompt)}` +
    `?width=${LARGURA_RETRATO}&height=${ALTURA_RETRATO}&model=flux&nologo=true&seed=${seed}`
  );
}

// ── Retratos fixos de módulo ────────────────────────────────────────────────
// Preenchido 1× por `definirRetratosFixos` (page.tsx busca /retratos/fixos na
// carga). Módulo-level de propósito: Portrait/NpcsPresentes leem sem prop
// drilling, e o page re-renderiza o tempo todo, então a troca aparece sozinha.
let fixos: Record<string, string> = {};

export function definirRetratosFixos(mapa: Record<string, string>): void {
  fixos = { ...mapa };
}

export function retratoFixo(id: string): string | undefined {
  return fixos[id];
}

/** URL idêntica à do `npc_retrato` do backend — rosto igual, agora e depois. */
export function urlRetratoNpc(npcId: string): string {
  return fixos[npcId] ?? urlPollinations(montarPromptRetrato(idParaNome(npcId)), seedRetrato(npcId));
}

/** Miniatura de criatura/inimigo (CombatTracker) — mesmo estilo, prompt de monstro. */
export function urlRetratoCriatura(id: string, nome: string): string {
  return fixos[id] ?? urlPollinations(`fantasy RPG monster portrait of ${nome}, ${ESTILO_RETRATO}`, seedRetrato(id));
}

/** Retrato de personagem/companion gerado client-side. Companion de módulo
 *  (Soren, Gharen, Fael) cai no fixo pelo id. `descritor` é texto livre em
 *  inglês (ex: "loyal wolf companion") e vai como aparência. */
export function urlRetratoPersonagem(
  id: string,
  nome: string,
  descritor?: string,
  dados: DadosRetrato = {},
): string {
  const fixo = fixos[id];
  if (fixo) return fixo;
  const d: DadosRetrato = { ...dados, aparenciaEn: dados.aparenciaEn ?? descritor };
  return urlPollinations(montarPromptRetrato(nome, d), seedRetrato(id));
}
