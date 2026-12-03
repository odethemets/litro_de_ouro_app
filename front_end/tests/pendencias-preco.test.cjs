const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ts = require("typescript");
const modulo = { exports: {} };
const codigo = ts.transpileModule(fs.readFileSync(require.resolve("../src/services/pendenciasPreco.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
vm.runInNewContext(codigo, { module: modulo, exports: modulo.exports, Date, Math });
const { pendenciasPreco, limparPendenciasConta } = modulo.exports;
function storage() {
  const m = new Map();
  return { m, getItem: async (k) => m.get(k) ?? null, setItem: async (k,v) => m.set(k,v), removeItem: async (k) => m.delete(k) };
}
test("chave e rascunho sobrevivem à reconstrução do controlador, sem guardar JWT/GPS", async () => {
  const s = storage();
  const p = { posto: { id: 11 }, itens: [{ codigo: "etanol", textoPreco: "4.20" }], token: "token-privado-simulado" };
  const a = pendenciasPreco(s,"https://api.example.invalid",7,11);
  const gravado = await a.gravar(p);
  assert.match(gravado.chave,/^[a-f0-9]{32}$/);
  const b = pendenciasPreco(s,"https://api.example.invalid",7,11);
  assert.equal((await b.ler()).chave,gravado.chave);
  assert.ok(![...s.m.values()][0].includes("token-privado"));
  await b.limpar();
  assert.equal(await a.ler(),null);
});
test("contas, API e postos não compartilham uma pendência", async () => {
  const s=storage();
  await pendenciasPreco(s,"api-A",7,11).gravar({posto:{id:11},itens:[{codigo:"etanol",textoPreco:"4"}],token:"t"});
  for(const [api,u,p] of [["api-A",8,11],["api-B",7,11],["api-A",7,12]]) {
    assert.equal(await pendenciasPreco(s,api,u,p).ler(),null);
  }
});
test("exclusão local da conta só remove pendências da mesma API e usuário", async () => {
  const s = storage();
  for (const [api,u] of [["api-A",7],["api-A",8],["api-B",7]]) await pendenciasPreco(s,api,u,11).gravar({posto:{id:11},itens:[{codigo:"etanol",textoPreco:"4"}],token:"t"});
  await limparPendenciasConta({getAllKeys:async()=>[...s.m.keys()],multiRemove:async(keys)=>keys.forEach(k=>s.m.delete(k))},"api-A",7);
  assert.equal(await pendenciasPreco(s,"api-A",7,11).ler(),null); assert.equal(s.m.size,2);
});
