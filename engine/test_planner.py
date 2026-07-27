"""
Testes do motor de estudos. Rodam sem dependencias externas:

    python engine/test_planner.py
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from planner import (  # noqa: E402
    Disponibilidade,
    EstadoTopico,
    custo_minutos,
    estados_de_dict,
    gerar_plano,
    progresso,
    proximas_revisoes,
    sm2,
    topicos_do_cargo,
)

BASE = json.loads(
    (Path(__file__).parent.parent / "data" / "base_dmae.json").read_text(encoding="utf-8")
)

falhas: list[str] = []


def checar(cond: bool, msg: str) -> None:
    if cond:
        print(f"  ok   {msg}")
    else:
        print(f"  FALHA {msg}")
        falhas.append(msg)


# ---------------------------------------------------------------------------
print("\n[base de dados]")

checar(len(BASE["cargos"]) == 28, f"28 cargos carregados (achou {len(BASE['cargos'])})")
checar(
    sum(c["vagas"] for c in BASE["cargos"]) == 59,
    "soma das vagas bate com o edital (59)",
)
checar(len(BASE["topicos"]) > 300, f"{len(BASE['topicos'])} topicos extraidos")
checar(
    BASE["concurso"]["data_prova_objetiva"] == "2026-11-01",
    "data da prova objetiva registrada",
)

recorrentes = [t for t in BASE["topicos"] if t["recorrente_2019"]]
checar(len(recorrentes) > 100, f"{len(recorrentes)} topicos cruzados com o edital de 2019")


# ---------------------------------------------------------------------------
print("\n[selecao de topicos por cargo]")

# 302 Oficial Administrativo, nivel medio
t302 = topicos_do_cargo(BASE, "302")
discs = {t["disciplina"] for t in t302}
checar(
    discs == {"lingua_portuguesa", "matematica_raciocinio_logico",
              "conhecimentos_gerais", "legislacao", "conhecimentos_especificos"},
    f"Oficial Administrativo recebe as 5 disciplinas da grade ({len(discs)})",
)
checar(
    all(t["cargo_codigo"] in (None, "302") for t in t302),
    "nenhum conhecimento especifico de outro cargo vazou",
)

# 404 Tecnico em Informatica e medio_tecnico, mas o programa comum e o do medio
t404 = topicos_do_cargo(BASE, "404")
checar(len(t404) > 0, f"Tecnico em Informatica encontra seus topicos ({len(t404)})")
checar(
    any(t["disciplina"] == "conhecimentos_especificos" for t in t404),
    "Tecnico em Informatica tem conhecimentos especificos proprios",
)

# 506 Engenheiro Civil, nivel superior -> usa raciocinio_logico (nao matematica)
t506 = topicos_do_cargo(BASE, "506")
discs506 = {t["disciplina"] for t in t506}
checar(
    "raciocinio_logico" in discs506 and "matematica" not in discs506,
    "Engenheiro Civil usa Raciocinio Logico, sem Matematica separada",
)

# 101 nivel fundamental incompleto nao tem conhecimentos especificos na objetiva
t101 = topicos_do_cargo(BASE, "101")
checar(
    all(t["disciplina"] != "conhecimentos_especificos" for t in t101),
    "Auxiliar Tecnico Operacional nao tem especificos na prova objetiva",
)


# ---------------------------------------------------------------------------
print("\n[repeticao espacada SM-2]")

hoje = date(2026, 7, 25)
e = EstadoTopico(topico_id="x")

sm2(e, 5, hoje)
checar(e.proxima_revisao == (hoje + timedelta(days=1)).isoformat(),
       "1a revisao com nota 5 cai em 1 dia")
checar(e.repeticoes == 1 and e.acertos == 1, "acerto contabilizado")

sm2(e, 4, hoje + timedelta(days=1))
checar(e.intervalo == 3, "2a revisao usa intervalo de 3 dias")

sm2(e, 5, hoje + timedelta(days=4))
checar(e.intervalo == 7, "3a revisao usa intervalo de 7 dias")

sm2(e, 5, hoje + timedelta(days=11))
checar(e.intervalo > 7, f"4a revisao passa a multiplicar pela facilidade ({e.intervalo}d)")

antes = e.facilidade
sm2(e, 0, hoje + timedelta(days=20))
checar(e.repeticoes == 0 and e.intervalo == 1, "errar reinicia a fila de revisao")
checar(e.facilidade < antes, "errar reduz o fator de facilidade")
checar(e.facilidade >= 1.3, "fator de facilidade respeita o piso de 1.3")

# dominio cresce com acertos e evidencia
novo = EstadoTopico(topico_id="y", estudado=True, acertos=1, erros=0)
maduro = EstadoTopico(topico_id="z", estudado=True, acertos=9, erros=1, repeticoes=4)
checar(maduro.dominio > novo.dominio, "dominio cresce com historico consistente")
checar(EstadoTopico("w").dominio == 0.0, "topico nunca estudado tem dominio zero")


# ---------------------------------------------------------------------------
print("\n[geracao do plano]")

inicio = date(2026, 7, 25)
prova = date(2026, 11, 1)
disp = Disponibilidade({"seg": 120, "ter": 120, "qua": 120, "qui": 120,
                        "sex": 90, "sab": 240, "dom": 0})

plano = gerar_plano(BASE, "302", inicio, prova, disp, horizonte_dias=14)

checar(plano["dias_ate_prova"] == 100, f"faltam {plano['dias_ate_prova']} dias para a prova")
checar(len(plano["dias"]) == 14, "horizonte de 14 dias detalhado")

domingos = [d for d in plano["dias"] if date.fromisoformat(d["data"]).weekday() == 6]
checar(
    all(d["minutos_usados"] == 0 for d in domingos),
    "domingo (0 min disponiveis) fica vazio",
)
checar(
    all(d["minutos_usados"] <= d["minutos_disponiveis"] for d in plano["dias"]),
    "nenhum dia estoura o tempo disponivel",
)

primeiro = next(d for d in plano["dias"] if d["minutos_usados"] > 0)
checar(len(primeiro["blocos"]) > 0, "primeiro dia util tem blocos de estudo")
checar(
    primeiro["blocos"][0]["tipo"] == "conteudo",
    "sem revisoes pendentes, o dia comeca com conteudo novo",
)

# a fila respeita prioridade: o primeiro bloco vale mais que o ultimo agendado
prios = [b["prioridade"] for d in plano["dias"] for b in d["blocos"] if b["tipo"] == "conteudo"]
checar(prios == sorted(prios, reverse=True), "conteudo novo entra por prioridade decrescente")

# revisoes aparecem depois que topicos sao concluidos
tem_revisao = any(
    b["tipo"] == "revisao" for d in plano["dias"] for b in d["blocos"]
)
checar(tem_revisao, "revisoes espacadas aparecem nos dias seguintes")

# especificos valem 2 pontos por questao: devem liderar a prioridade
top_disc = primeiro["blocos"][0]["disciplina"]
checar(
    top_disc == "conhecimentos_especificos",
    f"disciplina de maior peso encabeca o plano (achou {top_disc})",
)


print("\n[plano sob restricao de tempo]")

# 30 min por dia nao cobrem o edital inteiro
apertado = Disponibilidade({d: 30 for d in ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]})
plano_apertado = gerar_plano(BASE, "302", inicio, prova, apertado, horizonte_dias=7)
checar(not plano_apertado["cobre_o_edital"], "detecta que o tempo nao cobre o edital")
checar(len(plano_apertado["fora_do_plano"]) > 0,
       f"{len(plano_apertado['fora_do_plano'])} topicos reportados fora do plano")

folgado = Disponibilidade({d: 600 for d in ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]})
plano_folgado = gerar_plano(BASE, "302", inicio, prova, folgado, horizonte_dias=7)
checar(plano_folgado["cobre_o_edital"], "com tempo de sobra, o edital inteiro cabe")

# os topicos cortados sao os de menor prioridade, nunca os de maior peso
cortados = {t["id"] for t in plano_apertado["fora_do_plano"]}
agendados = {
    b["topico_id"] for d in plano_apertado["dias"] for b in d["blocos"]
    if b["tipo"] == "conteudo"
}
checar(not (cortados & agendados), "topico cortado nao aparece agendado")


# ---------------------------------------------------------------------------
print("\n[progresso e projecao de nota]")

vazio = progresso(BASE, "302", {})
checar(vazio["cobertura_geral"] == 0.0, "cobertura inicial e zero")
checar(
    abs(vazio["pontos_projetados"] - 10.0) < 0.01,
    f"sem estudar, a projecao e o chute: 20% de 50 pontos = {vazio['pontos_projetados']}",
)
checar(not vazio["aprovado_na_projecao"], "projecao inicial reprova (corte 25 pts)")

# candidato que domina tudo
todos = topicos_do_cargo(BASE, "302")
dominado = {
    t["id"]: EstadoTopico(topico_id=t["id"], estudado=True, acertos=10, erros=0,
                          repeticoes=5, facilidade=2.6)
    for t in todos
}
cheio = progresso(BASE, "302", dominado)
checar(cheio["cobertura_geral"] == 1.0, "cobertura chega a 100%")
checar(
    cheio["pontos_projetados"] > vazio["pontos_projetados"],
    f"projecao sobe com dominio ({vazio['pontos_projetados']} -> {cheio['pontos_projetados']})",
)
checar(cheio["aprovado_na_projecao"], "com o edital dominado, a projecao aprova")
checar(cheio["pontos_projetados"] <= cheio["total_pontos"],
       "projecao nunca passa do total de pontos da prova")

soma = sum(d["pontos_projetados"] for d in cheio["disciplinas"])
checar(abs(soma - cheio["pontos_projetados"]) < 0.05,
       "pontos por disciplina somam o total projetado")

# risco de eliminacao: o edital elimina quem zera qualquer disciplina
parcial = dict(dominado)
for t in todos:
    if t["disciplina"] == "legislacao":
        parcial[t["id"]] = EstadoTopico(topico_id=t["id"])
risco = progresso(BASE, "302", parcial)
checar(
    risco["disciplinas"] != [] and any(
        d["disciplina"] == "legislacao" and d["cobertura"] == 0.0
        for d in risco["disciplinas"]
    ),
    "disciplina abandonada aparece com cobertura zero",
)


# ---------------------------------------------------------------------------
print("\n[fila de revisoes]")

estados = {
    "a": EstadoTopico("a", proxima_revisao="2026-07-20", estudado=True),
    "b": EstadoTopico("b", proxima_revisao="2026-07-25", estudado=True),
    "c": EstadoTopico("c", proxima_revisao="2026-08-30", estudado=True),
}
fila = proximas_revisoes(estados, date(2026, 7, 25))
checar([e["topico_id"] for e in fila] == ["a", "b"],
       "so entram revisoes vencidas ou do dia, mais atrasada primeiro")


print("\n[serializacao]")

bruto = {"t1": {"repeticoes": 2, "facilidade": 2.4, "estudado": True, "lixo": 1}}
recon = estados_de_dict(bruto)
checar(recon["t1"].repeticoes == 2 and recon["t1"].estudado,
       "estados voltam do Supabase ignorando campos desconhecidos")

checar(custo_minutos(todos[0]) >= 20, "custo estimado de um topico e plausivel")


# ---------------------------------------------------------------------------
print()
if falhas:
    print(f"{len(falhas)} teste(s) falharam:")
    for f in falhas:
        print(f"  - {f}")
    sys.exit(1)
print("todos os testes passaram")
