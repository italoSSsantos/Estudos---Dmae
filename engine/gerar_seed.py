"""
Gera o seed SQL do Supabase a partir de data/base_dmae.json.

    python engine/gerar_seed.py                 # todos os 28 cargos
    python engine/gerar_seed.py --cargo 302     # so Oficial Administrativo

O app nao le o catalogo do Supabase (ele vem embutido no estudos.html): estas
tabelas existem como alvo das chaves estrangeiras de topic_progress e questoes.
Por isso o seed pode ser restrito ao cargo que voce vai prestar — o arquivo fica
muito menor e mais facil de colar no SQL Editor.

Saida: supabase/seed.sql (ou seed_<cargo>.sql). Idempotente — pode ser reaplicado.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASE_JSON = RAIZ / "data" / "base_dmae.json"

LOTE = 100  # linhas por INSERT, para nao estourar o SQL Editor


def q(valor) -> str:
    """Literal SQL seguro."""
    if valor is None:
        return "null"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (int, float)):
        return repr(valor)
    if isinstance(valor, (dict, list)):
        return "'" + json.dumps(valor, ensure_ascii=False).replace("'", "''") + "'::jsonb"
    return "'" + str(valor).replace("'", "''") + "'"


def inserts(tabela: str, colunas: list[str], linhas: list[list], conflito: str) -> list[str]:
    saida = []
    for i in range(0, len(linhas), LOTE):
        pedaco = linhas[i:i + LOTE]
        valores = ",\n    ".join("(" + ", ".join(q(v) for v in linha) + ")" for linha in pedaco)
        atualiza = ", ".join(
            f"{c} = excluded.{c}" for c in colunas if c not in conflito.split(", ")
        )
        saida.append(
            f"insert into public.{tabela} ({', '.join(colunas)}) values\n    {valores}\n"
            f"on conflict ({conflito}) do update set {atualiza};\n"
        )
    return saida


def filtrar(base: dict, codigo: str) -> tuple[list[dict], list[dict]]:
    """
    Reduz o catalogo a um unico cargo.

    Inclui os topicos comuns do nivel de conteudo dele (cargo_codigo nulo) e os
    conhecimentos especificos daquele cargo. Precisa ser exatamente o mesmo
    conjunto que planner.topicos_do_cargo() devolve, senao salvar progresso
    esbarra na chave estrangeira de topic_progress.
    """
    cargos = [c for c in base["cargos"] if c["codigo"] == codigo]
    if not cargos:
        raise SystemExit(f"cargo {codigo} nao existe na base")
    cargo = cargos[0]
    nivel = cargo["nivel_conteudo"]
    disciplinas = set(cargo["grade"])

    topicos = [
        t for t in base["topicos"]
        if t["nivel"] == nivel
        and t["disciplina"] in disciplinas
        and (t["cargo_codigo"] == codigo if t["disciplina"] == "conhecimentos_especificos"
             else t["cargo_codigo"] is None)
    ]
    return cargos, topicos


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cargo", help="codigo do cargo (ex.: 302). Sem isso, gera todos.")
    args = ap.parse_args()

    base = json.loads(BASE_JSON.read_text(encoding="utf-8"))
    concurso = base["concurso"]

    if args.cargo:
        cargos, topicos = filtrar(base, args.cargo)
        saida = RAIZ / "supabase" / f"seed_{args.cargo}.sql"
        escopo = f"-- Escopo: apenas o cargo {args.cargo} — {cargos[0]['nome']}\n"
    else:
        cargos, topicos = base["cargos"], base["topicos"]
        saida = RAIZ / "supabase" / "seed.sql"
        escopo = "-- Escopo: todos os cargos do edital\n"

    partes: list[str] = [
        "-- =====================================================================\n"
        f"-- Seed: {concurso['orgao']}\n"
        f"-- Edital {concurso['edital']} | Banca: {concurso['banca']}\n"
        f"-- Prova objetiva: {concurso['data_prova_objetiva']}\n"
        f"-- Cruzamento historico: {concurso['edital_anterior']}\n"
        "--\n"
        + escopo +
        "--\n"
        "-- ARQUIVO GERADO por engine/gerar_seed.py — nao editar a mao.\n"
        "-- Aplicar depois de schema.sql.\n"
        "-- =====================================================================\n"
    ]

    # --- cargos ---------------------------------------------------------
    cols_cargo = ["codigo", "nome", "nivel", "nivel_conteudo", "nivel_label",
                  "vagas", "etapas_extras", "grade", "total_questoes",
                  "total_pontos", "pontos_minimos"]
    linhas_cargo = [[c[k] for k in cols_cargo] for c in cargos]
    partes.append(f"\n-- {len(linhas_cargo)} cargo(s)\n")
    partes += inserts("cargos", cols_cargo, linhas_cargo, "codigo")

    # --- topicos --------------------------------------------------------
    cols_top = ["id", "nivel", "cargo_codigo", "disciplina", "numero", "codigo",
                "folha", "caminho", "texto", "questoes_disciplina",
                "pontos_disciplina", "recorrente_2019", "similaridade_2019",
                "cobertura_2019", "peso_historico", "texto_2019"]
    linhas_top = [[t.get(k) for k in cols_top] for t in topicos]
    recorrentes = sum(1 for t in topicos if t["recorrente_2019"])
    partes.append(
        f"\n-- {len(linhas_top)} itens do conteudo programatico "
        f"({recorrentes} com recorrencia no edital de 2019)\n"
    )
    partes += inserts("topicos", cols_top, linhas_top, "id")

    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text("\n".join(partes), encoding="utf-8")
    print(f"{saida.relative_to(RAIZ)}: {len(linhas_cargo)} cargo(s), "
          f"{len(linhas_top)} itens, {saida.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
