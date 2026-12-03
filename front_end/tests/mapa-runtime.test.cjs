const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { gerarMapa } = require("../scripts/gerar-mapa-web.cjs");
const iniciar = require("../src/components/mapa/mapaRuntime.gerado.js");

test("runtime web corresponde ao inicializador nativo e não incorpora configuração privada", () => {
  const gerado = gerarMapa({ escrever: false, ambiente: { EXPO_PUBLIC_TILE_URL: "https://tiles.example.invalid/{z}/{x}/{y}.png" } });
  const salvo = fs.readFileSync(require.resolve("../src/components/mapa/mapaRuntime.gerado.js"), "utf8");
  assert.equal(salvo, gerado);
  assert.ok(!gerado.includes("tiles.example.invalid"));
});

test("inicializador envia pronto, usa o elemento da instância e remove mapa/temporizador", () => {
  const mensagens = [], alvo = {}, escutas = new Map();
  let removido = 0;
  const mapa = { setView() { return this; }, on() {}, remove() { removido++; } };
  const camada = { addTo() {} };
  const L = { map(el) { assert.equal(el, alvo); return mapa; },
    control: { attribution: () => camada, zoom: () => camada }, tileLayer: () => camada };
  const janela = { ReactNativeWebView: { postMessage: (s) => mensagens.push(JSON.parse(s)) },
    parent: {}, addEventListener: (tipo, callback) => escutas.set(tipo, callback) };
  const documento = { getElementById: () => alvo, addEventListener() {} };
  const controle = iniciar(L, janela, documento, { centro: [0, 0], zoom: 13, tileUrl: "local", atribuicao: "Local" });
  assert.equal(mensagens[0].tipo, "pronto");
  assert.ok(escutas.has("message"));
  controle.remover();
  assert.equal(removido, 1);
});
