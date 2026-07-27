"""
Superficie de API do motor para o navegador (Pyodide).

Todas as funcoes recebem e devolvem JSON como string, para atravessar a fronteira
JS <-> Python sem depender de conversao automatica de tipos.

O estudos.html carrega este modulo junto com planner.py e chama:

    motor.plano(json)      -> cronograma dia a dia
    motor.progresso(json)  -> cobertura, projecao de nota e risco por disciplina
    motor.revisar(json)    -> aplica SM-2 a uma revisao concluida
    motor.revisoes(json)   -> fila de revisoes vencidas
    motor.catalogo(json)   -> topicos de um cargo, ja ordenados por prioridade
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date

import planner as P

_BASE: dict = {}


def _hoje(cfg: dict) -> date:
    return date.fromisoformat(cfg["hoje"]) if cfg.get("hoje") else date.today()


def _disponibilidade(cfg: dict) -> P.Disponibilidade:
    mpd = cfg.get("minutos_por_dia") or {}
    return P.Disponibilidade({d: int(mpd.get(d, 0)) for d in P.DIAS_SEMANA})


def carregar(base_json: str) -> str:
    """Carrega o catalogo do edital uma unica vez."""
    global _BASE
    _BASE = json.loads(base_json)
    return json.dumps({
        "cargos": len(_BASE["cargos"]),
        "topicos": len(_BASE["topicos"]),
        "concurso": _BASE["concurso"],
    })


def plano(cfg_json: str) -> str:
    cfg = json.loads(cfg_json)
    resultado = P.gerar_plano(
        _BASE,
        cfg["cargo"],
        _hoje(cfg),
        date.fromisoformat(cfg.get("data_prova") or _BASE["concurso"]["data_prova_objetiva"]),
        _disponibilidade(cfg),
        P.estados_de_dict(cfg.get("estados")),
        horizonte_dias=int(cfg.get("horizonte", 28)),
    )
    return json.dumps(resultado, ensure_ascii=False)


def progresso(cfg_json: str) -> str:
    cfg = json.loads(cfg_json)
    return json.dumps(
        P.progresso(_BASE, cfg["cargo"], P.estados_de_dict(cfg.get("estados"))),
        ensure_ascii=False,
    )


def revisar(cfg_json: str) -> str:
    """
    Registra uma revisao concluida e devolve o estado atualizado.

    cfg = {topico_id, qualidade (0..5), minutos, estado?, hoje?}
    """
    cfg = json.loads(cfg_json)
    estados = P.estados_de_dict({cfg["topico_id"]: cfg.get("estado") or {}})
    estado = estados[cfg["topico_id"]]
    estado.minutos_estudados += int(cfg.get("minutos", 0))
    P.sm2(estado, int(cfg["qualidade"]), _hoje(cfg))
    d = asdict(estado)
    d["dominio"] = estado.dominio
    return json.dumps(d, ensure_ascii=False)


def revisoes(cfg_json: str) -> str:
    cfg = json.loads(cfg_json)
    estados = P.estados_de_dict(cfg.get("estados"))
    return json.dumps(P.proximas_revisoes(estados, _hoje(cfg)), ensure_ascii=False)


def catalogo(cfg_json: str) -> str:
    """Todos os topicos do cargo, com prioridade e dominio atual."""
    cfg = json.loads(cfg_json)
    cargo = next(c for c in _BASE["cargos"] if c["codigo"] == cfg["cargo"])
    topicos = P.topicos_do_cargo(_BASE, cfg["cargo"])
    estados = P.estados_de_dict(cfg.get("estados"))

    n_por_disciplina: dict[str, int] = {}
    for t in topicos:
        n_por_disciplina[t["disciplina"]] = n_por_disciplina.get(t["disciplina"], 0) + 1

    saida = []
    for t in topicos:
        e = estados.get(t["id"]) or P.EstadoTopico(topico_id=t["id"])
        saida.append({
            **t,
            "prioridade": round(P.prioridade(t, cargo, e, n_por_disciplina), 4),
            "custo_minutos": P.custo_minutos(t),
            "dominio": e.dominio,
            "estudado": e.estudado,
            "proxima_revisao": e.proxima_revisao,
            "acertos": e.acertos,
            "erros": e.erros,
        })
    saida.sort(key=lambda t: t["prioridade"], reverse=True)
    return json.dumps({"cargo": cargo, "topicos": saida}, ensure_ascii=False)
