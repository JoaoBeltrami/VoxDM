"use client";

/**
 * RolagemOverlay — o d20 rola no MEIO do Palco, e a conta da engine pousa em cima.
 *
 * Por que existe: referência do Beltrami (reel do Old Greg's Tavern, 20/12) —
 *   "o dado animado no fundo, bem legal". O dado do jogador vivia num quadrado
 *   de 64px no canto inferior esquerdo e a conta (CheckResultado) num chip
 *   separado no topo: duas coisas pequenas pra um momento que é o CORAÇÃO da
 *   Camada 2 (risco sentido). Aqui é um momento só, em três tempos:
 *     1. o d20 cai e gira (o natural ainda escondido);
 *     2. pousa no natural (crítico dourado, 1 natural vermelho);
 *     3. quando a ENGINE devolve o `check_resolvido`, os bônus sobem como
 *        lascas ("+2 SAB", "+3 prof"), o total aparece grande e o veredito
 *        contra a CD fecha a cena.
 *   Engine-first: o overlay NÃO calcula nada — o natural é o que foi enviado,
 *   bônus/total/CD/veredito são exatamente os do `CheckResolvido`.
 * Dependências: framer-motion; tipos de lib/api.
 * Armadilha: o page.tsx zera `dadoJogadorAtivo` assim que o Mestre começa a
 *   falar (DADO-SEM-ANIMACAO-1) — e o check_resolvido costuma chegar JUNTO.
 *   Por isso o overlay copia a rolagem pra estado PRÓPRIO e cuida do próprio
 *   tempo de vida; null vindo de cima não desmonta a cena no meio.
 * Armadilha: `checkResolvido` de uma rolagem ANTERIOR continua no estado do
 *   hook. Só vale o check que MUDOU depois do dado cair e cujo d20 bate com o
 *   natural rolado.
 *
 * Exemplo:
 *   <RolagemOverlay rolagem={dadoJogadorAtivo} pericia={checkPedido}
 *     checkResolvido={checkResolvido} onConsumiuCheck={setCheckNoOverlay} />
 */

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import type { CheckResolvido } from "@/lib/api";

export interface RolagemJogador {
  tipo: string;
  resultado: number;
  id: number;
  descartado?: number;
  modo?: string;
}

interface Props {
  rolagem: RolagemJogador | null;
  /** Perícia que a engine pediu (checkPedido) — cabeçalho enquanto rola. */
  pericia?: string | null;
  checkResolvido: CheckResolvido | null;
  /** Avisa o page que ESTE check já foi mostrado aqui (esconde o chip duplicado). */
  onConsumiuCheck?: (check: CheckResolvido) => void;
}

const MS_ROLANDO = 1150;
const MS_SEM_CHECK = 2400; // rolagem livre/combate: some sozinha
const MS_ESPERA_CHECK = 5000; // teto pra esperar a engine
const MS_COM_CHECK = 3200; // depois do veredito

type Fase = "rolando" | "pousou" | "resolvido";

// Facetas do icosaedro visto de frente (viewBox 200×200). A tonalidade de
// cada faceta simula a luz entrando pelo canto superior esquerdo.
const FACETAS: { pts: string; luz: number }[] = [
  { pts: "100,8 20,54 100,48", luz: 0.95 },
  { pts: "100,8 180,54 100,48", luz: 0.7 },
  { pts: "20,54 48,138 100,48", luz: 0.8 },
  { pts: "180,54 100,48 152,138", luz: 0.5 },
  { pts: "20,54 20,146 48,138", luz: 0.62 },
  { pts: "180,54 180,146 152,138", luz: 0.34 },
  { pts: "20,146 100,192 48,138", luz: 0.42 },
  { pts: "180,146 100,192 152,138", luz: 0.24 },
  { pts: "48,138 152,138 100,192", luz: 0.32 },
  { pts: "100,48 152,138 48,138", luz: 1 },
];

// Números das faces laterais — decoração, girando junto com o dado.
const FACES_LATERAIS: { x: number; y: number; r: number; n: number }[] = [
  { x: 72, y: 40, r: -28, n: 7 }, { x: 128, y: 40, r: 28, n: 13 },
  { x: 54, y: 92, r: -62, n: 3 }, { x: 146, y: 92, r: 62, n: 17 },
  { x: 100, y: 168, r: 180, n: 11 },
];
function Icosaedro({ valor, tom }: { valor: number | null; tom: "normal" | "crit" | "falha" }) {
  const aresta = tom === "crit" ? "#f3d27a" : tom === "falha" ? "#f87171" : "#c9a45c";
  const base = tom === "crit" ? [92, 70, 20] : tom === "falha" ? [90, 18, 18] : [38, 34, 58];
  return (
    <svg viewBox="0 0 200 200" className="h-full w-full" aria-hidden>
      {FACETAS.map((f, i) => (
        <polygon
          key={i}
          points={f.pts}
          fill={`rgb(${base.map((c) => Math.round(c * (0.55 + f.luz * 0.85))).join(",")})`}
          stroke={aresta}
          strokeOpacity={0.55}
          strokeWidth={1.4}
          strokeLinejoin="round"
        />
      ))}
      {FACES_LATERAIS.map((f) => (
        <text
          key={f.n}
          x={f.x}
          y={f.y}
          transform={`rotate(${f.r} ${f.x} ${f.y})`}
          textAnchor="middle"
          dominantBaseline="middle"
          className="font-display"
          fontSize={11}
          fill={aresta}
          opacity={0.45}
        >
          {f.n}
        </text>
      ))}
      <text
        x={100}
        y={112}
        textAnchor="middle"
        dominantBaseline="middle"
        className="font-display"
        fontWeight={700}
        fontSize={valor !== null && valor >= 10 ? 44 : 50}
        fill={tom === "normal" ? "#f4ead2" : aresta}
        stroke="#0a0a0e"
        strokeWidth={1.2}
        paintOrder="stroke"
      >
        {valor ?? ""}
      </text>
    </svg>
  );
}

/** "SAB +2, prof +3" → [{rotulo:"SAB", valor:"+2"}, ...]. Sem padrão = bônus total. */
export function lascasDeBonus(check: CheckResolvido): { rotulo: string; valor: string }[] {
  const achados = [...(check.detalhe ?? "").matchAll(/([A-Za-zÀ-ÿ.]+)\s*([+−-]\s*\d+)/g)].map((m) => ({
    rotulo: m[1],
    valor: m[2].replace(/\s/g, "").replace("-", "−"),
  }));
  if (achados.length > 0) return achados;
  if (check.bonus === 0) return [];
  return [{ rotulo: "bônus", valor: check.bonus > 0 ? `+${check.bonus}` : `−${Math.abs(check.bonus)}` }];
}

export function RolagemOverlay({ rolagem, pericia, checkResolvido, onConsumiuCheck }: Props) {
  const reduzir = useReducedMotion();
  const [atual, setAtual] = useState<RolagemJogador | null>(null);
  const [rotulo, setRotulo] = useState<string | null>(null);
  const [fase, setFase] = useState<Fase>("rolando");
  const [girando, setGirando] = useState<number | null>(null);
  const [check, setCheck] = useState<CheckResolvido | null>(null);

  // check que JÁ existia quando o dado caiu — não pertence a esta rolagem.
  const checkNaQueda = useRef<CheckResolvido | null>(null);
  const checkRef = useRef(checkResolvido);
  checkRef.current = checkResolvido;
  const periciaRef = useRef(pericia);
  periciaRef.current = pericia;
  const onConsumiuRef = useRef(onConsumiuCheck);
  onConsumiuRef.current = onConsumiuCheck;

  // Rolagem NOVA (id muda). null de cima é ignorado — ver Armadilha.
  const idRolagem = rolagem?.id;
  useEffect(() => {
    if (!rolagem) return;
    setAtual(rolagem);
    setRotulo(periciaRef.current ?? null);
    setCheck(null);
    setFase("rolando");
    checkNaQueda.current = checkRef.current;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- só a TROCA de rolagem reinicia a cena
  }, [idRolagem]);

  // Números girando enquanto o dado está no ar.
  useEffect(() => {
    if (!atual || fase !== "rolando") return;
    const faces = parseInt(atual.tipo.replace("d", ""), 10) || 20;
    const giro = setInterval(() => setGirando(Math.floor(Math.random() * faces) + 1), 70);
    const pouso = setTimeout(() => setFase("pousou"), reduzir ? 200 : MS_ROLANDO);
    return () => {
      clearInterval(giro);
      clearTimeout(pouso);
    };
  }, [atual, fase, reduzir]);

  // O check da engine chegou — só aceita o que é DESTA rolagem.
  useEffect(() => {
    if (!atual || !checkResolvido) return;
    if (checkResolvido === checkNaQueda.current) return;
    if (checkResolvido.d20 !== atual.resultado) return;
    setCheck(checkResolvido);
    onConsumiuRef.current?.(checkResolvido);
  }, [checkResolvido, atual]);

  useEffect(() => {
    if (fase === "pousou" && check) setFase("resolvido");
  }, [fase, check]);

  // Tempo de vida próprio.
  useEffect(() => {
    if (!atual || fase === "rolando") return;
    const ms = fase === "resolvido" ? MS_COM_CHECK : rotulo ? MS_ESPERA_CHECK : MS_SEM_CHECK;
    const t = setTimeout(() => setAtual(null), ms);
    return () => clearTimeout(t);
  }, [atual, fase, rotulo]);

  const natural = atual?.resultado ?? null;
  const ehD20 = atual?.tipo === "d20";
  const tom: "normal" | "crit" | "falha" =
    fase !== "rolando" && ehD20 && natural === 20 ? "crit"
    : fase !== "rolando" && ehD20 && natural === 1 ? "falha"
    : "normal";
  const cabecalho = check?.pericia ?? rotulo;
  const cd = check?.cd;
  const veredito = check && typeof check.sucesso === "boolean" ? check.sucesso : null;
  const lascas = check ? lascasDeBonus(check) : [];
  return (
    <AnimatePresence>
      {atual && (
        <motion.div
          key={atual.id}
          className="pointer-events-none fixed inset-0 z-40 flex items-center justify-center"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.45 } }}
          aria-live="polite"
        >
          {/* Fundo: noite azul-violeta com vinheta — o dado "acende" a mesa */}
          <div
            className="absolute inset-0"
            style={{
              background:
                tom === "crit"
                  ? "radial-gradient(circle at 50% 46%, rgba(201,164,92,0.3), rgba(10,10,14,0.9) 60%)"
                  : tom === "falha"
                    ? "radial-gradient(circle at 50% 46%, rgba(127,29,29,0.36), rgba(10,10,14,0.9) 60%)"
                    : "radial-gradient(circle at 50% 46%, rgba(76,58,140,0.38), rgba(10,10,14,0.9) 62%)",
            }}
          />

          <div className="relative flex flex-col items-center">
            {/* Cabeçalho: o que está sendo testado + contra o quê */}
            <div className="mb-4 h-12 text-center font-display">
              {cabecalho && (
                <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }}>
                  <div className="text-sm uppercase tracking-[0.42em] text-vox-text-secondary">{cabecalho}</div>
                  {typeof cd === "number" && (
                    <div className="mt-1 text-[11px] uppercase tracking-[0.3em] text-vox-gold/80">CD {cd}</div>
                  )}
                </motion.div>
              )}
            </div>

            {/* Lascas de bônus subindo do dado */}
            <div className="mb-1 flex h-8 items-end gap-4">
              {fase === "resolvido" &&
                lascas.map((l, i) => (
                  <motion.span
                    key={`${l.rotulo}-${i}`}
                    initial={{ opacity: 0, y: 26 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.12 + i * 0.18, duration: 0.45, ease: "easeOut" }}
                    className={`font-display text-lg font-bold tabular-nums ${
                      l.valor.startsWith("−")
                        ? "text-red-300 drop-shadow-[0_0_10px_rgba(239,68,68,0.5)]"
                        : "text-emerald-300 drop-shadow-[0_0_10px_rgba(16,185,129,0.55)]"
                    }`}
                  >
                    {l.valor}
                    <span className="ml-1 text-[10px] font-normal uppercase tracking-widest opacity-75">{l.rotulo}</span>
                  </motion.span>
                ))}
            </div>

            {/* O dado */}
            <motion.div
              className="relative h-44 w-44"
              initial={reduzir ? { opacity: 0 } : { y: -260, rotate: -200, scale: 0.6 }}
              animate={
                reduzir
                  ? { opacity: 1 }
                  : fase === "rolando"
                    ? { y: [-260, 0, -40, 0], rotate: [-200, 220, 330, 360], scale: [0.6, 1.05, 0.96, 1] }
                    : { y: 0, rotate: 360, scale: tom === "normal" ? 1 : [1, 1.14, 1.06] }
              }
              transition={{ duration: fase === "rolando" ? MS_ROLANDO / 1000 : 0.35, ease: "easeOut" }}
              style={{
                filter:
                  tom === "crit"
                    ? "drop-shadow(0 0 34px rgba(243,210,122,0.75))"
                    : tom === "falha"
                      ? "drop-shadow(0 0 30px rgba(239,68,68,0.7))"
                      : "drop-shadow(0 14px 26px rgba(0,0,0,0.65)) drop-shadow(0 0 18px rgba(124,92,255,0.35))",
              }}
            >
              <Icosaedro valor={fase === "rolando" ? girando : natural} tom={tom} />
            </motion.div>

            {/* Dado que não é d20 (barra de dados: d4…d12) — o desenho é
                sempre o icosaedro, então o TIPO tem que estar escrito. */}
            {!ehD20 && (
              <div className="mt-1 font-display text-xs uppercase tracking-[0.35em] text-vox-gold/80">
                {atual.tipo}
              </div>
            )}

            {/* Vantagem/desvantagem: o dado que perdeu, riscado */}
            {fase !== "rolando" && atual.descartado !== undefined && (
              <div className="mt-1 font-display text-[11px] uppercase tracking-[0.25em] text-vox-text-muted">
                <span className="line-through opacity-70">{atual.descartado}</span>
                {atual.modo && <span className="ml-2">{atual.modo}</span>}
              </div>
            )}

            {/* Total + veredito — só com a conta da engine */}
            <div className="mt-2 flex h-20 flex-col items-center justify-start">
              {fase === "resolvido" && check && (
                <>
                  <motion.div
                    initial={{ opacity: 0, scale: 0.6 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ delay: 0.15 + lascas.length * 0.18, type: "spring", stiffness: 260, damping: 16 }}
                    className="font-display text-5xl font-bold tabular-nums text-vox-text-primary drop-shadow-[0_2px_10px_rgba(0,0,0,0.9)]"
                  >
                    {check.total}
                  </motion.div>
                  {veredito !== null && (
                    <motion.div
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ delay: 0.45 + lascas.length * 0.18, duration: 0.5 }}
                      className={`mt-1 font-display text-xs font-semibold uppercase tracking-[0.32em] ${
                        veredito ? "text-emerald-300" : "text-red-300"
                      }`}
                    >
                      {veredito ? "sucesso" : "falha"}
                      {check.margem === 0 ? " na trave" : ` por ${Math.abs(check.margem ?? 0)}`}
                    </motion.div>
                  )}
                </>
              )}
              {fase !== "rolando" && !check && tom !== "normal" && (
                <div
                  className={`font-display text-xs font-bold uppercase tracking-[0.35em] ${
                    tom === "crit" ? "text-vox-gold" : "text-red-400"
                  }`}
                >
                  {tom === "crit" ? "crítico!" : "falha crítica!"}
                </div>
              )}
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
