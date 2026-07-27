"""
Extrator do conteudo programatico dos editais do DMAE Uberlandia.

Le os PDFs oficiais (edital 01/2026 consolidado e edital 01/2019, ambos FUNDEP)
e produz uma base estruturada com:

  - cargos, nivel, vagas e estrutura da prova objetiva
  - topicos do conteudo programatico por disciplina
  - cruzamento historico: topicos que reaparecem em 2026 vindos de 2019

Uso:
    python engine/parse_edital.py --pdf-2026 <arquivo> --pdf-2019 <arquivo> \
        --out data/base_dmae.json
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Estrutura oficial da prova (Anexo III do Edital 01/2026)
# ---------------------------------------------------------------------------

NIVEIS = {
    "fundamental_incompleto": "Ensino Fundamental Incompleto",
    "fundamental_completo": "Ensino Fundamental Completo",
    "medio": "Ensino Médio",
    "medio_tecnico": "Ensino Médio Técnico",
    "superior": "Ensino Superior",
}

# disciplina -> (n_questoes, pontos_por_questao)
GRADE_PROVA = {
    "fundamental_incompleto": {
        "lingua_portuguesa": (10, 1),
        "matematica": (10, 1),
        "conhecimentos_gerais": (10, 1),
    },
    "fundamental_completo": {
        "lingua_portuguesa": (10, 1),
        "matematica": (10, 1),
        "conhecimentos_gerais": (10, 1),
    },
    "medio": {
        "lingua_portuguesa": (10, 1),
        "matematica_raciocinio_logico": (10, 1),
        "conhecimentos_gerais": (5, 1),
        "legislacao": (5, 1),
        "conhecimentos_especificos": (10, 2),
    },
    "medio_tecnico": {
        "lingua_portuguesa": (10, 1),
        "matematica_raciocinio_logico": (10, 1),
        "conhecimentos_gerais": (5, 1),
        "legislacao": (5, 1),
        "conhecimentos_especificos": (10, 2),
    },
    "superior": {
        "lingua_portuguesa": (10, 1),
        "raciocinio_logico": (10, 1),
        "conhecimentos_gerais": (5, 1),
        "legislacao": (5, 1),
        "conhecimentos_especificos": (10, 2),
    },
}

# nivel -> (total_questoes, total_pontos, pontos_minimos_aprovacao)
CORTE = {
    "fundamental_incompleto": (30, 30, 15),
    "fundamental_completo": (30, 30, 15),
    "medio": (40, 50, 25),
    "medio_tecnico": (40, 50, 25),
    "superior": (40, 50, 30),
}

# codigo, nome, nivel, vagas, extras
CARGOS = [
    ("101", "Auxiliar Técnico Operacional", "fundamental_incompleto", 10, ["prova_pratica"]),
    ("201", "Agente de Saneamento em Obras", "fundamental_completo", 10, ["prova_pratica"]),
    ("202", "Eletricista Industrial", "fundamental_completo", 1, ["prova_pratica"]),
    ("203", "Hidrometrista", "fundamental_completo", 1, []),
    ("204", "Mecânico de Autos", "fundamental_completo", 1, ["prova_pratica"]),
    ("205", "Mecânico Industrial", "fundamental_completo", 1, ["prova_pratica"]),
    ("206", "Motorista", "fundamental_completo", 1, []),
    ("207", "Operador de Bombas", "fundamental_completo", 1, []),
    ("208", "Operador de Máquinas Automotivas", "fundamental_completo", 1, ["prova_pratica"]),
    ("209", "Soldador Industrial", "fundamental_completo", 1, ["prova_pratica"]),
    ("301", "Agente Comercial", "medio", 5, ["taf"]),
    ("302", "Oficial Administrativo", "medio", 10, []),
    ("401", "Desenhista", "medio_tecnico", 1, []),
    ("402", "Fiscal de Obras do Saneamento", "medio_tecnico", 1, []),
    ("403", "Técnico de Operações de ETAS e ETES", "medio_tecnico", 1, []),
    ("404", "Técnico em Informática", "medio_tecnico", 1, []),
    ("405", "Técnico em Meio Ambiente", "medio_tecnico", 1, []),
    ("501", "Assistente Social", "superior", 1, ["redacao"]),
    ("502", "Biólogo", "superior", 1, ["redacao"]),
    ("503", "Contador", "superior", 1, ["redacao"]),
    ("504", "Economista", "superior", 1, ["redacao"]),
    ("505", "Engenheiro Ambiental", "superior", 1, ["redacao"]),
    ("506", "Engenheiro Civil", "superior", 1, ["redacao"]),
    ("507", "Engenheiro Eletricista", "superior", 1, ["redacao"]),
    ("508", "Engenheiro de Segurança do Trabalho", "superior", 1, ["redacao"]),
    ("509", "Engenheiro Químico", "superior", 1, ["redacao"]),
    ("510", "Psicólogo", "superior", 1, ["redacao"]),
    ("511", "Químico", "superior", 1, ["redacao"]),
]

# Cabecalhos de disciplina comum, como aparecem no PDF -> slug interno
DISCIPLINAS_COMUNS = {
    "LINGUA PORTUGUESA": "lingua_portuguesa",
    "MATEMATICA": "matematica",
    "MATEMATICA E RACIOCINIO LOGICO": "matematica_raciocinio_logico",
    "RACIOCINIO LOGICO": "raciocinio_logico",
    "CONHECIMENTOS GERAIS": "conhecimentos_gerais",
    "LEGISLACAO": "legislacao",
    "ATUALIDADES": "conhecimentos_gerais",  # nome usado no edital de 2019
}

NIVEL_HEADERS = {
    "ENSINO FUNDAMENTAL INCOMPLETO": "fundamental_incompleto",
    "NIVEL FUNDAMENTAL INCOMPLETO": "fundamental_incompleto",
    "ENSINO FUNDAMENTAL COMPLETO": "fundamental_completo",
    "NIVEL FUNDAMENTAL COMPLETO": "fundamental_completo",
    "ENSINO MEDIO E MEDIO TECNICO": "medio",
    "NIVEL MEDIO E MEDIO TECNICO": "medio",
    "ENSINO SUPERIOR": "superior",
    "NIVEL SUPERIOR": "superior",
}

STOPWORDS = {
    "de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "em", "no", "na",
    "nos", "nas", "para", "por", "com", "sem", "ao", "aos", "um", "uma", "sobre",
    "seus", "suas", "seu", "sua", "que", "the", "of",
}


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------

def strip_accents(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    )


def norm_header(s: str) -> str:
    """Normaliza um cabeçalho para comparação: sem acento, maiúsculo, sem pontuação."""
    s = strip_accents(s).upper()
    s = re.sub(r"^\d{3}\s*[-–]\s*", "", s)          # "302 - OFICIAL ADMIN"
    s = re.sub(r"^CONHECIMENTOS ESPECIFICOS\s*:?\s*", "", s)
    s = re.sub(r"\(.*?\)", " ", s)                    # "(TODOS OS CARGOS)"
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def slug(s: str) -> str:
    s = strip_accents(s).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def keywords(texto: str) -> set[str]:
    """Conjunto de palavras significativas — base do cruzamento entre editais."""
    palavras = re.findall(r"[a-zA-ZÀ-ÿ]{3,}", strip_accents(texto).lower())
    return {p for p in palavras if p not in STOPWORDS}


def juntar(acumulado: str, linha: str) -> str:
    """
    Concatena a continuacao de uma linha do PDF.

    O edital nao usa hifenizacao silabica: toda linha terminada em hifen quebra
    uma palavra composta ("contabil-financeiros", "etnico-raciais",
    "ar-condicionado") ou uma URL. Entao o hifen e preservado e apenas o espaco
    da juncao e suprimido — com espaco sairia "contabil- financeiros".
    """
    acumulado = acumulado.rstrip()
    if acumulado.endswith("-") and not acumulado.endswith("--"):
        return acumulado + linha.lstrip()
    return (acumulado + " " + linha).strip()


def is_header_line(s: str) -> bool:
    """Linha inteiramente em caixa alta (cabeçalho de seção)."""
    letras = [c for c in s if c.isalpha()]
    return bool(letras) and all(c.isupper() for c in letras) and len(s) < 120


def is_noise(s: str) -> bool:
    return (
        not s
        or s.startswith("=====")
        or s.startswith("DEPARTAMENTO MUNICIPAL")
        or "EDITAL DO CONCURSO" in s
        or re.fullmatch(r"[\d\s.\-–|]*", s) is not None
    )


# ---------------------------------------------------------------------------
# Extração
# ---------------------------------------------------------------------------

@dataclass
class Topico:
    numero: int          # indice sequencial dentro do bloco (id estavel)
    codigo: str          # numeracao do edital: "1", "1.11", "" (programa em prosa)
    texto: str
    disciplina: str
    nivel: str
    cargo_codigo: str | None = None
    folha: bool = True   # False quando o item apenas titula subitens
    caminho: str = ""    # "Logica Proposicional > Equivalencias logicas"


@dataclass
class Bloco:
    """Um bloco = uma disciplina dentro de um nível (ou de um cargo específico).

    Os dois editais escrevem o programa de formas diferentes:
      - 2026: itens numerados ("1. Leitura, compreensao de textos. ...")
      - 2019: um paragrafo corrido sob o cabecalho "PROGRAMA"
    Guardamos as linhas cruas e decidimos o formato em `topicos()`.
    """
    nivel: str
    disciplina: str
    cargo_nome: str | None
    linhas: list[str] = field(default_factory=list)

    # "1." / "1.1." / "2.8)" — a numeracao pode ser hierarquica
    RE_ITEM = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)[.)]\s+(.*)$")

    def topicos(self) -> list[tuple[str, str]]:
        """Retorna [(codigo, texto)]; codigo vazio quando o programa e em prosa."""
        if any(self.RE_ITEM.match(l) for l in self.linhas):
            return self._topicos_numerados()
        return self._topicos_em_prosa()

    def _topicos_numerados(self) -> list[tuple[str, str]]:
        itens: list[list[str]] = []
        for linha in self.linhas:
            m = self.RE_ITEM.match(linha)
            if m:
                itens.append([m.group(1), m.group(2).strip()])
            elif itens:
                # continuacao do item anterior (quebra de linha do PDF)
                itens[-1][1] = juntar(itens[-1][1], linha)
        return [(c, t) for c, t in itens]

    def _topicos_em_prosa(self) -> list[tuple[str, str]]:
        texto = ""
        for linha in self.linhas:
            texto = juntar(texto, linha) if texto else linha.strip()
        texto = re.sub(r"\s+", " ", texto).strip()
        if not texto:
            return []
        # quebra em frases: ponto/ponto-e-virgula seguido de maiuscula
        partes = re.split(r"(?<=[.;])\s+(?=[A-ZÀ-Ú])", texto)
        return [("", p.strip()) for p in partes if len(p.strip()) >= 12]


def pdf_to_text(pdf_path: Path) -> str:
    import fitz  # PyMuPDF

    doc = fitz.open(pdf_path)
    partes = []
    for i, page in enumerate(doc):
        partes.append(f"===== PAGINA {i + 1} =====")
        partes.append(page.get_text())
    doc.close()
    return "\n".join(partes)


def nomes_de_cargo() -> dict[str, str]:
    """Cabeçalho normalizado -> nome canônico do cargo."""
    mapa = {norm_header(nome): nome for _, nome, _, _, _ in CARGOS}
    # variações encontradas nos PDFs
    mapa["FISCAL DE OBRAS DE SANEAMENTO"] = "Fiscal de Obras do Saneamento"
    mapa["TECNICO DE OPERACAO DE ETAS E ETES"] = "Tecnico de Operacoes de ETAS e ETES"
    mapa["TECNICO DE OPERACOES DE ETAS E ETES"] = "Tecnico de Operacoes de ETAS e ETES"
    mapa["AGENTE DO SANEAMENTO EM OBRAS"] = "Agente de Saneamento em Obras"
    return mapa


def limites_do_anexo(linhas: list[str], anexo: str) -> tuple[int, int]:
    """
    Localiza o anexo de conteudos programaticos.

    Nao basta procurar "ANEXO IV": o corpo do edital cita o anexo varias vezes
    antes dele existir de fato. Exigimos o cabecalho real — a linha comeca com
    "ANEXO <N>" e ela (ou a linha seguinte) fala em "CONTEUDOS PROGRAMATICOS".
    O bloco termina no proximo cabecalho "ANEXO ...".
    """
    alvo = strip_accents(anexo).upper()
    candidatos: list[tuple[int, int]] = []

    for i, linha in enumerate(linhas):
        s = strip_accents(linha).upper().strip()
        if not s.startswith(alvo):
            continue
        contexto = " ".join(strip_accents(x).upper() for x in linhas[i:i + 4])
        if "CONTEUDO" not in contexto or "PROGRAMATIC" not in contexto:
            continue

        start = i + 1
        end = len(linhas)
        for j in range(start, len(linhas)):
            t = strip_accents(linhas[j]).upper().strip()
            if re.match(r"^ANEXO [IVX]+\b", t):
                end = j
                break
        candidatos.append((start, end))

    if not candidatos:
        raise ValueError(f"cabecalho de {anexo} (conteudos programaticos) nao encontrado")

    # o edital cita o anexo no sumario antes de apresenta-lo; o bloco real e o
    # mais extenso ate o proximo cabecalho "ANEXO ..."
    return max(candidatos, key=lambda p: p[1] - p[0])


def extrair_blocos(texto: str, inicio_marcador: str) -> list[Bloco]:
    """Percorre o anexo de conteúdos programáticos e agrupa tópicos por bloco."""
    linhas = texto.split("\n")
    start, end = limites_do_anexo(linhas, inicio_marcador)
    linhas = linhas[:end]

    cargos_map = nomes_de_cargo()
    blocos: list[Bloco] = []
    nivel_atual = None
    atual: Bloco | None = None
    coletando = False  # False enquanto estamos dentro de REFERENCIAS

    for linha in linhas[start:]:
        s = linha.strip()
        if is_noise(s):
            continue

        head = norm_header(s)

        # --- troca de nível -------------------------------------------------
        if head in NIVEL_HEADERS:
            nivel_atual = NIVEL_HEADERS[head]
            atual, coletando = None, False
            continue

        if nivel_atual is None:
            continue

        # --- fim dos tópicos de um bloco ------------------------------------
        if head in ("REFERENCIAS", "REFERENCIA", "BIBLIOGRAFIA"):
            coletando = False
            atual = None
            continue

        # "PROGRAMA" apenas abre a lista de conteudos no edital de 2019
        if head == "PROGRAMA":
            continue

        # --- novo bloco de disciplina comum ---------------------------------
        if is_header_line(s) and head in DISCIPLINAS_COMUNS:
            disc = DISCIPLINAS_COMUNS[head]
            # no nível superior "MATEMATICA E RACIOCINIO LOGICO" não existe;
            # o edital usa apenas "RACIOCINIO LOGICO"
            atual = Bloco(nivel=nivel_atual, disciplina=disc, cargo_nome=None)
            blocos.append(atual)
            coletando = True
            continue

        # --- novo bloco de conhecimentos específicos (nome do cargo) --------
        if is_header_line(s) and head in cargos_map:
            atual = Bloco(
                nivel=nivel_atual,
                disciplina="conhecimentos_especificos",
                cargo_nome=cargos_map[head],
            )
            blocos.append(atual)
            coletando = True
            continue

        # Cabecalho em caixa alta desconhecido: se parece um cargo (codigo de 3
        # digitos ou "CONHECIMENTOS ESPECIFICOS: ..."), e um cargo que nao existe
        # mais no edital de 2026 — encerra a coleta para nao poluir o bloco atual.
        # Caso contrario e apenas um subtitulo do programa (ex.: "RACIOCINIO
        # LOGICO DEDUTIVO") e a coleta continua.
        if is_header_line(s) and len(s) > 12:
            parece_cargo = bool(
                re.match(r"^\d{3}\s*[-–]", s)
                or "CONHECIMENTOS ESPECIFICOS" in strip_accents(s).upper()
            )
            if parece_cargo:
                coletando = False
                atual = None
            continue

        if not coletando or atual is None:
            continue

        atual.linhas.append(s)

    return blocos


#: acima disso, um item do edital vira secao e e dividido em unidades de estudo
LIMITE_DENSIDADE = 200


def explodir_denso(codigo: str, texto: str,
                   limite: int = LIMITE_DENSIDADE) -> list[tuple[str, str, bool]]:
    """
    Divide um item longo do edital em unidades agendaveis.

    O edital compacta temas muito diferentes num item so. O item 5 dos
    conhecimentos especificos de Oficial Administrativo, por exemplo, junta
    arquivistica, redacao oficial e uma lista de trinta tipos de documento —
    estudar isso como um bloco unico de uma hora nao funciona.

    Devolve [(codigo, texto, sintetico)]. O item original e mantido como secao
    (para o app continuar mostrando o texto do edital) e as unidades viram
    filhas numeradas, que sao o que o motor agenda.
    """
    if not codigo or len(texto) <= limite:
        return [(codigo, texto, False)]

    frases = re.split(r"(?<=[.;])\s+(?=[A-ZÀ-Ú])", texto)
    grupos: list[str] = []
    atual = ""
    for f in frases:
        if atual and len(atual) + len(f) + 1 > limite:
            grupos.append(atual)
            atual = f
        else:
            atual = (atual + " " + f).strip()
    if atual:
        grupos.append(atual)

    if len(grupos) < 2:
        return [(codigo, texto, False)]

    return [(codigo, texto, False)] + [
        (f"{codigo}.{i}", g, True) for i, g in enumerate(grupos, start=1)
    ]


def blocos_para_topicos(blocos: list[Bloco]) -> list[Topico]:
    """Consolida blocos repetidos (mesmo nível/disciplina em páginas diferentes)."""
    cargo_por_nome = {nome: cod for cod, nome, _, _, _ in CARGOS}
    agrupado: dict[tuple, list[str]] = {}

    for b in blocos:
        itens = b.topicos()
        if not itens:
            continue
        chave = (b.nivel, b.disciplina, b.cargo_nome)
        agrupado.setdefault(chave, []).extend(itens)

    topicos: list[Topico] = []
    for (nivel, disciplina, cargo_nome), itens in agrupado.items():
        vistos: set[str] = set()
        limpos: list[tuple[str, str, bool]] = []
        for codigo, texto in itens:
            texto = re.sub(r"\s+", " ", texto).strip(" .;")
            # itens numerados podem ser curtos e legitimos ("2.2. Porcentagem");
            # trechos de programa em prosa precisam de mais corpo para valer
            if len(texto) < (5 if codigo else 12):
                continue
            chave_texto = strip_accents(texto).lower()[:90]
            if chave_texto in vistos:
                continue
            vistos.add(chave_texto)
            limpos.extend(explodir_denso(codigo, texto))

        # um item e "folha" quando nenhum outro codigo o tem como prefixo:
        # "1" com filhos "1.1", "1.2" vira secao; "1.11" e folha.
        codigos = [c for c, _, _ in limpos if c]
        titulo_por_codigo = {c: t for c, t, s in limpos if c and not s}

        for n, (codigo, texto, sintetico) in enumerate(limpos, start=1):
            folha = True
            caminho = texto
            if codigo:
                folha = not any(
                    outro != codigo and outro.startswith(codigo + ".")
                    for outro in codigos
                )
                # unidades sinteticas ja carregam texto autoexplicativo; prefixar
                # com o item inteiro do edital deixaria o titulo gigante
                if not sintetico:
                    partes = codigo.split(".")
                    ancestrais = [
                        titulo_por_codigo[".".join(partes[:i])]
                        for i in range(1, len(partes))
                        if ".".join(partes[:i]) in titulo_por_codigo
                    ]
                    caminho = " > ".join(ancestrais + [texto])

            topicos.append(
                Topico(
                    numero=n,
                    codigo=codigo,
                    texto=texto,
                    disciplina=disciplina,
                    nivel=nivel,
                    cargo_codigo=cargo_por_nome.get(cargo_nome) if cargo_nome else None,
                    folha=folha,
                    caminho=caminho,
                )
            )
    return topicos


# ---------------------------------------------------------------------------
# Cruzamento historico 2019 x 2026
# ---------------------------------------------------------------------------

def similaridade(a: str, b: str) -> float:
    """Jaccard sobre palavras-chave. Simples, deterministico e sem dependencias."""
    ka, kb = keywords(a), keywords(b)
    if not ka or not kb:
        return 0.0
    return len(ka & kb) / len(ka | kb)


# As disciplinas mudaram de nome entre 2019 e 2026 (o edital de 2019 separava
# "Matematica" e "Raciocinio Logico"; o de 2026 usa "Matematica e Raciocinio
# Logico" no nivel medio). Para o cruzamento elas contam como a mesma familia.
FAMILIA_DISCIPLINA = {
    "matematica": "quantitativo",
    "matematica_raciocinio_logico": "quantitativo",
    "raciocinio_logico": "quantitativo",
}


def familia(disciplina: str) -> str:
    return FAMILIA_DISCIPLINA.get(disciplina, disciplina)


def chave_topico(t: "Topico") -> str:
    return f"{t.nivel}|{t.cargo_codigo or 'comum'}|{t.disciplina}|{t.numero}"


def cruzar(topicos_2026: list[Topico], topicos_2019: list[Topico],
           limiar: float = 0.30) -> dict[str, dict]:
    """
    Cruza o edital atual com o de 2019 (mesma banca, mesmo orgao) por dois sinais:

    1. `similaridade`: melhor par 1-a-1 entre um topico de 2026 e um de 2019 da
       mesma disciplina. Indica que o item foi praticamente repetido.
    2. `cobertura`: fracao das palavras-chave do topico de 2026 que aparecem em
       QUALQUER lugar do programa de 2019 da mesma disciplina. E mais robusto a
       reescrita do edital — o edital de 2019 descrevia o programa em prosa
       corrida, o de 2026 em itens numerados.

    Um tema que sobrevive de um edital para o outro e o sinal publico mais forte
    de que continua no radar da banca.
    """
    por_disc: dict[str, list[Topico]] = {}
    for t in topicos_2019:
        por_disc.setdefault(familia(t.disciplina), []).append(t)

    # corpus de palavras-chave por disciplina (e por cargo, nos especificos)
    corpus: dict[str, set[str]] = {}
    for disc, itens in por_disc.items():
        corpus[disc] = set().union(*(keywords(i.texto) for i in itens)) if itens else set()
    corpus_cargo: dict[str, set[str]] = {}
    for t in topicos_2019:
        if t.disciplina == "conhecimentos_especificos" and t.cargo_codigo:
            corpus_cargo.setdefault(t.cargo_codigo, set()).update(keywords(t.texto))

    resultado: dict[str, dict] = {}
    for t in topicos_2026:
        fam = familia(t.disciplina)
        candidatos = por_disc.get(fam, [])
        vocab = corpus.get(fam, set())
        if t.disciplina == "conhecimentos_especificos":
            candidatos = [c for c in candidatos if c.cargo_codigo == t.cargo_codigo]
            vocab = corpus_cargo.get(t.cargo_codigo or "", set())

        melhor, score = None, 0.0
        for c in candidatos:
            s = similaridade(t.texto, c.texto)
            if s > score:
                melhor, score = c, s

        kws = keywords(t.texto)
        cobertura = len(kws & vocab) / len(kws) if kws and vocab else 0.0

        # peso historico: 0 (tema novo) a 1 (tema claramente ja cobrado)
        peso = max(min(score / limiar, 1.0), cobertura)

        resultado[chave_topico(t)] = {
            "recorrente": bool(score >= limiar or cobertura >= 0.6),
            "similaridade": round(score, 3),
            "cobertura": round(cobertura, 3),
            "peso_historico": round(peso, 3),
            "texto_2019": melhor.texto if melhor and score >= limiar else None,
        }
    return resultado


# ---------------------------------------------------------------------------
# Montagem da base
# ---------------------------------------------------------------------------

# O edital publica um unico programa para "ENSINO MEDIO E MEDIO TECNICO", entao
# os topicos dos cargos tecnicos ficam gravados sob o nivel "medio".
NIVEL_CONTEUDO = {
    "fundamental_incompleto": "fundamental_incompleto",
    "fundamental_completo": "fundamental_completo",
    "medio": "medio",
    "medio_tecnico": "medio",
    "superior": "superior",
}


def montar_base(topicos_2026: list[Topico], cruzamento: dict[str, dict]) -> dict:
    cargos = []
    for cod, nome, nivel, vagas, extras in CARGOS:
        grade = GRADE_PROVA[nivel]
        total_q, total_p, corte = CORTE[nivel]
        cargos.append({
            "codigo": cod,
            "nome": nome,
            "nivel": nivel,
            "nivel_conteudo": NIVEL_CONTEUDO[nivel],
            "nivel_label": NIVEIS[nivel],
            "vagas": vagas,
            "etapas_extras": extras,
            "grade": {d: {"questoes": q, "pontos_por_questao": p, "pontos": q * p}
                      for d, (q, p) in grade.items()},
            "total_questoes": total_q,
            "total_pontos": total_p,
            "pontos_minimos": corte,
        })

    itens = []
    for t in topicos_2026:
        cruz = cruzamento.get(chave_topico(t), {})
        grade = GRADE_PROVA[t.nivel]
        peso_disc = grade.get(t.disciplina)
        itens.append({
            "id": f"{t.nivel}.{t.cargo_codigo or 'comum'}.{t.disciplina}.{t.numero}",
            "nivel": t.nivel,
            "cargo_codigo": t.cargo_codigo,
            "disciplina": t.disciplina,
            "numero": t.numero,
            "codigo": t.codigo,
            "folha": t.folha,
            "caminho": t.caminho,
            "texto": t.texto,
            "questoes_disciplina": peso_disc[0] if peso_disc else 0,
            "pontos_disciplina": peso_disc[0] * peso_disc[1] if peso_disc else 0,
            "recorrente_2019": cruz.get("recorrente", False),
            "similaridade_2019": cruz.get("similaridade", 0.0),
            "cobertura_2019": cruz.get("cobertura", 0.0),
            "peso_historico": cruz.get("peso_historico", 0.0),
            "texto_2019": cruz.get("texto_2019"),
        })

    return {
        "concurso": {
            "orgao": "DMAE — Departamento Municipal de Água e Esgoto de Uberlândia/MG",
            "edital": "01/2026",
            "banca": "FUNDEP — Gestão de Concursos",
            "data_prova_objetiva": "2026-11-01",
            "inscricoes": {"inicio": "2026-08-11", "fim": "2026-09-11"},
            "total_vagas": sum(c["vagas"] for c in cargos),
            "edital_anterior": "01/2019 (prova aplicada em 09/02/2020, mesma banca)",
        },
        "niveis": NIVEIS,
        "cargos": cargos,
        "topicos": itens,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf-2026", required=True, type=Path)
    ap.add_argument("--pdf-2019", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    texto_2026 = pdf_to_text(args.pdf_2026)
    blocos = extrair_blocos(texto_2026, "ANEXO IV")
    topicos_2026 = blocos_para_topicos(blocos)
    print(f"2026: {len(topicos_2026)} topicos em {len(blocos)} blocos")

    cruzamento: dict[str, dict] = {}
    if args.pdf_2019 and args.pdf_2019.exists():
        texto_2019 = pdf_to_text(args.pdf_2019)
        blocos_19 = extrair_blocos(texto_2019, "ANEXO VII")
        topicos_2019 = blocos_para_topicos(blocos_19)
        print(f"2019: {len(topicos_2019)} topicos em {len(blocos_19)} blocos")
        cruzamento = cruzar(topicos_2026, topicos_2019)
        n_rec = sum(1 for v in cruzamento.values() if v["recorrente"])
        print(f"cruzamento: {n_rec} topicos recorrentes ({n_rec * 100 // max(len(topicos_2026), 1)}%)")

    base = montar_base(topicos_2026, cruzamento)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"base gravada em {args.out} ({args.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
