/**
 * Verifica o estudos.html gerado:
 *   1. o modulo JS embutido tem sintaxe valida;
 *   2. planner.py / bridge.py / base_dmae.json chegaram intactos ao HTML;
 *   3. as funcoes de view existem e cobrem todas as abas da navegacao.
 *
 *   node engine/verificar_build.mjs
 */
import { readFileSync, writeFileSync, unlinkSync, mkdtempSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), "..");
const falhas = [];
const checar = (cond, msg) => {
  console.log((cond ? "  ok   " : "  FALHA ") + msg);
  if (!cond) falhas.push(msg);
};

const html = readFileSync(join(RAIZ, "estudos.html"), "utf8");

console.log("\n[estrutura do HTML]");
checar(html.startsWith("<!doctype html>"), "doctype presente");
checar(!html.includes("/*__"), "nenhum marcador de build sobrou no arquivo");
checar((html.match(/<script type="module">/g) || []).length === 1, "um unico modulo JS");

const js = html.split('<script type="module">')[1].split("</script>")[0];

console.log("\n[sintaxe do modulo JS]");
const dir = mkdtempSync(join(tmpdir(), "dmae-"));
const arq = join(dir, "app.mjs");
writeFileSync(arq, js, "utf8");
let sintaxeOk = true;
try {
  execFileSync(process.execPath, ["--check", arq], { stdio: "pipe" });
} catch (e) {
  sintaxeOk = false;
  console.log(String(e.stderr || e.message).slice(0, 1200));
}
unlinkSync(arq);
checar(sintaxeOk, "o modulo JS passa no parser do Node");

console.log("\n[fontes embutidas]");
// Reexecuta so as tres declaracoes de constante para recuperar os literais.
const linhas = js.split("\n");
const pegaConst = (nome) => {
  const linha = linhas.find((l) => l.trimStart().startsWith(`const ${nome}`));
  if (!linha) return null;
  const bruto = linha.slice(linha.indexOf("=") + 1).trim().replace(/;$/, "");
  return JSON.parse(bruto);
};

const plannerHtml = pegaConst("PLANNER_PY");
const bridgeHtml = pegaConst("BRIDGE_PY");
const baseHtml = pegaConst("BASE_JSON");

const plannerSrc = readFileSync(join(RAIZ, "engine", "planner.py"), "utf8");
const bridgeSrc = readFileSync(join(RAIZ, "engine", "bridge.py"), "utf8");
const baseSrc = JSON.parse(readFileSync(join(RAIZ, "data", "base_dmae.json"), "utf8"));

checar(plannerHtml === plannerSrc, "planner.py embutido identico ao arquivo fonte");
checar(bridgeHtml === bridgeSrc, "bridge.py embutido identico ao arquivo fonte");

let base = null;
try {
  base = JSON.parse(baseHtml);
} catch (e) {
  console.log("  erro ao parsear BASE_JSON:", e.message);
}
checar(base !== null, "BASE_JSON embutido e JSON valido");
checar(base?.cargos?.length === baseSrc.cargos.length, `${base?.cargos?.length} cargos preservados`);
checar(base?.topicos?.length === baseSrc.topicos.length, `${base?.topicos?.length} topicos preservados`);
checar(
  base?.concurso?.data_prova_objetiva === "2026-11-01",
  "data da prova preservada no HTML",
);
checar(
  JSON.stringify(base) === JSON.stringify(baseSrc),
  "base embutida bate byte a byte com a base gerada",
);

console.log("\n[acentuacao / encoding]");
checar(html.includes("Língua Portuguesa"), "acentos preservados no HTML");
checar(
  base?.topicos?.some((t) => /[áéíóúâêôãõç]/i.test(t.texto)),
  "acentos preservados nos topicos embutidos",
);
checar(!html.includes("Ã©") && !html.includes("Ã£"), "sem mojibake de UTF-8 duplo");

console.log("\n[views e navegacao]");
const abas = [...html.matchAll(/data-view="([a-z]+)"/g)].map((m) => m[1]);
const abasUnicas = [...new Set(abas)];
checar(abasUnicas.length === 7, `${abasUnicas.length} abas na navegacao`);
for (const aba of abasUnicas) {
  checar(js.includes(`${aba}:view`), `aba "${aba}" mapeada em VIEWS`);
  checar(html.includes(`id="view-${aba}"`), `container #view-${aba} existe`);
}

console.log("\n[chamadas do motor]");
for (const fn of ["carregar", "plano", "progresso", "revisar", "revisoes", "catalogo"]) {
  checar(bridgeSrc.includes(`def ${fn}(`), `bridge.py expoe ${fn}()`);
  checar(js.includes(`"${fn}"`), `o front chama ${fn}`);
}

console.log("\n[CDNs]");
checar(js.includes("cdn.jsdelivr.net/pyodide"), "Pyodide vem do jsDelivr");
checar(js.includes("esm.sh/@supabase/supabase-js@2"), "supabase-js v2 via esm.sh");

console.log();
if (falhas.length) {
  console.log(`${falhas.length} verificacao(oes) falharam`);
  process.exit(1);
}
console.log("build verificado");
