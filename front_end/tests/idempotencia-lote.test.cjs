const test = require("node:test");
const assert = require("node:assert/strict");
const { ambiente, montar, turno } = require("./apoio-servicos.cjs");
const posto = { id: 11, nome: "Posto sintético", tipo_posto: "Posto", combustiveis: [{ codigo: "gasolina_comum", disponivel: true }] };
const politica = { administrativo: true, exigeGps: false, karmaPorPreco: 0, idempotenciaDisponivel: true };
const recibo = { posto_id: 11, administrativo: true, total: 1, karma_ganho: 0, registros: [{ tipo_combustivel: "Gasolina Comum", preco: "6.19", registo_id: 100, karma_ganho: 0 }] };
async function abrir(e, atualizar = async () => {}) {
  const d = montar(() => e.cadastro.useCadastroLote(posto, "gasolina_comum", e.token, atualizar, politica, 9), {});
  await turno(); d.render(); return d;
}
async function preparar(d) {
  d.arvore.alterar("gasolina_comum", { textoPreco: "6,19" }); d.render();
  d.arvore.revisar(); d.render(); await d.arvore.enviar(); d.render();
}
test("resposta perdida preserva chave; reabrir e consultar recupera sem novo POST", async () => {
  const e = ambiente(); e.post = async () => { throw Error("offline após commit"); };
  const d = await abrir(e); await preparar(d);
  assert.equal(d.arvore.incerto, true);
  const chave = e.chamadas[0][3].headers["Idempotency-Key"];
  assert.match(chave, /^[a-f0-9]{32}$/); assert.equal(e.armazenamento.size, 1);
  d.sair(); e.get = async () => ({ data: recibo });
  const reaberto = await abrir(e, async () => { throw Error("catalogo indisponível"); });
  assert.equal(reaberto.arvore.incerto, true);
  await reaberto.arvore.conferirEnvio(); reaberto.render();
  assert.equal(reaberto.arvore.confirmacao.registros[0].registoId, 100);
  assert.equal(reaberto.arvore.incerto, false); assert.equal(e.armazenamento.size, 0);
  assert.equal(e.chamadas.filter(c => c[0] === "POST").length, 1);
  assert.equal(e.chamadas[1][1], "/precos/pedidos/" + chave);
});
test("404 permite repetição somente com a mesma chave", async () => {
  const e = ambiente(); e.post = async () => { throw Error("offline"); };
  const d = await abrir(e); await preparar(d);
  const chave = e.chamadas[0][3].headers["Idempotency-Key"];
  e.get = async () => { throw { response: { status: 404 } }; };
  await d.arvore.conferirEnvio(); d.render();
  e.post = async () => ({ status: 201, data: recibo });
  await d.arvore.enviar(); d.render();
  assert.equal(e.chamadas.filter(c => c[0] === "POST")[1][3].headers["Idempotency-Key"], chave);
  assert.equal(d.arvore.confirmacao.registros[0].registoId, 100);
});
test("falha na consulta preserva pendência e não reenvia automaticamente", async () => {
  const e = ambiente(); e.post = async () => { throw Error("offline"); };
  const d = await abrir(e); await preparar(d);
  e.get = async () => { throw Error("offline"); };
  await d.arvore.conferirEnvio(); d.render();
  assert.equal(d.arvore.incerto, true); assert.equal(e.armazenamento.size, 1);
  assert.equal(e.chamadas.filter(c => c[0] === "POST").length, 1);
});
test("recusa definitiva do servidor libera rascunho para correção", async () => {
  const e = ambiente(); e.post = async () => { throw { response: { status: 400, data: { error: "Preço inválido." } } }; };
  const d = await abrir(e); await preparar(d);
  assert.equal(e.armazenamento.size, 0); assert.equal(d.arvore.falha.tipo, "rejeitado");
});
