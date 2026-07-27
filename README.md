# Estudos DMAE Uberlândia — Edital 01/2026

App de estudos para o concurso público do **DMAE Uberlândia/MG** (Edital nº 01/2026,
banca **FUNDEP**, prova objetiva em **01/11/2026**).

O conteúdo não é digitado à mão: é extraído do PDF do edital consolidado e cruzado
com o edital anterior do mesmo órgão (01/2019, mesma banca) para estimar quais
temas têm mais chance de cair de novo.

Cargo pré-selecionado: **302 — Oficial Administrativo** (nível médio, 10 vagas).
Todos os 28 cargos do edital estão disponíveis no seletor.

![Painel](docs/painel.png)

## O que o app faz

- **Plano automático por tempo disponível.** Você informa quantos minutos tem em cada
  dia da semana; o motor distribui todo o conteúdo programático até a data da prova.
  Se o tempo não cobrir o edital, ele corta os tópicos de menor peso e avisa quanto falta.
- **Granularidade de estudo, não de edital.** Itens longos do edital viram unidades
  agendáveis de até ~60 min. O item 5 dos específicos de Oficial Administrativo, que
  junta arquivística, redação oficial e trinta tipos de documento, vira 3 blocos —
  para Oficial Administrativo são 54 unidades no total, não 40 parágrafos.
- **Priorização com três sinais.** Cada tópico recebe uma nota que combina o peso na
  prova (pontos da disciplina ÷ número de tópicos), a recorrência histórica no edital
  de 2019 e o quanto você ainda não domina.
- **Revisão espaçada (SM-2).** Ao concluir um bloco você avalia de 0 a 5 o quanto
  lembrou. Intervalos: 1 → 3 → 7 dias e depois multiplicando pelo fator de facilidade
  do tópico. Errar joga o tópico de volta para o início da fila.
- **Progressão e projeção de nota.** Cobertura por disciplina, pontos projetados e
  alerta de **risco de eliminação** — o edital elimina quem zera qualquer disciplina,
  mesmo passando na nota total.
- **Banco de questões** próprio, com acerto/erro alimentando a mesma medida de domínio.

## Rodando

Abra `estudos.html`. É um arquivo único — funciona com duplo clique (`file://`),
sem servidor. O motor Python roda no navegador via Pyodide; a primeira abertura
baixa ~10 MB do CDN e fica em cache.

Sem configurar nada, o progresso fica no `localStorage` do navegador.

## Sincronizar com Supabase

Para usar em mais de um dispositivo:

1. Crie um projeto no [Supabase](https://supabase.com).
2. No SQL Editor, rode nesta ordem:
   - `supabase/schema.sql` — tabelas, RLS, triggers e views
   - **um** dos seeds:
     - `supabase/seed_302.sql` (33 KB) — só Oficial Administrativo
     - `supabase/seed.sql` (249 KB) — os 28 cargos do edital
3. No app, vá em **Configurações → Banco de dados**, cole a *Project URL* e a *anon key*,
   salve e crie sua conta.

O app **não lê o catálogo do Supabase** — os 505 itens vêm embutidos no
`estudos.html`. As tabelas `cargos` e `topicos` existem porque `topic_progress` e
`questoes` têm chave estrangeira para elas: sem o seed, salvar progresso falha.
Por isso o seed pode conter só o seu cargo. Se você trocar de cargo depois, rode
`python engine/gerar_seed.py --cargo <código>` e aplique o novo arquivo.

A `anon key` é pública por design; quem protege os dados é o Row Level Security
definido no schema — cada usuário só enxerga as próprias linhas.

## Estrutura

```
estudos.html              app pronto (gerado — não edite à mão)
build.py                  embute motor + base no HTML final
app/template.html         fonte da interface
engine/
  parse_edital.py         extrai os PDFs dos editais e cruza 2026 × 2019
  planner.py              motor: priorização, distribuição no tempo, SM-2
  bridge.py               API JSON do motor para o navegador (Pyodide)
  gerar_seed.py           gera os seeds (todos os cargos ou --cargo 302)
  validar_sql.py          valida schema e seeds no parser do PostgreSQL
  test_planner.py         testes do motor
  test_bridge.py          testes da ponte
  verificar_build.mjs     valida o HTML gerado
  e2e.mjs                 teste ponta a ponta em Chromium
data/base_dmae.json       base extraída (cargos, grade, tópicos, cruzamento)
supabase/schema.sql       schema + RLS
supabase/seed.sql         catálogo completo (gerado)
supabase/seed_302.sql     catálogo só do Oficial Administrativo (gerado)
```

## Regenerando a base a partir dos PDFs

```bash
python engine/parse_edital.py \
    --pdf-2026 edital_consolidado.pdf \
    --pdf-2019 edital_2019.pdf \
    --out data/base_dmae.json
python engine/gerar_seed.py
python build.py
```

Requer `pymupdf`. Os PDFs oficiais estão em
[fundep.selecao.net.br/informacoes/63](https://fundep.selecao.net.br/informacoes/63/).

## Testes

```bash
python engine/test_planner.py      # motor: SM-2, priorização, projeção
python engine/test_bridge.py       # ponte JSON usada pelo navegador
python engine/validar_sql.py       # schema e seeds no parser do PostgreSQL (pglast)
node engine/verificar_build.mjs    # integridade do HTML gerado
node engine/e2e.mjs                # navegador real (precisa de playwright)
```

## Dados do concurso

| | |
|---|---|
| Órgão | DMAE — Departamento Municipal de Água e Esgoto de Uberlândia/MG |
| Edital | nº 01/2026 (consolidado em 10/07/2026) |
| Banca | FUNDEP — Gestão de Concursos |
| Inscrições | 11/08/2026 a 11/09/2026 |
| Prova objetiva | 01/11/2026 |
| Vagas | 59 imediatas + cadastro de reserva, em 28 cargos |
| Base histórica | Edital 01/2019, prova aplicada em 09/02/2020 |

Estrutura da prova objetiva (Anexo III):

| Nível | Composição | Total | Corte |
|---|---|---|---|
| Fundamental (incompleto e completo) | Português 10 + Matemática 10 + Conh. Gerais 10, 1 pt cada | 30q / 30 pts | 15 pts |
| Médio e Médio Técnico | Português 10 + Mat. e RL 10 + C. Gerais 5 + Legislação 5 (1 pt) + Específicos 10 (2 pts) | 40q / 50 pts | 25 pts |
| Superior | Português 10 + RL 10 + C. Gerais 5 + Legislação 5 (1 pt) + Específicos 10 (2 pts) + redação | 40q / 50 pts + 20 | 30 pts (redação ≥ 12) |

Em todos os níveis, **zerar qualquer disciplina elimina o candidato**.

---

Este app é uma ferramenta de estudo e não substitui a leitura do edital.
Confira sempre o texto oficial e as retificações no site da FUNDEP.
