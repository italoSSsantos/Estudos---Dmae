/**
 * Teste ponta a ponta do estudos.html em navegador real (Chromium).
 *
 * Cobre o caminho que o candidato percorre: abrir, escolher cargo, gerar plano,
 * concluir um bloco, ver o progresso mudar e navegar pelas abas.
 *
 *   node engine/e2e.mjs [url]
 *
 * Sem argumento, testa file:// (abrir o arquivo direto do disco).
 */
import { chromium } from "playwright";
import { join, dirname } from "node:path";
import { pathToFileURL } from "node:url";
import { fileURLToPath } from "node:url";

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), "..");
const URL_APP = process.argv[2] || pathToFileURL(join(RAIZ, "estudos.html")).href;

const falhas = [];
const checar = (cond, msg) => {
  console.log((cond ? "  ok   " : "  FALHA ") + msg);
  if (!cond) falhas.push(msg);
};

const navegador = await chromium.launch();
const pagina = await navegador.newPage();

const errosConsole = [];
pagina.on("console", (m) => { if (m.type() === "error") errosConsole.push(m.text()); });
pagina.on("pageerror", (e) => errosConsole.push("pageerror: " + e.message));

console.log(`\n[abrindo] ${URL_APP}`);
await pagina.goto(URL_APP, { waitUntil: "domcontentloaded" });

console.log("\n[boot do motor Python]");
// o Pyodide baixa ~10 MB no primeiro acesso
let bootOk = true;
try {
  await pagina.waitForSelector("#carregando", { state: "detached", timeout: 240000 });
} catch {
  bootOk = false;
  const txt = await pagina.textContent("#carregando").catch(() => "(sem #carregando)");
  console.log("  estado da tela de carregamento:", (txt || "").trim().slice(0, 400));
}
checar(bootOk, "motor Python iniciou e a tela de carregamento saiu");
if (!bootOk) {
  console.log("\n  erros de console:", errosConsole.slice(0, 8));
  await navegador.close();
  process.exit(1);
}

console.log("\n[onboarding]");
checar(await pagina.isVisible("#setup"), "tela de configuração inicial aparece no primeiro acesso");
const nCargos = await pagina.locator("#setup-cargo option").count();
checar(nCargos === 28, `${nCargos} cargos no seletor`);

await pagina.selectOption("#setup-cargo", "302");
const info = await pagina.textContent("#setup-info");
checar(/Oficial Administrativo/.test(info), "resumo do cargo aparece ao selecionar");
checar(/40 questões, 50 pontos/.test(info), "resumo traz questões e pontos do Anexo III");
checar(/mínimo de 25/.test(info), "resumo traz a nota de corte");

// todos os dias com tempo, para o teste não depender do dia da semana em que roda
for (const d of ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]) {
  await pagina.fill(`#sd-${d}`, "120");
}
await pagina.click("#setup-salvar");
await pagina.waitForSelector("#view-painel .cartao", { timeout: 60000 });

console.log("\n[painel]");
const painel = await pagina.textContent("#view-painel");
checar(/do edital estudado/.test(painel), "métrica de cobertura renderizada");
checar(/pontos projetados/.test(painel), "métrica de projeção de nota renderizada");
checar(/Desempenho por disciplina/.test(painel), "tabela por disciplina renderizada");
const linhasTabela = await pagina.locator("#view-painel table tbody tr").count();
checar(linhasTabela === 5, `${linhasTabela} disciplinas na tabela do cargo 302`);

const dias = await pagina.textContent("#contador-dias");
checar(Number(dias) > 0, `contagem regressiva mostra ${dias} dias`);
const painelLimpo = painel.replace(/\s+/g, " ");
checar(
  /10 vagas para Oficial Administrativo/.test(painelLimpo),
  "cartão de vagas do cargo preenchido",
);

// varredura geral: nenhum campo indefinido escapou para a tela
for (const aba of ["painel", "hoje", "cronograma", "revisoes", "edital", "questoes", "config"]) {
  await pagina.click(`nav button[data-view="${aba}"]`);
  await pagina.waitForTimeout(350);
  const txt = (await pagina.textContent(`#view-${aba}`)) || "";
  checar(!/\bundefined\b|\bNaN\b|\[object Object\]/.test(txt), `aba "${aba}" sem undefined/NaN na tela`);
}
await pagina.click('nav button[data-view="painel"]');
await pagina.waitForTimeout(300);

console.log("\n[aba Hoje e conclusão de bloco]");
await pagina.click('nav button[data-view="hoje"]');
await pagina.waitForSelector("#view-hoje .bloco", { timeout: 30000 });
const blocosAntes = await pagina.locator("#view-hoje .bloco").count();
checar(blocosAntes > 0, `${blocosAntes} blocos no plano de hoje`);

const primeiroTitulo = await pagina.locator("#view-hoje .bloco .titulo").first().textContent();
checar(!!primeiroTitulo?.trim(), `primeiro bloco tem título: "${primeiroTitulo.trim().slice(0, 60)}…"`);
checar(
  await pagina.locator("#view-hoje .notas").first().isVisible(),
  "botões de avaliação 0–5 disponíveis",
);

// conclui o primeiro bloco com nota 5
await pagina.locator('#view-hoje .notas button[data-nota="5"]').first().click();
await pagina.waitForTimeout(2500);

console.log("\n[o progresso reagiu]");
await pagina.click('nav button[data-view="painel"]');
await pagina.waitForSelector("#view-painel .metrica", { timeout: 30000 });
const cobertura = await pagina.locator("#view-painel .metrica b").first().textContent();
checar(cobertura.trim() !== "0%", `cobertura saiu de 0% (agora ${cobertura.trim()})`);

const estados = await pagina.evaluate(() =>
  JSON.parse(localStorage.getItem("dmae.dados") || "{}"));
const nEstados = Object.keys(estados.estados || {}).length;
checar(nEstados === 1, `${nEstados} tópico gravado no armazenamento`);
const est = Object.values(estados.estados || {})[0];
checar(est?.estudado === true, "tópico marcado como estudado");
checar(est?.acertos === 1, "acerto registrado");
checar(!!est?.proxima_revisao, `revisão agendada para ${est?.proxima_revisao}`);
checar((estados.sessoes || []).length === 1, "sessão de estudo registrada no log");

console.log("\n[demais abas]");
for (const [aba, esperado] of [
  ["cronograma", /dias de estudo/],
  ["revisoes", /revis/i],
  ["edital", /Conteúdo programático/],
  ["questoes", /Banco de questões/],
  ["config", /Cargo e disponibilidade/],
]) {
  await pagina.click(`nav button[data-view="${aba}"]`);
  await pagina.waitForTimeout(400);
  const txt = (await pagina.textContent(`#view-${aba}`)) || "";
  checar(esperado.test(txt), `aba "${aba}" renderiza conteúdo`);
}

console.log("\n[tela do edital]");
await pagina.click('nav button[data-view="edital"]');
await pagina.waitForSelector("#view-edital .lista-topico", { timeout: 30000 });
const nTopicos = await pagina.locator("#view-edital .lista-topico").count();
checar(nTopicos > 30, `${nTopicos} tópicos listados para o cargo`);
const nRecorrentes = await pagina.locator("#view-edital .tag.hist").count();
checar(nRecorrentes > 0, `${nRecorrentes} tópicos marcados como recorrentes de 2019`);

// filtro por disciplina
await pagina.selectOption("#f-disc", "legislacao");
await pagina.waitForTimeout(400);
const nLeg = await pagina.locator("#view-edital .lista-topico").count();
checar(nLeg > 0 && nLeg < nTopicos, `filtro de disciplina reduz a lista para ${nLeg} itens`);

// busca
await pagina.selectOption("#f-disc", "");
await pagina.fill("#f-busca", "Uberlândia");
await pagina.waitForTimeout(700);
const nBusca = await pagina.locator("#view-edital .lista-topico").count();
checar(nBusca > 0, `busca por "Uberlândia" encontra ${nBusca} tópicos`);

console.log("\n[persistência entre sessões]");
await pagina.reload({ waitUntil: "domcontentloaded" });
await pagina.waitForSelector("#carregando", { state: "detached", timeout: 240000 });
checar(!(await pagina.isVisible("#setup")), "não pede configuração de novo após recarregar");
const coberturaDepois = await pagina.locator("#view-painel .metrica b").first().textContent();
checar(coberturaDepois.trim() === cobertura.trim(), "progresso sobreviveu ao reload");

console.log("\n[erros de console]");
const relevantes = errosConsole.filter(
  (e) => !/favicon|net::ERR_FILE_NOT_FOUND.*favicon/i.test(e));
checar(relevantes.length === 0, `nenhum erro de console (${relevantes.length})`);
if (relevantes.length) relevantes.slice(0, 6).forEach((e) => console.log("     " + e.slice(0, 200)));

await pagina.screenshot({ path: join(RAIZ, "docs", "painel.png"), fullPage: true }).catch(() => {});

await navegador.close();
console.log();
if (falhas.length) {
  console.log(`${falhas.length} verificacao(oes) falharam`);
  process.exit(1);
}
console.log("e2e ok");
