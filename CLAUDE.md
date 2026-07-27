# CLAUDE.md

Contexto para agentes de IA que trabalham neste repositório. Leia antes de editar.

## O que é

App de estudos para o concurso do **DMAE Uberlândia/MG** (Edital 01/2026, banca
FUNDEP, prova objetiva em **01/11/2026**). Cargo principal: **302 — Oficial
Administrativo** (nível médio). O `README.md` descreve as funcionalidades para o
usuário final; este arquivo descreve como o código se encaixa.

Entrega final: **um único `estudos.html`**, que abre por duplo clique (`file://`),
sem servidor e sem build no cliente. O motor é Python rodando no navegador via
Pyodide.

## Regra mais importante

**`estudos.html` é gerado. Nunca edite esse arquivo à mão.**

Ele é a saída de `python build.py`, que injeta três fontes nos marcadores de
[app/template.html](app/template.html#L249-L251):

| Marcador no template | Fonte |
|---|---|
| `/*__PLANNER_PY__*/""` | [engine/planner.py](engine/planner.py) |
| `/*__BRIDGE_PY__*/""` | [engine/bridge.py](engine/bridge.py) |
| `/*__BASE_JSON__*/""` | [data/base_dmae.json](data/base_dmae.json) |

Mexeu em qualquer um dos quatro (template ou fontes) → rode `python build.py` e
commite o `estudos.html` junto. Um PR com `template.html` alterado e
`estudos.html` intacto está incompleto.

## Arquitetura

```
edital PDF ──parse_edital.py──> data/base_dmae.json ──┐
                                                      ├──build.py──> estudos.html
app/template.html (UI: HTML+CSS+JS puro) ─────────────┤
engine/planner.py + engine/bridge.py ─────────────────┘

data/base_dmae.json ──gerar_seed.py──> supabase/seed.sql, seed_302.sql
```

- **[engine/planner.py](engine/planner.py)** — todo o domínio: priorização de
  tópicos, geração do plano diário, SM-2, projeção de nota e risco de eliminação.
  Nenhuma dependência além da stdlib (roda dentro do Pyodide). Aqui é onde vai
  lógica nova.
- **[engine/bridge.py](engine/bridge.py)** — superfície de API para o navegador.
  Toda função recebe e devolve **JSON como string**, para não depender da
  conversão automática de tipos JS↔Python do Pyodide. Funções: `carregar`,
  `plano`, `progresso`, `revisar`, `revisoes`, `catalogo`. Mudou uma assinatura
  aqui → mude o chamador em `template.html` e o teste em `test_bridge.py`.
- **[app/template.html](app/template.html)** — UI inteira em um arquivo. JS puro,
  sem framework, sem bundler, sem `npm run build`. Não introduza dependência de
  CDN nova sem necessidade: o app precisa continuar funcionando offline depois
  do primeiro carregamento.
- **[engine/parse_edital.py](engine/parse_edital.py)** — extrai o conteúdo
  programático do PDF do edital de 2026 e cruza com o de 2019 para estimar
  recorrência. Requer `pymupdf`. Só rode quando os PDFs mudarem.
- **[supabase/](supabase/)** — sincronização multi-dispositivo, opcional.
  `schema.sql` é escrito à mão; os dois `seed*.sql` são **gerados** por
  `gerar_seed.py` — não edite os seeds à mão.

## Convenções

- **Código e comentários em português**, sem acento nos identificadores
  (`custo_minutos`, `gerar_plano`, `EstadoTopico`). Siga o que já está lá.
- Comentário explica **por que**, não o que. Veja o cabeçalho de `build.py`.
- `planner.py` só stdlib. `template.html` sem framework. Essa restrição é o que
  mantém a entrega em um arquivo só.
- Datas sempre ISO (`YYYY-MM-DD`) na fronteira JSON.

## Comandos

```bash
python build.py                    # regenera estudos.html (obrigatório após editar engine/ ou app/)

python engine/test_planner.py      # motor: SM-2, priorização, projeção
python engine/test_bridge.py       # ponte JSON usada pelo navegador
python engine/validar_sql.py       # schema e seeds no parser do PostgreSQL (precisa de pglast)
node engine/verificar_build.mjs    # integridade do HTML gerado
node engine/e2e.mjs                # navegador real (precisa de playwright)
```

Os testes são scripts próprios, sem pytest: imprimem `ok`/`falha` linha a linha e
saem com código ≠ 0 em caso de falha. Antes de fechar qualquer alteração, rode no
mínimo `build.py` + `test_planner.py` + `test_bridge.py` + `verificar_build.mjs`.

## Regras do edital que o código precisa respeitar

Nível médio: Português 10 + Matemática/RL 10 + Conhecimentos Gerais 5 +
Legislação 5 (1 ponto cada) + Específicos 10 (2 pontos) = **40 questões /
50 pontos**, corte em 25 pontos.

**Zerar qualquer disciplina elimina o candidato** — mesmo passando na nota total.
Por isso `progresso()` reporta cobertura por disciplina e o alerta de risco de
eliminação; não simplifique isso para uma nota única.

## Segurança

Não há credenciais no repositório e não deve haver: a URL e a chave anônima do
Supabase são digitadas pelo usuário e ficam no `localStorage` do navegador. Nunca
commite chave de Supabase, `service_role` ou PDF de edital (os PDFs estão no
`.gitignore`).
