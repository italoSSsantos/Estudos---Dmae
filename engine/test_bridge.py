"""
Testa a ponte usada pelo navegador, no mesmo caminho de codigo que o Pyodide
executa (mesmos argumentos JSON, mesmas respostas JSON).

    python engine/test_bridge.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import bridge  # noqa: E402

BASE_TXT = (Path(__file__).parent.parent / "data" / "base_dmae.json").read_text(encoding="utf-8")

falhas: list[str] = []


def checar(cond: bool, msg: str) -> None:
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


print("\n[carregar catalogo]")
info = json.loads(bridge.carregar(BASE_TXT))
checar(info["cargos"] == 28, f"{info['cargos']} cargos carregados na ponte")
checar(info["topicos"] > 300, f"{info['topicos']} topicos carregados na ponte")

CFG = {
    "cargo": "302",
    "data_prova": "2026-11-01",
    "hoje": "2026-07-25",
    "minutos_por_dia": {"seg": 120, "ter": 120, "qua": 120, "qui": 120,
                        "sex": 90, "sab": 240, "dom": 0},
    "estados": {},
}

print("\n[plano]")
plano = json.loads(bridge.plano(json.dumps({**CFG, "horizonte": 28})))
checar(len(plano["dias"]) == 28, f"{len(plano['dias'])} dias no horizonte")
checar(plano["dias_ate_prova"] == 100, "100 dias ate a prova")
blocos = [b for d in plano["dias"] for b in d["blocos"]]
checar(len(blocos) > 0, f"{len(blocos)} blocos gerados")
checar(
    all(set(b) >= {"tipo", "topico_id", "titulo", "disciplina", "minutos"} for b in blocos),
    "todo bloco tem os campos que o front consome",
)
checar(
    {b["tipo"] for b in blocos} <= {"conteudo", "revisao", "questoes"},
    "tipos de bloco sao apenas os tres conhecidos",
)

print("\n[progresso]")
prog = json.loads(bridge.progresso(json.dumps(CFG)))
checar(prog["cargo"] == "Oficial Administrativo", "cargo resolvido pelo codigo")
checar(prog["pontos_minimos"] == 25, "nota de corte do nivel medio (25 pontos)")
checar(len(prog["disciplinas"]) == 5, "5 disciplinas na grade do cargo")

print("\n[revisar - SM-2 via ponte]")
r1 = json.loads(bridge.revisar(json.dumps({
    "topico_id": "t1", "qualidade": 5, "minutos": 40, "estado": None, "hoje": "2026-07-25",
})))
checar(r1["proxima_revisao"] == "2026-07-26", "primeira revisao agendada para o dia seguinte")
checar(r1["estudado"] is True and r1["acertos"] == 1, "estado marcado como estudado")
checar(r1["minutos_estudados"] == 40, "minutos acumulados")
checar("dominio" in r1, "ponte devolve o dominio calculado para a UI")

r2 = json.loads(bridge.revisar(json.dumps({
    "topico_id": "t1", "qualidade": 1, "minutos": 20, "estado": r1, "hoje": "2026-07-26",
})))
checar(r2["repeticoes"] == 0 and r2["erros"] == 1, "erro reinicia a fila pela ponte")
checar(r2["minutos_estudados"] == 60, "minutos acumulam entre sessoes")

print("\n[revisoes vencidas]")
fila = json.loads(bridge.revisoes(json.dumps({
    **CFG, "estados": {
        "a": {"proxima_revisao": "2026-07-20", "estudado": True},
        "b": {"proxima_revisao": "2026-12-01", "estudado": True},
    },
})))
checar([e["topico_id"] for e in fila] == ["a"], "so a revisao vencida entra na fila")

print("\n[catalogo]")
cat = json.loads(bridge.catalogo(json.dumps(CFG)))
checar(cat["cargo"]["codigo"] == "302", "catalogo devolve o cargo")
prios = [t["prioridade"] for t in cat["topicos"]]
checar(prios == sorted(prios, reverse=True), "catalogo ja vem ordenado por prioridade")
checar(
    all({"custo_minutos", "dominio", "estudado", "recorrente_2019"} <= set(t) for t in cat["topicos"]),
    "cada topico traz os campos que a tela do edital usa",
)
checar(
    any(t["recorrente_2019"] for t in cat["topicos"]),
    "ha topicos marcados como recorrentes de 2019",
)

# o front usa `caminho` como titulo; nenhum pode vir vazio
checar(
    all((t["caminho"] or t["texto"]).strip() for t in cat["topicos"]),
    "todo topico tem titulo exibivel",
)

print("\n[serializacao JSON pura]")
for nome, saida in [("plano", plano), ("progresso", prog), ("catalogo", cat)]:
    try:
        json.dumps(saida)
        checar(True, f"{nome} e serializavel sem tipos exoticos")
    except TypeError as e:
        checar(False, f"{nome} nao serializa: {e}")

print()
if falhas:
    print(f"{len(falhas)} teste(s) falharam")
    sys.exit(1)
print("ponte ok")
