"""
Valida schema.sql e os seeds com o parser oficial do PostgreSQL (libpg_query,
via pglast). Nao substitui rodar no Supabase, mas pega erro de sintaxe antes.

    pip install pglast
    python engine/validar_sql.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

try:
    import pglast
    from pglast import parse_sql
except ImportError:
    sys.exit("instale o parser: pip install pglast")

RAIZ = Path(__file__).resolve().parent.parent
falhas: list[str] = []


def checar(cond: bool, msg: str) -> None:
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


print(f"pglast {pglast.__version__} (libpg_query / parser do PostgreSQL)")

arquivos = sorted((RAIZ / "supabase").glob("*.sql"))
checar(bool(arquivos), f"{len(arquivos)} arquivo(s) SQL encontrados")

for caminho in arquivos:
    sql = caminho.read_text(encoding="utf-8")
    nome = caminho.relative_to(RAIZ)
    print(f"\n[{nome}]  {len(sql)//1024} KB")
    try:
        arvore = parse_sql(sql)
    except Exception as e:  # pglast.parser.ParseError
        checar(False, f"{nome}: {e}")
        continue

    tipos = Counter(
        stmt.stmt.__class__.__name__ for stmt in arvore if stmt.stmt is not None
    )
    checar(True, f"{sum(tipos.values())} comandos parseados sem erro de sintaxe")
    for tipo, n in sorted(tipos.items(), key=lambda kv: -kv[1]):
        print(f"         {n:4d}  {tipo}")

# ---------------------------------------------------------------- schema --
print("\n[conteudo do schema]")
schema = (RAIZ / "supabase" / "schema.sql").read_text(encoding="utf-8")
arvore = parse_sql(schema)

tabelas, politicas, indices, triggers, funcoes, views = [], [], [], [], [], []
for stmt in arvore:
    n = stmt.stmt
    cls = n.__class__.__name__
    if cls == "CreateStmt":
        tabelas.append(n.relation.relname)
    elif cls == "CreatePolicyStmt":
        politicas.append(n.policy_name)
    elif cls == "IndexStmt":
        indices.append(n.idxname)
    elif cls == "CreateTrigStmt":
        triggers.append(n.trigname)
    elif cls == "CreateFunctionStmt":
        funcoes.append(n.funcname[-1].sval)
    elif cls == "ViewStmt":
        views.append(n.view.relname)

esperadas = {"cargos", "topicos", "questoes", "profiles", "topic_progress",
             "study_sessions", "respostas", "planos"}
checar(set(tabelas) == esperadas,
       f"{len(tabelas)} tabelas: {', '.join(sorted(tabelas))}")

rls = {l.split()[2] for l in schema.splitlines()
       if l.startswith("alter table") and "row level security" in l}
rls = {t.replace("public.", "") for t in rls}
checar(rls == esperadas, f"RLS habilitado nas {len(rls)} tabelas")
checar(len(politicas) >= 8, f"{len(politicas)} policies criadas")
checar(len(indices) >= 6, f"{len(indices)} indices")
checar(len(triggers) == 3, f"{len(triggers)} triggers: {', '.join(triggers)}")
checar(len(funcoes) == 2, f"{len(funcoes)} funcoes: {', '.join(funcoes)}")
checar(len(views) == 2, f"{len(views)} views: {', '.join(views)}")

# toda tabela de dados do candidato precisa de policy por usuario
for t in ["profiles", "topic_progress", "study_sessions", "respostas", "planos"]:
    tem = any(t in l and "auth.uid()" in schema for l in schema.splitlines())
    checar(tem, f"{t} tem policy amarrada em auth.uid()")

# ------------------------------------------------------------------ seed --
print("\n[integridade referencial do seed]")
import json  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, str(RAIZ / "engine"))
from planner import topicos_do_cargo  # noqa: E402

base = json.loads((RAIZ / "data" / "base_dmae.json").read_text(encoding="utf-8"))

for caminho in arquivos:
    if not caminho.name.startswith("seed"):
        continue
    sql = caminho.read_text(encoding="utf-8")
    ids = set(re.findall(r"\('((?:fundamental|medio|superior)[^']+)'", sql))
    codigos = set(re.findall(r"^\s*\('(\d{3})', '", sql, re.M))

    if caminho.name == "seed.sql":
        alvo = {c["codigo"] for c in base["cargos"]}
    else:
        alvo = {caminho.stem.split("_")[1]}

    faltando = set()
    for cod in alvo:
        faltando |= {t["id"] for t in topicos_do_cargo(base, cod)} - ids
    checar(
        not faltando,
        f"{caminho.name}: todo topico agendavel dos cargos {sorted(alvo)[:3]}"
        f"{'…' if len(alvo) > 3 else ''} existe (FK de topic_progress)",
    )
    checar(codigos >= alvo, f"{caminho.name}: cargos referenciados estao presentes")

print()
if falhas:
    print(f"{len(falhas)} verificacao(oes) falharam")
    sys.exit(1)
print("SQL validado")
