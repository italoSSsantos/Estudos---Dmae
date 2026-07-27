"""
Motor de estudos do concurso DMAE Uberlandia (Edital 01/2026 - FUNDEP).

Responsabilidades:

  1. Priorizar topicos do edital cruzando peso na prova, recorrencia historica
     (edital 2019, mesma banca) e o desempenho pessoal do candidato.
  2. Distribuir automaticamente o conteudo no tempo disponivel ate a prova.
  3. Agendar revisoes por repeticao espacada (SM-2 adaptado).
  4. Projetar nota e diagnosticar risco de eliminacao por zerar disciplina.

Escrito em Python puro (somente stdlib) porque roda nos dois ambientes:
  - no navegador, dentro do Pyodide (e o motor do estudos.html)
  - no terminal, via engine/cli.py
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from datetime import date, timedelta

# ---------------------------------------------------------------------------
# Parametros do motor
# ---------------------------------------------------------------------------

#: minutos base para a primeira passada em um topico, por disciplina
CUSTO_BASE = {
    "lingua_portuguesa": 35,
    "matematica": 45,
    "matematica_raciocinio_logico": 45,
    "raciocinio_logico": 45,
    "conhecimentos_gerais": 25,
    "legislacao": 40,
    "conhecimentos_especificos": 50,
}
CUSTO_PADRAO = 40

#: fatia do tempo diario reservada a cada modalidade
FATIA_REVISAO = 0.30      # revisoes vencidas (SM-2)
FATIA_QUESTOES = 0.20     # resolucao de questoes do que ja foi visto
# o restante (0.50) vai para conteudo novo

DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]

#: intervalos iniciais de revisao, em dias (antes do SM-2 assumir)
INTERVALOS_INICIAIS = [1, 3, 7]

QUALIDADE_MIN = 0
QUALIDADE_MAX = 5
#: a partir de qual qualidade a revisao conta como acerto
QUALIDADE_ACERTO = 3


# ---------------------------------------------------------------------------
# Estado de aprendizado por topico
# ---------------------------------------------------------------------------

@dataclass
class EstadoTopico:
    """Progresso do candidato em um topico. Espelha a tabela `topic_progress`."""

    topico_id: str
    #: numero de revisoes bem-sucedidas consecutivas
    repeticoes: int = 0
    #: fator de facilidade do SM-2
    facilidade: float = 2.5
    #: intervalo atual, em dias
    intervalo: int = 0
    #: data da proxima revisao (ISO); None = nunca estudado
    proxima_revisao: str | None = None
    #: primeira passada concluida
    estudado: bool = False
    acertos: int = 0
    erros: int = 0
    minutos_estudados: int = 0

    @property
    def tentativas(self) -> int:
        return self.acertos + self.erros

    @property
    def dominio(self) -> float:
        """
        Estimativa 0..1 de quanto o candidato domina o topico.

        Combina taxa de acerto com quantidade de evidencia: quem acertou 1 de 1
        nao domina tanto quanto quem acertou 9 de 10. Usamos um estimador de
        Laplace suavizado, ponderado pelo avanco nas revisoes espacadas.
        """
        if not self.estudado:
            return 0.0
        taxa = (self.acertos + 1) / (self.tentativas + 2)
        # confianca cresce com o numero de tentativas (satura por volta de 10)
        confianca = 1 - math.exp(-self.tentativas / 5)
        # revisoes consecutivas tambem indicam retencao
        retencao = min(self.repeticoes / 4, 1.0)
        base = 0.35 + 0.65 * taxa  # so ter estudado ja vale algo
        return round(min(base * (0.45 + 0.55 * max(confianca, retencao)), 1.0), 4)


def sm2(estado: EstadoTopico, qualidade: int, hoje: date) -> EstadoTopico:
    """
    Atualiza o agendamento de revisao (SM-2 de Piotr Wozniak, adaptado).

    `qualidade` vai de 0 (branco total) a 5 (resposta imediata e correta).
    Abaixo de 3 o topico volta para o inicio da fila.
    """
    q = max(QUALIDADE_MIN, min(QUALIDADE_MAX, int(qualidade)))

    if q >= QUALIDADE_ACERTO:
        estado.acertos += 1
        if estado.repeticoes < len(INTERVALOS_INICIAIS):
            intervalo = INTERVALOS_INICIAIS[estado.repeticoes]
        else:
            intervalo = max(1, round(estado.intervalo * estado.facilidade))
        estado.repeticoes += 1
    else:
        estado.erros += 1
        estado.repeticoes = 0
        intervalo = 1

    # ajuste do fator de facilidade
    estado.facilidade = max(
        1.3, estado.facilidade + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    )
    estado.intervalo = intervalo
    estado.proxima_revisao = (hoje + timedelta(days=intervalo)).isoformat()
    estado.estudado = True
    return estado


# ---------------------------------------------------------------------------
# Priorizacao
# ---------------------------------------------------------------------------

def topicos_do_cargo(base: dict, cargo_codigo: str) -> list[dict]:
    """Topicos que caem para um cargo: as disciplinas comuns do seu nivel de
    conteudo + os conhecimentos especificos daquele cargo."""
    cargo = next(c for c in base["cargos"] if c["codigo"] == cargo_codigo)
    nivel = cargo["nivel_conteudo"]
    disciplinas = set(cargo["grade"].keys())

    saida = []
    for t in base["topicos"]:
        if t["nivel"] != nivel or not t["folha"]:
            continue
        if t["disciplina"] not in disciplinas:
            continue
        if t["disciplina"] == "conhecimentos_especificos":
            if t["cargo_codigo"] != cargo_codigo:
                continue
        elif t["cargo_codigo"] is not None:
            continue
        saida.append(t)
    return saida


def custo_minutos(topico: dict) -> int:
    """Estimativa de quanto tempo a primeira passada no topico exige."""
    base = CUSTO_BASE.get(topico["disciplina"], CUSTO_PADRAO)
    # topicos com enunciado longo no edital costumam ser mais densos
    extra = min(len(topico["texto"]) // 120, 4) * 5
    return base + extra


def peso_edital(topico: dict, cargo: dict, n_por_disciplina: dict[str, int]) -> float:
    """Pontos que o topico representa na prova (pontos da disciplina / nº de
    topicos daquela disciplina)."""
    grade = cargo["grade"].get(topico["disciplina"])
    if not grade:
        return 0.0
    n = max(n_por_disciplina.get(topico["disciplina"], 1), 1)
    return grade["pontos"] / n


def prioridade(topico: dict, cargo: dict, estado: EstadoTopico,
               n_por_disciplina: dict[str, int]) -> float:
    """
    Quanto vale investir tempo neste topico agora.

    Cresce com o peso na prova e com a recorrencia historica; cai conforme o
    candidato domina o assunto.
    """
    peso = peso_edital(topico, cargo, n_por_disciplina)
    hist = 1 + 0.6 * float(topico.get("peso_historico") or 0.0)
    lacuna = 1 - estado.dominio
    return peso * hist * lacuna


# ---------------------------------------------------------------------------
# Distribuicao no tempo disponivel
# ---------------------------------------------------------------------------

@dataclass
class Disponibilidade:
    """Minutos que o candidato consegue estudar em cada dia da semana."""

    minutos_por_dia: dict[str, int] = field(
        default_factory=lambda: {d: 120 for d in DIAS_SEMANA}
    )

    def minutos(self, dia: date) -> int:
        return max(0, int(self.minutos_por_dia.get(DIAS_SEMANA[dia.weekday()], 0)))

    def total_ate(self, inicio: date, fim: date) -> int:
        total, d = 0, inicio
        while d <= fim:
            total += self.minutos(d)
            d += timedelta(days=1)
        return total


@dataclass
class BlocoEstudo:
    tipo: str            # "conteudo" | "revisao" | "questoes"
    topico_id: str
    titulo: str
    disciplina: str
    minutos: int
    prioridade: float
    recorrente: bool


@dataclass
class DiaPlano:
    data: str
    minutos_disponiveis: int
    blocos: list[BlocoEstudo] = field(default_factory=list)

    @property
    def minutos_usados(self) -> int:
        return sum(b.minutos for b in self.blocos)


def gerar_plano(
    base: dict,
    cargo_codigo: str,
    inicio: date,
    fim: date,
    disponibilidade: Disponibilidade,
    estados: dict[str, EstadoTopico] | None = None,
    horizonte_dias: int = 28,
) -> dict:
    """
    Monta o cronograma dia a dia ate a prova.

    Estrategia:
      - reserva FATIA_REVISAO do dia para revisoes vencidas (SM-2);
      - reserva FATIA_QUESTOES para praticar o que ja foi estudado;
      - o restante recebe conteudo novo, em ordem de prioridade;
      - se o tempo total nao cobre o edital, os topicos de menor prioridade
        ficam de fora e sao reportados em `fora_do_plano` — melhor cortar o que
        vale menos ponto do que estourar o prazo.

    `horizonte_dias` limita quantos dias sao detalhados de uma vez (o plano e
    replanejado conforme o desempenho real muda as prioridades).
    """
    estados = dict(estados or {})
    cargo = next(c for c in base["cargos"] if c["codigo"] == cargo_codigo)
    topicos = topicos_do_cargo(base, cargo_codigo)

    n_por_disciplina: dict[str, int] = {}
    for t in topicos:
        n_por_disciplina[t["disciplina"]] = n_por_disciplina.get(t["disciplina"], 0) + 1

    def estado_de(tid: str) -> EstadoTopico:
        if tid not in estados:
            estados[tid] = EstadoTopico(topico_id=tid)
        return estados[tid]

    # --- fila de conteudo novo, por prioridade decrescente ------------------
    pendentes = [t for t in topicos if not estado_de(t["id"]).estudado]
    pendentes.sort(
        key=lambda t: prioridade(t, cargo, estado_de(t["id"]), n_por_disciplina),
        reverse=True,
    )

    # --- capacidade total ate a prova --------------------------------------
    minutos_totais = disponibilidade.total_ate(inicio, fim)
    minutos_conteudo = int(minutos_totais * (1 - FATIA_REVISAO - FATIA_QUESTOES))

    cabe: list[dict] = []
    fora: list[dict] = []
    acumulado = 0
    for t in pendentes:
        c = custo_minutos(t)
        if acumulado + c <= minutos_conteudo:
            cabe.append(t)
            acumulado += c
        else:
            fora.append(t)

    # --- distribuicao dia a dia --------------------------------------------
    fila_conteudo = list(cabe)
    dias: list[DiaPlano] = []
    d = inicio
    limite = min(fim, inicio + timedelta(days=horizonte_dias - 1))
    por_id = {t["id"]: t for t in topicos}

    while d <= limite:
        disp = disponibilidade.minutos(d)
        dia = DiaPlano(data=d.isoformat(), minutos_disponiveis=disp)
        if disp <= 0:
            dias.append(dia)
            d += timedelta(days=1)
            continue

        orc_revisao = int(disp * FATIA_REVISAO)
        orc_questoes = int(disp * FATIA_QUESTOES)
        orc_conteudo = disp - orc_revisao - orc_questoes

        # 1) revisoes vencidas ate esta data
        vencidas = [
            e for e in estados.values()
            if e.proxima_revisao and e.proxima_revisao <= d.isoformat()
            and e.topico_id in por_id
        ]
        vencidas.sort(key=lambda e: (e.proxima_revisao or "", -e.facilidade))
        for e in vencidas:
            if orc_revisao < 10:
                break
            t = por_id[e.topico_id]
            minutos = min(orc_revisao, max(10, custo_minutos(t) // 3))
            dia.blocos.append(BlocoEstudo(
                tipo="revisao",
                topico_id=t["id"],
                titulo=t["caminho"] or t["texto"],
                disciplina=t["disciplina"],
                minutos=minutos,
                prioridade=round(prioridade(t, cargo, e, n_por_disciplina), 3),
                recorrente=bool(t.get("recorrente_2019")),
            ))
            orc_revisao -= minutos
            # agenda a proxima revisao assumindo desempenho mediano;
            # o valor real e recalculado quando o candidato registra a revisao
            e.proxima_revisao = (d + timedelta(days=max(1, e.intervalo or 1))).isoformat()

        # sobra da revisao volta para conteudo
        orc_conteudo += orc_revisao

        # 2) conteudo novo
        while fila_conteudo and orc_conteudo >= 15:
            t = fila_conteudo[0]
            custo = custo_minutos(t)
            minutos = min(custo, orc_conteudo)
            if minutos < 15:
                break
            e = estado_de(t["id"])
            dia.blocos.append(BlocoEstudo(
                tipo="conteudo",
                topico_id=t["id"],
                titulo=t["caminho"] or t["texto"],
                disciplina=t["disciplina"],
                minutos=minutos,
                prioridade=round(prioridade(t, cargo, e, n_por_disciplina), 3),
                recorrente=bool(t.get("recorrente_2019")),
            ))
            orc_conteudo -= minutos
            if minutos >= custo:
                fila_conteudo.pop(0)
                # primeira revisao entra no dia seguinte
                e.proxima_revisao = (d + timedelta(days=INTERVALOS_INICIAIS[0])).isoformat()
            else:
                break  # topico continua amanha

        # 3) questoes sobre o que ja foi estudado
        if orc_questoes >= 15:
            vistos = [
                t for t in topicos
                if estado_de(t["id"]).estudado or t["id"] not in {x["id"] for x in fila_conteudo}
            ]
            vistos.sort(
                key=lambda t: prioridade(t, cargo, estado_de(t["id"]), n_por_disciplina),
                reverse=True,
            )
            if vistos:
                t = vistos[0]
                dia.blocos.append(BlocoEstudo(
                    tipo="questoes",
                    topico_id=t["id"],
                    titulo=t["caminho"] or t["texto"],
                    disciplina=t["disciplina"],
                    minutos=orc_questoes,
                    prioridade=round(
                        prioridade(t, cargo, estado_de(t["id"]), n_por_disciplina), 3
                    ),
                    recorrente=bool(t.get("recorrente_2019")),
                ))

        dias.append(dia)
        d += timedelta(days=1)

    dias_ate_prova = (fim - inicio).days + 1
    return {
        "cargo": cargo,
        "inicio": inicio.isoformat(),
        "prova": fim.isoformat(),
        "dias_ate_prova": dias_ate_prova,
        "minutos_disponiveis_total": minutos_totais,
        "minutos_necessarios_conteudo": sum(custo_minutos(t) for t in pendentes),
        "cobre_o_edital": not fora,
        "dias": [
            {
                "data": dia.data,
                "minutos_disponiveis": dia.minutos_disponiveis,
                "minutos_usados": dia.minutos_usados,
                "blocos": [asdict(b) for b in dia.blocos],
            }
            for dia in dias
        ],
        "fora_do_plano": [
            {"id": t["id"], "disciplina": t["disciplina"], "texto": t["texto"]}
            for t in fora
        ],
        "estados": {k: asdict(v) for k, v in estados.items()},
    }


# ---------------------------------------------------------------------------
# Progresso, projecao de nota e diagnostico
# ---------------------------------------------------------------------------

def progresso(base: dict, cargo_codigo: str,
              estados: dict[str, EstadoTopico]) -> dict:
    """Cobertura do edital e projecao de desempenho por disciplina."""
    cargo = next(c for c in base["cargos"] if c["codigo"] == cargo_codigo)
    topicos = topicos_do_cargo(base, cargo_codigo)

    por_disc: dict[str, list[dict]] = {}
    for t in topicos:
        por_disc.setdefault(t["disciplina"], []).append(t)

    disciplinas = []
    pontos_projetados = 0.0
    risco_zerar = []

    for disc, itens in sorted(por_disc.items()):
        grade = cargo["grade"].get(disc)
        if not grade:
            continue
        estudados = sum(1 for t in itens if estados.get(t["id"], EstadoTopico(t["id"])).estudado)
        dominios = [estados.get(t["id"], EstadoTopico(t["id"])).dominio for t in itens]
        dominio_medio = sum(dominios) / len(dominios) if dominios else 0.0

        # projecao simples: acerto esperado = 20% (chute em 5 alternativas) +
        # 80% * dominio medio. A FUNDEP usa 5 alternativas por questao.
        taxa = 0.20 + 0.80 * dominio_medio
        acertos_esperados = grade["questoes"] * taxa
        pontos = acertos_esperados * grade["pontos_por_questao"]
        pontos_projetados += pontos

        if acertos_esperados < 1.0:
            risco_zerar.append(disc)

        disciplinas.append({
            "disciplina": disc,
            "topicos": len(itens),
            "topicos_estudados": estudados,
            "cobertura": round(estudados / len(itens), 4) if itens else 0.0,
            "dominio_medio": round(dominio_medio, 4),
            "questoes_na_prova": grade["questoes"],
            "pontos_na_prova": grade["pontos"],
            "acertos_esperados": round(acertos_esperados, 2),
            "pontos_projetados": round(pontos, 2),
        })

    total_topicos = len(topicos)
    estudados_total = sum(
        1 for t in topicos if estados.get(t["id"], EstadoTopico(t["id"])).estudado
    )

    return {
        "cargo": cargo["nome"],
        "topicos_total": total_topicos,
        "topicos_estudados": estudados_total,
        "cobertura_geral": round(estudados_total / total_topicos, 4) if total_topicos else 0.0,
        "pontos_projetados": round(pontos_projetados, 2),
        "pontos_minimos": cargo["pontos_minimos"],
        "total_pontos": cargo["total_pontos"],
        "aprovado_na_projecao": pontos_projetados >= cargo["pontos_minimos"] and not risco_zerar,
        "risco_zerar_disciplina": risco_zerar,
        "disciplinas": disciplinas,
    }


def proximas_revisoes(estados: dict[str, EstadoTopico], hoje: date,
                      limite: int = 50) -> list[dict]:
    """Fila de revisoes vencidas ou do dia, mais urgentes primeiro."""
    fila = [
        e for e in estados.values()
        if e.proxima_revisao and e.proxima_revisao <= hoje.isoformat()
    ]
    fila.sort(key=lambda e: (e.proxima_revisao or "", -e.facilidade))
    return [asdict(e) for e in fila[:limite]]


def carregar_base(caminho_ou_texto: str) -> dict:
    """Aceita um caminho de arquivo ou o proprio JSON (usado pelo Pyodide)."""
    texto = caminho_ou_texto.strip()
    if texto.startswith("{"):
        return json.loads(texto)
    with open(caminho_ou_texto, encoding="utf-8") as fh:
        return json.load(fh)


def estados_de_dict(bruto: dict) -> dict[str, EstadoTopico]:
    """Reconstroi estados vindos do Supabase/localStorage."""
    saida: dict[str, EstadoTopico] = {}
    for tid, d in (bruto or {}).items():
        campos = {k: v for k, v in (d or {}).items()
                  if k in EstadoTopico.__dataclass_fields__}
        campos["topico_id"] = tid
        saida[tid] = EstadoTopico(**campos)
    return saida
