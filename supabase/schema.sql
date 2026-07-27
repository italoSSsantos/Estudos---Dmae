-- =====================================================================
-- Estudos DMAE Uberlandia - Edital 01/2026 (FUNDEP)
-- Schema Supabase / PostgreSQL
--
-- Aplicar no SQL Editor do painel do Supabase, na ordem:
--   1. schema.sql   (este arquivo)
--   2. seed.sql     (gerado por: python engine/gerar_seed.py)
--
-- Modelo de acesso:
--   - catalogo (cargos, topicos, questoes) e publico para leitura;
--   - tudo que e do candidato (perfil, progresso, respostas, planos) e
--     protegido por RLS e so enxerga as proprias linhas.
-- =====================================================================

-- ---------------------------------------------------------------------
-- CATALOGO DO CONCURSO (publico, somente leitura)
-- ---------------------------------------------------------------------

create table if not exists public.cargos (
    codigo           text primary key,
    nome             text        not null,
    nivel            text        not null,
    nivel_conteudo   text        not null,
    nivel_label      text        not null,
    vagas            integer     not null default 0,
    etapas_extras    jsonb       not null default '[]'::jsonb,
    grade            jsonb       not null,
    total_questoes   integer     not null,
    total_pontos     integer     not null,
    pontos_minimos   integer     not null
);

comment on table  public.cargos is 'Cargos do Edital 01/2026 do DMAE Uberlandia.';
comment on column public.cargos.nivel_conteudo is
    'Nivel usado para buscar os topicos comuns: o edital publica um unico programa para "medio e medio tecnico".';
comment on column public.cargos.grade is
    'Disciplina -> {questoes, pontos_por_questao, pontos} conforme o Anexo III.';
comment on column public.cargos.pontos_minimos is
    'Pontuacao minima de aprovacao na objetiva. O candidato tambem e eliminado se zerar qualquer disciplina.';

create table if not exists public.topicos (
    id                  text primary key,
    nivel               text    not null,
    cargo_codigo        text    references public.cargos(codigo) on delete cascade,
    disciplina          text    not null,
    numero              integer not null,
    codigo              text    not null default '',
    folha               boolean not null default true,
    caminho             text    not null default '',
    texto               text    not null,
    questoes_disciplina integer not null default 0,
    pontos_disciplina   integer not null default 0,
    -- cruzamento com o edital 01/2019 (mesma banca, mesmo orgao)
    recorrente_2019     boolean not null default false,
    similaridade_2019   real    not null default 0,
    cobertura_2019      real    not null default 0,
    peso_historico      real    not null default 0,
    texto_2019          text
);

comment on table  public.topicos is 'Conteudo programatico (Anexo IV) ja normalizado em itens.';
comment on column public.topicos.folha is
    'False quando o item apenas titula subitens (ex.: "1. Logica Proposicional").';
comment on column public.topicos.peso_historico is
    '0 a 1: quanto o tema ja aparecia no edital de 2019. Entra na priorizacao do motor.';

create index if not exists topicos_nivel_disciplina_idx
    on public.topicos (nivel, disciplina);
create index if not exists topicos_cargo_idx
    on public.topicos (cargo_codigo);

-- Banco de questoes proprio (montado pelo candidato ou importado).
create table if not exists public.questoes (
    id           uuid primary key default gen_random_uuid(),
    topico_id    text        references public.topicos(id) on delete cascade,
    disciplina   text        not null,
    cargo_codigo text        references public.cargos(codigo) on delete set null,
    enunciado    text        not null,
    alternativas jsonb       not null,  -- ["...", "...", ...] (a FUNDEP usa 5)
    correta      smallint    not null,  -- indice da alternativa correta
    comentario   text,
    fonte        text,                  -- ex.: "FUNDEP 2020 - DMAE - Oficial Adm."
    ano          integer,
    criado_por   uuid        references auth.users(id) on delete set null,
    criado_em    timestamptz not null default now(),
    constraint questoes_correta_valida
        check (correta >= 0 and correta < jsonb_array_length(alternativas))
);

create index if not exists questoes_topico_idx on public.questoes (topico_id);
create index if not exists questoes_disciplina_idx on public.questoes (disciplina);

-- ---------------------------------------------------------------------
-- DADOS DO CANDIDATO (protegidos por RLS)
-- ---------------------------------------------------------------------

create table if not exists public.profiles (
    id              uuid primary key references auth.users(id) on delete cascade,
    nome            text,
    cargo_codigo    text references public.cargos(codigo) on delete set null,
    -- minutos disponiveis por dia da semana
    minutos_por_dia jsonb not null default
        '{"seg":120,"ter":120,"qua":120,"qui":120,"sex":120,"sab":180,"dom":60}'::jsonb,
    data_prova      date  not null default '2026-11-01',
    criado_em       timestamptz not null default now(),
    atualizado_em   timestamptz not null default now()
);

-- Progresso por topico: e o estado do SM-2 persistido.
create table if not exists public.topic_progress (
    user_id           uuid not null references auth.users(id) on delete cascade,
    topico_id         text not null references public.topicos(id) on delete cascade,
    repeticoes        integer not null default 0,
    facilidade        real    not null default 2.5,
    intervalo         integer not null default 0,
    proxima_revisao   date,
    estudado          boolean not null default false,
    acertos           integer not null default 0,
    erros             integer not null default 0,
    minutos_estudados integer not null default 0,
    atualizado_em     timestamptz not null default now(),
    primary key (user_id, topico_id)
);

create index if not exists topic_progress_revisao_idx
    on public.topic_progress (user_id, proxima_revisao)
    where proxima_revisao is not null;

-- Log de estudo: alimenta os graficos de constancia e horas.
create table if not exists public.study_sessions (
    id         uuid primary key default gen_random_uuid(),
    user_id    uuid not null references auth.users(id) on delete cascade,
    topico_id  text references public.topicos(id) on delete set null,
    tipo       text not null check (tipo in ('conteudo', 'revisao', 'questoes')),
    minutos    integer not null check (minutos > 0),
    qualidade  smallint check (qualidade between 0 and 5),
    data       date not null default current_date,
    criado_em  timestamptz not null default now()
);

create index if not exists study_sessions_user_data_idx
    on public.study_sessions (user_id, data desc);

create table if not exists public.respostas (
    id          uuid primary key default gen_random_uuid(),
    user_id     uuid not null references auth.users(id) on delete cascade,
    questao_id  uuid not null references public.questoes(id) on delete cascade,
    alternativa smallint not null,
    correta     boolean  not null,
    criado_em   timestamptz not null default now()
);

create index if not exists respostas_user_idx on public.respostas (user_id, criado_em desc);

-- Planos gerados pelo motor, guardados para historico e comparacao.
create table if not exists public.planos (
    id        uuid primary key default gen_random_uuid(),
    user_id   uuid not null references auth.users(id) on delete cascade,
    inicio    date not null,
    fim       date not null,
    payload   jsonb not null,
    gerado_em timestamptz not null default now()
);

create index if not exists planos_user_idx on public.planos (user_id, gerado_em desc);

-- ---------------------------------------------------------------------
-- ROW LEVEL SECURITY
-- ---------------------------------------------------------------------

alter table public.cargos          enable row level security;
alter table public.topicos         enable row level security;
alter table public.questoes        enable row level security;
alter table public.profiles        enable row level security;
alter table public.topic_progress  enable row level security;
alter table public.study_sessions  enable row level security;
alter table public.respostas       enable row level security;
alter table public.planos          enable row level security;

-- catalogo: leitura liberada, escrita apenas via service role (que ignora RLS)
drop policy if exists "catalogo legivel por todos" on public.cargos;
create policy "catalogo legivel por todos"
    on public.cargos for select using (true);

drop policy if exists "topicos legiveis por todos" on public.topicos;
create policy "topicos legiveis por todos"
    on public.topicos for select using (true);

drop policy if exists "questoes legiveis por todos" on public.questoes;
create policy "questoes legiveis por todos"
    on public.questoes for select using (true);

drop policy if exists "usuario cria questoes" on public.questoes;
create policy "usuario cria questoes"
    on public.questoes for insert to authenticated
    with check (criado_por = (select auth.uid()));

drop policy if exists "usuario edita suas questoes" on public.questoes;
create policy "usuario edita suas questoes"
    on public.questoes for update to authenticated
    using (criado_por = (select auth.uid()))
    with check (criado_por = (select auth.uid()));

drop policy if exists "usuario apaga suas questoes" on public.questoes;
create policy "usuario apaga suas questoes"
    on public.questoes for delete to authenticated
    using (criado_por = (select auth.uid()));

-- dados do candidato: cada um so acessa as proprias linhas
drop policy if exists "perfil proprio" on public.profiles;
create policy "perfil proprio"
    on public.profiles for all to authenticated
    using (id = (select auth.uid()))
    with check (id = (select auth.uid()));

drop policy if exists "progresso proprio" on public.topic_progress;
create policy "progresso proprio"
    on public.topic_progress for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "sessoes proprias" on public.study_sessions;
create policy "sessoes proprias"
    on public.study_sessions for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "respostas proprias" on public.respostas;
create policy "respostas proprias"
    on public.respostas for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "planos proprios" on public.planos;
create policy "planos proprios"
    on public.planos for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

-- ---------------------------------------------------------------------
-- AUTOMACOES
-- ---------------------------------------------------------------------

-- cria o perfil automaticamente quando um usuario se cadastra
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, nome)
    values (new.id, coalesce(new.raw_user_meta_data ->> 'nome', new.email))
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

create or replace function public.touch_atualizado_em()
returns trigger
language plpgsql
as $$
begin
    new.atualizado_em = now();
    return new;
end;
$$;

drop trigger if exists profiles_touch on public.profiles;
create trigger profiles_touch
    before update on public.profiles
    for each row execute function public.touch_atualizado_em();

drop trigger if exists topic_progress_touch on public.topic_progress;
create trigger topic_progress_touch
    before update on public.topic_progress
    for each row execute function public.touch_atualizado_em();

-- ---------------------------------------------------------------------
-- VISOES DE APOIO
-- ---------------------------------------------------------------------

-- Cobertura por disciplina do usuario logado. security_invoker faz a view
-- respeitar as policies de quem consulta.
create or replace view public.v_cobertura
with (security_invoker = true) as
select
    tp.user_id,
    t.disciplina,
    count(*)                                              as topicos_tocados,
    count(*) filter (where tp.estudado)                   as topicos_estudados,
    coalesce(sum(tp.acertos), 0)                          as acertos,
    coalesce(sum(tp.erros), 0)                            as erros,
    coalesce(sum(tp.minutos_estudados), 0)                as minutos
from public.topic_progress tp
join public.topicos t on t.id = tp.topico_id
group by tp.user_id, t.disciplina;

-- Constancia: minutos estudados por dia.
create or replace view public.v_constancia
with (security_invoker = true) as
select
    user_id,
    data,
    sum(minutos) as minutos,
    count(*)     as blocos
from public.study_sessions
group by user_id, data;
