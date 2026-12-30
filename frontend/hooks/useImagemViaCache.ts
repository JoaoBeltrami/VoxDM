"use client";

/**
 * useImagemViaCache — pré-carrega uma imagem do Pollinations pelo cache do
 * backend e só devolve a URL quando ela EXISTE de verdade.
 *
 * Por que existe: fundo de cena é `background-image` — não tem onError nem
 * silhueta. Com a cota do Pollinations (1 imagem/45s), a URL direta mostrava
 * a imagem de "limite atingido" no fundo inteiro. Aqui a imagem é pedida ao
 * cache (/retratos/img), re-pedida enquanto a fila responde 503, e o fundo
 * ANTERIOR fica na tela até a nova estar pronta.
 * Dependências: lib/api (urlRetratoViaCache).
 * Armadilha: devolve a última imagem BOA, não a pedida — o reveal de cena deve
 *   reagir a este valor, não à URL crua do WS.
 *
 * Exemplo:
 *   const fundo = useImagemViaCache(sceneImageUrl);
 */

import { useEffect, useState } from "react";
import { urlRetratoViaCache } from "@/lib/api";

const MAX_TENTATIVAS = 15;
const ESPERA_MS = 25_000;

export function useImagemViaCache(url: string | null | undefined): string | undefined {
  const [pronta, setPronta] = useState<string | undefined>(undefined);

  useEffect(() => {
    if (!url) return;
    let vivo = true;
    let tentativa = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const tentar = () => {
      const alvo = urlRetratoViaCache(url, tentativa);
      const img = new Image();
      img.onload = () => {
        if (vivo) setPronta(alvo);
      };
      img.onerror = () => {
        tentativa += 1;
        if (vivo && tentativa < MAX_TENTATIVAS) timer = setTimeout(tentar, ESPERA_MS);
      };
      img.src = alvo;
    };
    tentar();

    return () => {
      vivo = false;
      if (timer) clearTimeout(timer);
    };
  }, [url]);

  return pronta;
}
