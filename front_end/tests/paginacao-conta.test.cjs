const test = require("node:test");
const assert = require("node:assert/strict");
const { ambiente, montar, pendente, turno } = require("./apoio-servicos.cjs");

async function iniciar(carregar) {
  const e = ambiente(); e.auth.userToken = e.token;
  const d = montar(() => e.consulta.useConsultaConta(carregar, true, true), {});
  await turno(); d.render(); return { e, d };
}
const primeira = { itens: [{ id: 4 }, { id: 3 }], proximo_cursor: "3", saldo: 10 };

test("paginação acrescenta itens e bloqueia dois toques durante a mesma chamada", async () => {
  let chamadas = 0; const espera = pendente();
  const { d } = await iniciar(async (_, cursor) => { chamadas++; return cursor ? espera.promise : primeira; });
  const p = d.arvore.carregarMais(); void d.arvore.carregarMais();
  espera.resolve({ itens: [{ id: 2 }], proximo_cursor: null, saldo: 10 });
  await p; d.render();
  assert.equal(chamadas, 2); assert.deepEqual(Array.from(d.arvore.dados.itens, i => i.id), [4,3,2]);
});
test("falha da página preserva itens e permite tentar novamente", async () => {
  const { d } = await iniciar(async (_, cursor) => { if (cursor) throw Error("offline"); return primeira; });
  await d.arvore.carregarMais(); d.render();
  assert.equal(d.arvore.erroMais, true); assert.equal(d.arvore.dados, primeira);
});
test("atualização descarta resposta antiga de paginação", async () => {
  const espera = pendente(); let contador = 0;
  const { d } = await iniciar(async (_, cursor) => cursor ? espera.promise : (++contador === 1 ? primeira : { ...primeira, itens: [{ id: 6 }, { id: 5 }] }));
  const p = d.arvore.carregarMais(); d.arvore.atualizar(); d.render(); await turno(); d.render();
  espera.resolve({ itens: [{ id: 2 }], proximo_cursor: null }); await p; d.render();
  assert.deepEqual(d.arvore.dados.itens.map(i => i.id), [6,5]);
});
test("troca de conta descarta página da sessão anterior", async () => {
  const espera = pendente();
  const { e, d } = await iniciar(async (_, cursor) => cursor ? espera.promise : primeira);
  const p = d.arvore.carregarMais(); e.auth.userToken = "outra-conta"; d.render();
  espera.resolve({ itens: [{ id: 2 }], proximo_cursor: null }); await p; await turno(); d.render();
  assert.deepEqual(d.arvore.dados.itens.map(i => i.id), [4,3]);
});
test("cursor repetido ou itens sobrepostos não corrompem histórico", async () => {
  const { d } = await iniciar(async (_, cursor) => cursor ? { itens: [{ id: 4 }], proximo_cursor: "3" } : primeira);
  await d.arvore.carregarMais(); d.render();
  assert.equal(d.arvore.erroMais, true); assert.equal(d.arvore.dados, primeira);
});
