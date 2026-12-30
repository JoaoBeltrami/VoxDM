/**
 * Perícias do SRD 5.1. O nome em INGLÊS é a identidade e o que aparece na tela;
 * o PT-BR só serve pra reconhecer fala e ficha antiga (decisão de 30/12/2026).
 *
 * Armadilha: espelho de engine/pericias.py; tests/test_nomes_em_ingles.py falha
 * se divergirem.
 */

import type { PersonagemConfig } from "@/lib/api";

export const ATRIBUTO_DA_PERICIA: Record<string, keyof PersonagemConfig> = {
  "Acrobatics": "dex_score",
  "Animal Handling": "wis_score",
  "Arcana": "int_score",
  "Athletics": "str_score",
  "Deception": "cha_score",
  "History": "int_score",
  "Insight": "wis_score",
  "Intimidation": "cha_score",
  "Investigation": "int_score",
  "Medicine": "wis_score",
  "Nature": "int_score",
  "Perception": "wis_score",
  "Performance": "cha_score",
  "Persuasion": "cha_score",
  "Religion": "int_score",
  "Sleight of Hand": "dex_score",
  "Stealth": "dex_score",
  "Survival": "wis_score",
};

export const APELIDOS_PT: Record<string, string[]> = {
  "Acrobatics": ["Acrobacia"],
  "Animal Handling": ["Adestrar Animais", "Lidar com Animais"],
  "Arcana": ["Arcanismo"],
  "Athletics": ["Atletismo"],
  "Deception": ["Enganação", "Engano"],
  "History": ["História"],
  "Insight": ["Intuição", "Discernimento"],
  "Intimidation": ["Intimidação"],
  "Investigation": ["Investigação"],
  "Medicine": ["Medicina"],
  "Nature": ["Natureza"],
  "Perception": ["Percepção"],
  "Performance": ["Atuação"],
  "Persuasion": ["Persuasão"],
  "Religion": ["Religião"],
  "Sleight of Hand": ["Prestidigitação"],
  "Stealth": ["Furtividade"],
  "Survival": ["Sobrevivência"],
};

export function normalizarPericia(nome: string): string {
  return nome.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
}

/** [forma aceita sem acento, nome canônico]. O inglês vem primeiro. */
export const FORMAS_PERICIA: [string, string][] = [
  ...Object.keys(ATRIBUTO_DA_PERICIA).map((en): [string, string] => [normalizarPericia(en), en]),
  ...Object.entries(APELIDOS_PT).flatMap(([en, pts]) =>
    pts.map((pt): [string, string] => [normalizarPericia(pt), en])),
];

const INDICE: Record<string, string> = Object.fromEntries(FORMAS_PERICIA);

/** Nome em inglês da perícia. O que não é perícia volta como veio. */
export function canonizarPericia(nome: string): string {
  return INDICE[normalizarPericia(nome)] ?? nome;
}

// "runas arcanas", "energia arcana": adjetivo comum que coincide com a perícia.
const RE_ARCANA_PEDIDA = /(?:\(|\b(?:de|em|rol\w+|test\w+|usar|uso)\s+)arcana\b/;

/**
 * Perícias citadas num texto, na ordem da tabela e sem repetição.
 *
 * O prompt manda o Mestre nomear a perícia entre parênteses no fim. Quando isso
 * acontece, só ela conta: "uma velha história… (Perception)" não é teste de History.
 */
export function periciasCitadas(texto: string): string[] {
  const entreParenteses = Array.from(texto.matchAll(/\(([^()]*)\)/g))
    .flatMap(m => citadasEm(`(${m[1]})`));
  return Array.from(new Set(entreParenteses.length > 0 ? entreParenteses : citadasEm(texto)));
}

function citadasEm(texto: string): string[] {
  const n = normalizarPericia(texto);
  return FORMAS_PERICIA.filter(([forma]) =>
    forma === "arcana" ? RE_ARCANA_PEDIDA.test(n) : new RegExp(`\\b${forma}\\b`).test(n),
  ).map(([, en]) => en);
}
