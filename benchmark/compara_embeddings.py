"""
Compara modelos de embedding no gabarito de retrieval — em memória, sem Qdrant.

Por que existe: trocar o modelo de embedding exige reindexar o Qdrant, e o e5-large
    já perdeu pro MiniLM no corpus do projeto (88,9% → 83,3%). Antes de reindexar
    qualquer coisa, esta régua mede o candidato contra o MESMO gabarito
    (benchmark/gabarito.yaml, coleção voxdm_modules) usando os MESMOS chunks que o
    ingestor gera — sem tocar nos bancos.
Dependências: sentence-transformers, numpy, pyyaml, rich.
Armadilha: no console do Windows (cp1252) a tabela do rich quebra se a saída for\n    redirecionada — rode com PYTHONIOENCODING=utf-8.\nArmadilha: ranking em memória (cosseno exato) pode diferir em centésimos do HNSW
    do Qdrant. Serve pra COMPARAR modelos entre si, não pra substituir a régua oficial
    (`benchmark/run_retrieval.py`) depois da troca. Gabarito pequeno (16 perguntas):
    diferença de 1 pergunta = 6 pontos — não decidir por empate técnico.

Exemplo:
    uv run python -m benchmark.compara_embeddings
    uv run python -m benchmark.compara_embeddings --modelos intfloat/multilingual-e5-base
"""

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from rich.console import Console
from rich.table import Table
from sentence_transformers import SentenceTransformer

from config import settings
from ingestor.chunker import extrair_chunks

_RAIZ = Path(__file__).resolve().parents[1]
_GABARITO = Path(__file__).parent / "gabarito.yaml"

CANDIDATOS_PADRAO: list[str] = [
    "paraphrase-multilingual-MiniLM-L12-v2",  # atual
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
    "intfloat/multilingual-e5-small",
    "intfloat/multilingual-e5-base",
    "BAAI/bge-m3",
]

console = Console()


def _textos_com_prefixo(modelo: str, textos: list[str], modo: str) -> list[str]:
    """E5 foi treinado com 'query: '/'passage: '. Os outros, sem prefixo."""
    if "e5" in modelo.lower():
        return [f"{modo}: {t}" for t in textos]
    return textos


def avaliar(modelo_nome: str, chunks: list[dict[str, Any]], perguntas: list[dict[str, Any]]) -> dict[str, Any]:
    """Recall@5 e MRR de um modelo — top-5 CHUNKS, igual ao query_points do Qdrant."""
    t0 = time.perf_counter()
    modelo = SentenceTransformer(modelo_nome, device="cuda")
    carga_s = time.perf_counter() - t0

    passagens = _textos_com_prefixo(modelo_nome, [c["text"] for c in chunks], "passage")
    t1 = time.perf_counter()
    docs = modelo.encode(passagens, batch_size=32, convert_to_numpy=True, normalize_embeddings=True)
    indexar_s = time.perf_counter() - t1

    consultas = _textos_com_prefixo(modelo_nome, [p["pergunta"] for p in perguntas], "query")
    t2 = time.perf_counter()
    qs = modelo.encode(consultas, batch_size=32, convert_to_numpy=True, normalize_embeddings=True)
    consulta_ms = (time.perf_counter() - t2) * 1000 / max(1, len(consultas))

    recalls: list[float] = []
    mrrs: list[float] = []
    erros: list[str] = []
    for i, p in enumerate(perguntas):
        top = np.argsort(-(docs @ qs[i]))[:5]
        ids = [chunks[j]["source_id"] for j in top]
        esperados = set(p["source_ids_esperados"])
        recalls.append(len(esperados & set(ids)) / len(esperados))
        rr = next((1.0 / (k + 1) for k, sid in enumerate(ids) if sid in esperados), 0.0)
        mrrs.append(rr)
        if rr == 0.0:
            erros.append(p["pergunta"])

    vram_gb = 0.0
    try:
        import torch

        vram_gb = torch.cuda.max_memory_allocated() / 1e9
        torch.cuda.reset_peak_memory_stats()
    except Exception as e:  # sem CUDA: o número fica 0 e a régua segue
        console.print(f"[yellow]sem medição de VRAM: {e}")
    del modelo

    return {
        "modelo": modelo_nome,
        "dim": int(docs.shape[1]),
        "recall5": float(np.mean(recalls)),
        "mrr": float(np.mean(mrrs)),
        "carga_s": round(carga_s, 1),
        "indexar_s": round(indexar_s, 2),
        "consulta_ms": round(consulta_ms, 1),
        "vram_pico_gb": round(vram_gb, 2),
        "erros": erros,
    }


def main(modelos: list[str]) -> None:
    schema = json.loads(Path(_RAIZ / settings.DEFAULT_MODULE_PATH).read_text(encoding="utf-8"))
    chunks = [dict(c) for c in extrair_chunks(schema)]
    perguntas = [
        p for p in yaml.safe_load(_GABARITO.read_text(encoding="utf-8"))["perguntas"]
        if p["colecao"] == "voxdm_modules"
    ]
    console.print(f"{len(chunks)} chunks · {len(perguntas)} perguntas (voxdm_modules)")

    resultados = [avaliar(m, chunks, perguntas) for m in modelos]

    tabela = Table(title="Embeddings — régua em memória")
    for col in ("modelo", "dim", "Recall@5", "MRR", "consulta ms", "VRAM pico GB"):
        tabela.add_column(col)
    for r in resultados:
        tabela.add_row(r["modelo"], str(r["dim"]), f"{r['recall5']:.1%}", f"{r['mrr']:.3f}",
                       str(r["consulta_ms"]), str(r["vram_pico_gb"]))
    console.print(tabela)
    saida = Path(__file__).parent / "results_embeddings.json"
    saida.write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    console.print(f"detalhe (perguntas erradas por modelo) -> {saida.name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="*", default=CANDIDATOS_PADRAO)
    main(ap.parse_args().modelos)
