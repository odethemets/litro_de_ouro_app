const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const { spawnSync } = require("node:child_process");
const js = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../src/services/datas.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const modulo = { exports: {} };
vm.runInNewContext(js, { exports: modulo.exports, module: modulo, Date, Number });
const { formatarData, instanteExplicito } = modulo.exports;

test("UTC explícito passa o dia em Fortaleza", () => {
  const texto = formatarData("2026-12-01T01:30:00Z");
  assert.match(texto, /30\/11\/2026/);
  assert.match(texto, /22:30/);
});
test("offset explícito não é convertido duas vezes", () => {
  assert.equal(formatarData("2026-11-30T22:30:00-03:00"), formatarData("2026-12-01T01:30:00Z"));
});
test("data civil mantém o dia", () => assert.equal(formatarData("2026-12-01"), "01/12/2026"));
test("legado preserva relógio e informa ambiguidade", () => {
  assert.equal(formatarData("2026-12-01T01:30:00"), "01/12/2026 01:30:00 (fuso não informado)");
  assert.ok(Number.isNaN(instanteExplicito("2026-12-01T01:30:00")));
});
test("ausentes e datas impossíveis não viram instantes", () => {
  for (const valor of [null, "", "inválido", "2026-02-30", "2026-02-30T12:00:00Z", "2026-12-01T25:00:00Z"]) {
    assert.equal(formatarData(valor), "Data indisponível");
  }
});
test("resultado independe do fuso do processo", () => {
  const programa = "const exports={};" + js + ";process.stdout.write(exports.formatarData('2026-12-01T01:30:00Z'))";
  const executar = (TZ) => spawnSync(process.execPath, ["-e", programa], { env: { ...process.env, TZ }, encoding: "utf8" });
  const a = executar("Asia/Tokyo");
  const b = executar("America/Los_Angeles");
  assert.equal(a.status, 0);
  assert.equal(b.status, 0);
  assert.equal(a.stdout, b.stdout);
});
